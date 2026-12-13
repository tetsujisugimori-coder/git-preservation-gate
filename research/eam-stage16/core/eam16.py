"""Synthetic-only EAM Stage 16 reference engine. Never opens a live ledger."""

from dataclasses import dataclass, asdict
from datetime import date
import hashlib
import hmac
import json
from pathlib import Path
import re
import sqlite3
import threading
from contextlib import closing, contextmanager
from collections import defaultdict


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("ascii")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(value):
    return sha(canonical(value))


def strict_json(raw):
    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError("duplicate key")
            out[k] = v
        return out
    def nonfinite(_):
        raise ValueError("nonfinite JSON")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)


@dataclass(frozen=True)
class Stamp:
    ledger: str
    generation: int
    parent: str | None
    revision: str
    contents: str


def snapshot(ledger, generation, parent, rows):
    body = dict(ledger=ledger, generation=generation, parent=parent, contents=digest(rows))
    return Stamp(**body, revision=digest(body))


@dataclass(frozen=True)
class Check:
    request: int
    expected_revision: str
    evidence_id: str
    meta_bytes: bytes
    verified_bytes: bytes
    digest: str


def safe_id(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", value)


class Store:
    """SQLite journal, immutable generation rows, scoped per-request token.
    
    Database transactions protect ledger state, not the external service or disk.
    Request arbitration is process-local; database generation CAS spans instances.
    """
    def __init__(self, scratch, ledger="synthetic-eam16"):
        root = Path(scratch).resolve()
        if not root.is_dir() or not (root / ".synthetic-eam16").is_file():
            raise ValueError("isolated scratch with sentinel required")
        if not safe_id(ledger) or not ledger.startswith("synthetic-"):
            raise ValueError("synthetic ledger IDs only")
        self.ledger = ledger
        self.db = root / "isolated-eam16.sqlite3"
        self.lock = threading.RLock()
        self.serial = 0
        self.active = None
        self.used = False
        self.issued = None
        with self.tx() as db:
            db.execute("CREATE TABLE IF NOT EXISTS epochs (rev TEXT PRIMARY KEY, seq_no INTEGER UNIQUE, stamp BLOB, rows BLOB)")
            db.execute("CREATE TABLE IF NOT EXISTS head (one INTEGER PRIMARY KEY CHECK (one=1), rev TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS quarantine (id INTEGER PRIMARY KEY, reason TEXT, request INTEGER, evidence_id TEXT, verified BLOB, current BLOB)")
            s = self._read(db)
            if s is None:
                self._insert(db, snapshot(ledger, 0, None, {}), {})
            elif s[0].ledger != self.ledger:
                raise ValueError("ledger identity mismatch")

    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.db, timeout=3, isolation_level=None)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def _read(self, db):
        raw = db.execute("SELECT stamp, rows FROM epochs JOIN head USING (rev) WHERE one=1").fetchone()
        if raw is None:
            if db.execute("SELECT 1 FROM head").fetchone() is not None or db.execute("SELECT 1 FROM epochs LIMIT 1").fetchone() is not None:
                raise ValueError("head missing or detached")
            return None
        obj = Stamp(**strict_json(raw[0]))
        rows = strict_json(raw[1])
        if obj != snapshot(obj.ledger, obj.generation, obj.parent, rows):
            raise ValueError("inconsistent head")
        return obj, rows

    def _insert(self, db, stamp, rows):
        db.execute("INSERT INTO epochs VALUES (?, ?, ?, ?)", (stamp.revision, stamp.generation, canonical(asdict(stamp)), canonical(rows)))
        db.execute("INSERT INTO head VALUES (1, ?) ON CONFLICT (one) DO UPDATE SET rev=excluded.rev", (stamp.revision,))

    def current(self):
        with self.tx() as db:
            return self._read(db)

    def begin(self, evidence_id):
        if not safe_id(evidence_id):
            raise ValueError("evidence ID")
        with self.lock:
            self.serial += 1
            self.used = False
            self.issued = None
            self.active = (self.serial, evidence_id, self.current()[0].revision)
            return self.active

    def cancel(self):
        with self.lock:
            self.active = None
            self.issued = None

    def verified(self, pointer, meta, data):
        with self.lock:
            if pointer != self.active or self.used:
                return None
            if not isinstance(data, bytes) or not isinstance(meta, dict):
                raise ValueError("invalid verification input")
            serial, evidence_id, rev = pointer
            self.issued = Check(serial, rev, evidence_id, canonical(meta), data, sha(data))
            return self.issued

    def _quarantine(self, db, why, token, now):
        db.execute("INSERT INTO quarantine (reason, request, evidence_id, verified, current) VALUES (?, ?, ?, ?, ?)",
                   (why, token.request, token.evidence_id, token.verified_bytes, now))
        return why

    def commit(self, token, read_current, *, fail_before_commit=False):
        if not isinstance(token, Check):
            raise ValueError("no verified selection")
        with self.lock, self.tx() as db:
            if token is not self.issued or (token.request, token.evidence_id, token.expected_revision) != self.active or self.used:
                return "STALE_REQUEST"
            old, rows = self._read(db)
            eid, meta, current_bytes = read_current()
            if not isinstance(current_bytes, bytes):
                raise ValueError("expected immutable bytes")
            self.used = True
            if old.revision != token.expected_revision:
                return self._quarantine(db, "STALE_GENERATION", token, current_bytes)
            if (eid != token.evidence_id or canonical(meta) != token.meta_bytes or
                    not hmac.compare_digest(sha(current_bytes), token.digest) or current_bytes != token.verified_bytes):
                return self._quarantine(db, "SOURCE_CHANGED", token, current_bytes)
            row = dict(metadata=strict_json(token.meta_bytes), sha256=token.digest, size=len(current_bytes))
            if eid in rows:
                if rows[eid] == row:
                    return "DUPLICATE"
                return self._quarantine(db, "ID_CONFLICT", token, current_bytes)
            rows[eid] = row
            self._insert(db, snapshot(self.ledger, old.generation + 1, old.revision, rows), rows)
            if fail_before_commit:
                raise RuntimeError("synthetic pre-COMMIT interruption")
            return "COMMITTED"

    def history(self):
        with self.tx() as db:
            return [(strict_json(stamp), strict_json(rows)) for stamp, rows in db.execute(
                    "SELECT stamp, rows FROM epochs ORDER BY seq_no")]

    def recovered_from_history(self, history):
        """Validate independent history in isolation; never changes current()."""
        out = []
        for stamp, rows in history:
            s = Stamp(**stamp)
            if (s.ledger != self.ledger or s.generation != len(out) or s.parent != (out[-1].revision if out else None)
                    or s != snapshot(s.ledger, s.generation, s.parent, rows)):
                return None
            out.append(s)
        return out[-1] if out else None

    def quarantine(self):
        with self.tx() as db:
            return db.execute("SELECT reason, evidence_id, verified, current FROM quarantine ORDER BY id").fetchall()


def valid_stamp(stamp):
    def hash_value(value):
        return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None

    if (not isinstance(stamp, Stamp) or not safe_id(stamp.ledger) or
            type(stamp.generation) is not int or stamp.generation < 0 or
            (stamp.parent is not None if stamp.generation == 0 else not hash_value(stamp.parent)) or
            not hash_value(stamp.contents) or not hash_value(stamp.revision)):
        return False
    body = asdict(stamp)
    return body.pop("revision") == digest(body)


def compare_freshness(ledger, verification, receipt, independent_expected):
    """Strict control signal gates review; provenance and availability of witness are prerequisites."""
    if independent_expected is None:
        return "UNKNOWN_STOP"
    if not all(isinstance(x, Stamp) for x in (ledger, verification, receipt, independent_expected)):
        return "INCOMPLETE_STOP"
    if not all(valid_stamp(x) for x in (ledger, verification, receipt, independent_expected)):
        return "INVALID_STAMP_STOP"
    if any(x.ledger != independent_expected.ledger for x in (ledger, verification, receipt)):
        return "WRONG_LEDGER_STOP"
    if not ledger == verification == receipt:
        return "INTERNAL_DIVERGENCE_STOP"
    if ledger.generation < independent_expected.generation:
        return "ROLLBACK_STOP"
    if ledger.generation > independent_expected.generation:
        return "UNATTESTED_NEWER_STOP"
    return "MATCH_REVIEW_ONLY" if ledger == independent_expected else "FORK_STOP"


def _valid_date(value):
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def reconstruct(directory, receipts, verification, certification, provenance, expected_ids, *, as_of):
    """Scan a scratch storage fixture. Output is only a segregated reconstruction candidate.
    
    Caller supplies independently obtained lookup records; dicts do not establish
    that independence. No write to evidence, source, or active ledger is performed.
    """
    if not _valid_date(as_of):
        raise ValueError("explicit as-of ISO date required")
    if directory is None:
        return dict(storage="OFFLINE_OR_UNAVAILABLE", records=[], unregistered=[], activation="HOLD")
    root = Path(directory).resolve()
    if not root.is_dir() or not (root / ".synthetic-eam16").is_file():
        raise ValueError("isolated scratch with sentinel required")
    if any(not safe_id(eid) for eid in expected_ids):
        raise ValueError("invalid expected IDs")
    actual = {p.name.removesuffix(".bin"): p for p in root.glob("*.bin") if safe_id(p.name.removesuffix(".bin"))}
    source = defaultdict(list)
    for row in receipts:
        if isinstance(row, dict) and safe_id(row.get("id")):
            source[row["id"]].append(row)
    ids = sorted(set(expected_ids) | set(actual) | set(source))
    records = []
    for eid in ids:
        defects = []
        candidates = sorted(source.get(eid, []), key=canonical)
        row = candidates[0] if len(candidates) == 1 else {}
        candidate_file = actual.get(eid)
        obs = None
        if candidate_file is not None and not candidate_file.is_symlink() and candidate_file.is_file():
            try:
                b = candidate_file.read_bytes()
                obs = dict(size=len(b), sha256=sha(b))
            except OSError:
                pass
        if obs is None:
            defects.append("原物取得不能")
        if obs is None or type(row.get("size")) is not int or any(obs[k] != row.get(k) for k in ("size", "sha256")):
            defects.append("同一性未確認")
        if len(candidates) > 1:
            defects.append("競合あり")
        ver = verification.get(eid, {})
        cert = certification.get(row.get("location"), {})
        origin = provenance.get(eid, {})
        good_ret = _valid_date(row.get("retain_until"))
        if not row.get("origin") or origin.get("origin") != row["origin"]:
            defects.append("来歴不明")
        if not good_ret:
            defects.append("保持期限不明")
        elif row["retain_until"] < as_of:
            defects.append("保持期限経過")
        if (not row.get("category") or cert.get("category") != row["category"] or cert.get("active") is not True or
                not _valid_date(cert.get("valid_from")) or cert["valid_from"] > as_of):
            defects.append("保存先適格性未確認")
        if (obs is None or ver.get("sha256") != obs["sha256"] or ver.get("location") != row.get("location") or
                ver.get("independent") is not True or not _valid_date(ver.get("date")) or
                ver["date"] > as_of or ver.get("receipt_sha256") != digest(row)):
            defects.append("独立照合未確認")
        if not row.get("receipt_id"):
            defects.append("受領票未確認")
        records.append(dict(id=eid, observed=obs, recorded_retention=row.get("retain_until") if good_ret else None,
                            state="完全復元" if not defects else "部分復元", findings=defects,
                            preservation="HOLD", activation="HOLD",
                            receipt_candidates=[dict(sha256=digest(c), record=c)
                                                for c in candidates] if len(candidates) > 1 else []))
    return dict(storage="ONLINE_SYNTHETIC", records=records,
                unregistered=sorted(set(actual) - set(expected_ids)), activation="HOLD")


def export_history(store, backup_directory):
    """One immutable snapshot per observed head; refuse existing names."""
    root = Path(backup_directory).resolve()
    if (not root.is_dir() or not (root / ".synthetic-eam16-backup").is_file()
            or root == store.db.parent.resolve()):
        raise ValueError("separate synthetic backup directory required")
    history = store.history()
    stamp = store.recovered_from_history(history)
    if stamp is None:
        raise ValueError("bad history")
    src = canonical(history)
    path = root / (stamp.revision + ".json")
    # Exclusive create intentionally leaves an incomplete candidate if writing
    # is interrupted; import checks exact bytes and chain, never promotes.
    with path.open("xb") as f:
        f.write(src)
        f.flush()
    return path, sha(src)


def inspect_backup(store, backup_path, expected_digest):
    """Check candidate bytes and chain; freshness is separately evaluated."""
    path = Path(backup_path)
    if (path.is_symlink() or not re.fullmatch(r"[0-9a-f]{64}\.json", path.name) or
            not (path.parent / ".synthetic-eam16-backup").is_file()):
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if sha(raw) != expected_digest:
        return None
    try:
        stamp = store.recovered_from_history(strict_json(raw))
        return stamp if stamp is not None and path.stem == stamp.revision else None
    except (ValueError, TypeError, KeyError):
        return None
