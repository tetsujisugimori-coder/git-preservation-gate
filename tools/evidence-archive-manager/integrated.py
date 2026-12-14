"""Stage 20 unified candidate: operating model, isolated generations, and account reservations.

This module never establishes formal acceptance or grants storage/provider write access.
Attestation adapters are trusted application inputs, not JSON flags or an API exposed to
the browser. No adapter or credentials for any production witness are shipped.
"""
import contextlib
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import journal
import ledger
import operations

SCHEMA = "eam-integrated-1"
AUDIT_TABLES = ("index", "inventory", "receipts")
COUNTED = ("HELD", "PENDING", "UNCERTAIN", "UNRECONCILED")
FRESH_BASIS = ("MEASURED", "PROVIDER")
MAX_OBSERVATION_AGE = timedelta(days=31)
LIMIT = 2**53 - 1
HEX = re.compile(r"[0-9a-f]{64}\Z")
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}\Z")
STATUS_NONE = {"status": "UNKNOWN", "reason": "INDEPENDENT_LIVE_WITNESS_NOT_CONFIGURED",
               "formalAcceptance": False, "allSourcesRollbackDetectable": False}


class Stopped(ledger.Conflict):
    pass


def require(condition, message):
    if not condition:
        raise Stopped(message)


def key(v):
    return isinstance(v, str) and bool(KEY.fullmatch(v))


def sha(v):
    return isinstance(v, str) and bool(HEX.fullmatch(v))


def count(v):
    return type(v) is int and 0 <= v <= LIMIT


def digest(value):
    return journal.digest(journal.encode(value))


def instant(value):
    return operations.observation_time(value).astimezone(timezone.utc)


def tstamp(value):
    require(isinstance(value, datetime) and value.utcoffset() is not None, "TIMEZONE_REQUIRED")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def read_json(raw):
    def invalid(value):
        raise Stopped("INVALID_JSON_CONSTANT")
    return json.loads(raw, object_pairs_hook=journal.unique_object, parse_constant=invalid)


def basis(row, as_of):
    try:
        age = as_of - instant(row["observedAt"])
        return key(row.get("recordedBy")) and sha(row.get("observationSha")) and timedelta(0) <= age <= MAX_OBSERVATION_AGE
    except (KeyError, ValueError, TypeError):
        return False


def audit(section, as_of, *, mode="synthetic"):
    """Same identity + exact locator; hash alone does not identify an original."""
    if not isinstance(section, dict):
        raise Stopped("INVALID_AUDIT_INPUT")
    groups, locators, stores, uncertain = {}, {}, {}, set()
    for s in section.get("coverage", []):
        if not isinstance(s, dict) or not key(s.get("store")):
            uncertain.add("coverage")
            continue
        sid = s["store"]
        stores[sid] = s if sid not in stores else {}
    for table in AUDIT_TABLES:
        for row in section.get(table, []):
            if not isinstance(row, dict) or not all(key(row.get(k)) for k in ("identity", "store", "copy")):
                uncertain.add(table)
                continue
            location = row["store"], row["copy"]
            locators.setdefault(location, set()).add(row["identity"])
            groups.setdefault((row["identity"], *location), {x: [] for x in AUDIT_TABLES})[table].append(row)

    result, candidates = [], []
    divergent = {}
    for (identity, _, _), xs in groups.items():
        for table, rows in xs.items():
            divergent.setdefault(identity, set()).update(
                (r["sha256"], r["size"]) for r in rows
                if sha(r.get("sha256")) and count(r.get("size")))
    for k, xs in sorted(groups.items()):
        identity, sid, copy = k
        idx, inv, receipts = (xs[x] for x in AUDIT_TABLES)
        primary = [r for r in idx if r.get("role") == "primary"]
        legacy = [r for r in idx if r.get("role") == "legacy"]
        scope = stores.get(sid, {})
        coverage = scope.get("state")
        tags = set()
        if (uncertain or coverage not in ("ONLINE", "OFFLINE", "DENIED") or
                len(primary)+len(legacy) != len(idx) or not basis(scope, as_of)):
            tags.add("UNKNOWN")
        if coverage in ("OFFLINE", "DENIED"):
            tags.add(coverage)
        if not primary:
            tags.add("MISSING_LISTING")
        if not inv:
            tags.add("MISSING_ORIGINAL" if coverage == "ONLINE" and scope.get("inventoryComplete") is True
                     and basis(scope, as_of) and not uncertain.intersection({"coverage", "inventory"}) else "UNKNOWN")
        if not receipts:
            tags.add("MISSING_RECEIPT" if section.get("receiptsComplete") is True and "receipts" not in uncertain
                     else "UNKNOWN")
        if max(map(len, (primary, legacy, inv, receipts))) > 1 or len(locators[(sid, copy)]) > 1:
            tags.update(("DUPLICATE", "CONFLICT"))
        if len(divergent[identity]) > 1:
            tags.update(("CONTENT", "CONFLICT"))
        known = [r for x in xs.values() for r in x]
        if any(not sha(r.get("sha256")) or not count(r.get("size")) for r in known):
            tags.add("UNKNOWN")
        if any(type(r.get("generation")) is not int or r["generation"] < 1 for r in idx):
            tags.add("UNKNOWN")
        elif any(r["generation"] != section.get("generation") for r in idx):
            tags.add("GENERATION")
        classification = {r["classification"] for r in known if key(r.get("classification"))}
        classes = scope.get("classes", [])
        if len(classification) > 1 or (classes and not classification.issubset(classes)):
            tags.add("CLASSIFICATION")
        if not classification or not classes or scope.get("recognition") != "VERIFIED" or any(
                not key(r.get("classification")) for r in known):
            tags.add("UNKNOWN")
        for r in receipts:
            try:
                until = instant(r["retainUntil"])
                if until <= as_of:
                    tags.add("EXPIRED")
                if any(instant(s["retainUntil"]) != until for s in idx):
                    tags.add("DEADLINE")
            except (KeyError, TypeError, ValueError):
                tags.add("DEADLINE")
            if not sha(r.get("receiptSha")) or r.get("provenance") != "VERIFIED" or not basis(r, as_of):
                tags.add("UNKNOWN")
        if not receipts:
            tags.add("DEADLINE")
        if coverage == "ONLINE" and any(r.get("readback") != "VERIFIED" or not basis(r, as_of) for r in inv):
            tags.add("UNKNOWN")
        clean = not tags and len(primary) == len(inv) == len(receipts) == 1
        result.append({"identity": identity, "store": sid, "copy": copy, "primary": len(primary),
                       "legacy": len(legacy), "inventory": len(inv), "receipts": len(receipts),
                       "status": sorted(tags) or (["FIXTURE_MATCH" if mode == "synthetic" else "RECORDED_MATCH"] if clean else ["UNKNOWN"])})
        if tags == {"MISSING_LISTING"} and len(legacy) == len(inv) == len(receipts) == 1:
            candidates.append({"identity": identity, "store": sid, "copy": copy,
                               "sourceSetSha": digest(xs), "kind": "COPY_LISTING" if any(
                                   other[0] == identity and other != k and any(
                                       r.get("role") == "primary" for r in part["index"])
                                   for other, part in groups.items()) else "IDENTITY_LISTING",
                               "reviewOnly": True})
    return {"mode": "READ_ONLY", "basis": mode, "formalAcceptance": False, "rows": result, "candidates": candidates,
            "invalidDatasets": sorted(uncertain), "coverage": list(stores.values())}


ROADMAP = ("基本保全管理", "物理保全統合", "保全自動化", "横断連携", "高度な保全・復旧")


def assemble(document, as_of):
    base = operations.make_view(document, as_of.astimezone(operations.JST).date())
    ext = document.get("integration", {})
    require(isinstance(ext, dict) and set(ext) <= {"schema", "audit", "accountCapacity"}, "INVALID_EXTENSION")
    require(not ext or ext["schema"] == SCHEMA, "INVALID_EXTENSION_SCHEMA")
    mode = document["mode"]
    if mode == "synthetic":
        operations.verify_public_view(document)
    attested = ext.get("accountCapacity", [])
    accounts = [account_view(row, [], as_of) for row in attested]
    require(len({(r["service"], r["account"]) for r in accounts}) == len(accounts), "DUPLICATE_ACCOUNT")
    return {**base, "integration": {
        "audit": audit(ext.get("audit", {}), as_of, mode=mode),
        "recovery": dict(STATUS_NONE), "capacity": accounts,
        "completion": [{"stage": n, "title": title, "status": "HOLD" if n == 1 else "NOT_TESTED"}
                       for n, title in enumerate(ROADMAP, start=1)],
        "notice": "復元・監査・容量は別判定。表示の一致から正式保全・正式受入を推認しない。",
    }}


def build_view(document, as_of_date):
    """Use for offline display: capacity freshness is evaluated at end of specified JST day."""
    return assemble(document, datetime.combine(as_of_date, datetime.max.time(), operations.JST))


def account_view(sample, reservations, now):
    require(all(key(sample.get(k)) for k in ("service", "account")) and isinstance(sample.get("source"), str)
            and bool(sample["source"]), "CAPACITY_PROVENANCE_REQUIRED")
    total, used = sample.get("total"), sample.get("used")
    require(count(total) and total > 0 and count(used) and used <= total, "INVALID_CAPACITY_BYTES")
    at = instant(sample["observedAt"])
    valid = sample.get("basis") in FRESH_BASIS and timedelta(0) <= now-at <= MAX_OBSERVATION_AGE
    unsettled = sum(r["size"] for r in reservations if r["state"] in COUNTED and
                    not (r["state"] == "HELD" and instant(r["expiresAt"]) <= now))
    projected = used + unsettled
    def level(amount):
        return ("CONFIRM_90" if amount * 100 >= total * 90 else
                "WARN_80" if amount * 100 >= total * 80 else "OK")
    return {**sample, "availableBytes": total-used, "outstandingBytes": unsettled, "projectedBytes": projected,
            "status": "CURRENT" if valid else "STALE_OR_UNVERIFIED", "actualLevel": level(used),
            "projectedLevel": level(projected), "actualPct": used*100/total, "projectedPct": projected*100/total}

# Source identifiers are configured by the application in a trusted boundary, not taken
# from the payload. A verifier must authenticate nonce-bound responses using a pinned
# external identity. Tested with synthetic signers; no real endpoint is configured.
class Witnesses:
    def __init__(self, sources, fetch, verify, *, independent_domain=None, max_age=timedelta(seconds=10)):
        require(isinstance(sources, (tuple, list)) and len(sources) >= 2 and
                all(key(s) for s in sources) and len(sources) == len(set(sources)), "WITNESS_POLICY_INVALID")
        self.sources = tuple(sorted(sources))
        self.fetch, self.verify, self.domain = fetch, verify, independent_domain
        self.max_age = max_age

    def observe(self, base, candidate_sha, clock):
        require(callable(self.domain) and self.domain(self.sources) is True,
                "INDEPENDENT_FAILURE_DOMAINS_NOT_VERIFIED")
        nonce = secrets.token_hex(32)
        started = clock()
        request = {"nonce": nonce, "catalog": base["catalog"], "generation": base["seq"],
                   "candidateSha": candidate_sha, "sources": list(self.sources)}
        pins = []
        for source in self.sources:
            try:
                reply = self.fetch(source, read_json(journal.encode(request)))
            except (ConnectionError, TimeoutError, OSError, KeyError) as err:
                raise Stopped("WITNESS_OFFLINE_OR_DENIED") from err
            require(isinstance(reply, dict) and set(reply) == {"payload", "signature"}, "WITNESS_UNAVAILABLE")
            payload = reply["payload"]
            require(isinstance(payload, dict) and self.verify(source, journal.encode(payload), reply["signature"]) is True,
                    "WITNESS_AUTHENTICATION_FAILED")
            require(set(payload) == {"source", "request", "observedAt", "floor", "ticketSha"} and
                    payload["source"] == source and payload["request"] == request, "WITNESS_WRONG_REQUEST")
            observed = instant(payload["observedAt"])
            require(started <= observed <= clock() and clock()-started <= self.max_age, "WITNESS_STALE")
            require(type(payload["floor"]) is int and 1 <= payload["floor"] <= base["seq"]
                    and payload["ticketSha"] == digest(base), "WITNESS_ROLLBACK_OR_CONFLICT")
            pins.append((source, payload["floor"], payload["ticketSha"]))
        return pins


def validate_sources(sources):
    require(isinstance(sources, list) and all(isinstance(r, dict) and set(r) == {"id", "sha256"}
            and key(r["id"]) and sha(r["sha256"]) for r in sources), "INVALID_SOURCE_SET")
    require(len({r["id"] for r in sources}) == len(sources), "DUPLICATE_SOURCE")
    return sorted(({"id": r["id"], "sha256": r["sha256"]} for r in sources), key=lambda r: r["id"])


def ticket(catalog, seq, raw, parent, sources):
    return {"catalog": catalog, "seq": seq, "ledgerSha": journal.digest(raw),
            "parentTicketSha": digest(parent) if parent else None,
            "sourceSetSha": digest(sources)}


class Trial:
    """Synthetic-only local SQLite production-ineligible checkout/restore machinery.

    Parent directory must be a fresh explicitly isolated directory. SQLite FULL assumes
    a local, exclusive SQLite writer and correctly implemented fsync; not proof of disk
    durability on network/synchronized folders. External observations are a bounded-time
    condition, not a distributed compare-and-swap, and cannot detect all-source rollback.
    """

    DB_NAME = "eam20-synthetic.sqlite"

    def __init__(self, directory, *, clock=lambda: datetime.now(timezone.utc)):
        parent = Path(directory)
        require(parent.is_dir() and not parent.is_symlink(), "ISOLATED_DIRECTORY_REQUIRED")
        self.path = parent / self.DB_NAME
        self.clock = clock

    @contextlib.contextmanager
    def db(self, write=False):
        selected = self.path
        require(selected.is_file() and not selected.is_symlink(), "MISSING_OR_UNSAFE_TRIAL_DB")
        suffix = "?mode=rw" if write else "?mode=ro"
        with contextlib.closing(sqlite3.connect(selected.resolve().as_uri()+suffix, uri=True,
                                                isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            require(db.execute("PRAGMA application_id").fetchone()[0] == 1161907504, "NOT_SYNTHETIC_TRIAL_DB")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    def initialize(self, raw, catalog, sources=None):
        require(key(catalog), "INVALID_CATALOG_ID")
        data = ledger.load_snapshot(raw)
        require(data["mode"] == "synthetic", "LIVE_LEDGER_WRITE_FORBIDDEN")
        sources = validate_sources([] if sources is None else sources)
        require(not any(self.path.parent.iterdir()), "FRESH_ISOLATED_DIRECTORY_REQUIRED")
        os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
              BEGIN IMMEDIATE;
              PRAGMA application_id=1161907504;
              CREATE TABLE generations(seq INTEGER PRIMARY KEY,ticket BLOB NOT NULL,raw BLOB NOT NULL,sources BLOB NOT NULL);
              CREATE TABLE proposals(id TEXT PRIMARY KEY,pin TEXT NOT NULL,body BLOB NOT NULL);
              CREATE TABLE observations(service TEXT NOT NULL,account TEXT NOT NULL,body BLOB NOT NULL,
                                         PRIMARY KEY(service,account));
              CREATE TABLE reservations(id TEXT PRIMARY KEY,service TEXT NOT NULL,account TEXT NOT NULL,
                                         object_key TEXT NOT NULL,state TEXT NOT NULL,body BLOB NOT NULL);
              CREATE UNIQUE INDEX active_object_reservation ON reservations(service,account,object_key)
              WHERE state NOT IN ('FAILED','EXPIRED');
              CREATE TABLE events(seq INTEGER PRIMARY KEY,kind TEXT NOT NULL,body BLOB NOT NULL);
              COMMIT;
            """)
            with db:
                initial = ticket(catalog, 1, raw, None, sources)
                db.execute("INSERT INTO generations VALUES (1,?,?,?)",
                           (journal.encode(initial), raw, journal.encode(sources)))
        return initial

    def _history(self, db):
        previous = None
        for row in db.execute("SELECT * FROM generations ORDER BY seq"):
            generation = read_json(row["ticket"])
            sources = validate_sources(read_json(row["sources"]))
            require(row["seq"] == (previous["seq"]+1 if previous else 1), "GENERATION_GAP")
            require(generation == ticket(generation["catalog"], row["seq"], row["raw"], previous, sources)
                    and (not previous or generation["catalog"] == previous["catalog"]),
                    "GENERATION_OR_HASH_MISMATCH")
            previous = generation
        require(previous is not None, "LEDGER_MISSING")
        return previous

    def head(self):
        with self.db() as db:
            return self._history(db)

    def _event(self, db, kind, body):
        raw = journal.encode({**body, "observedAt": tstamp(self.clock()), "formalAcceptance": False})
        db.execute("INSERT INTO events(kind,body) VALUES (?,?)", (kind, raw))

    @staticmethod
    def _sources(reader, expected):
        try:
            observed = validate_sources(reader())
        except (OSError, ValueError) as err:
            raise Stopped("SOURCE_SET_UNAVAILABLE") from err
        require(observed == expected, "SOURCE_SET_CHANGED")

    def prepare(self, raw, sources, witnesses, read_sources):
        raw = bytes(raw)
        require(ledger.load_snapshot(raw)["mode"] == "synthetic", "LIVE_LEDGER_WRITE_FORBIDDEN")
        expected = validate_sources(sources)
        with self.db(write=True) as db:
            base = self._history(db)
            candidate_digest = digest(ledger.load_snapshot(raw))
            require(not any(digest(ledger.load_snapshot(x[0])) == candidate_digest for x in
                            db.execute("SELECT raw FROM generations")), "OLD_CONTENT_REQUIRES_SEPARATE_RESTORE")
            self._sources(read_sources, expected)
            body = {"base": base, "rawHex": raw.hex(), "sources": expected,
                    "witnessSources": list(witnesses.sources)}
            pin = digest(body)
            observed = witnesses.observe(base, pin, self.clock)
            candidate = secrets.token_hex(16)
            db.execute("INSERT INTO proposals VALUES (?,?,?)", (candidate, pin, journal.encode(body)))
            self._event(db, "REVIEW_CANDIDATE", {"id": candidate, "pin": pin, "witnesses": observed})
            return {"id": candidate, "sha256": pin, "base": base, "status": "REVIEW_ONLY"}

    def commit(self, candidate_id, reviewed_pin, witnesses, read_candidate, read_sources, *, fault=None):
        """Return conditional synthetic success; a failed transaction leaves the candidate intact."""
        with self.db(write=True) as db:
            row = db.execute("SELECT pin,body FROM proposals WHERE id=?", (candidate_id,)).fetchone()
            require(row is not None, "CANDIDATE_MISSING_OR_USED")
            body = read_json(row["body"])
            require(digest(body) == row["pin"] == reviewed_pin, "REVIEW_TARGET_CHANGED")
            base = self._history(db)
            require(body["base"] == base, "COMPARE_AND_SWAP_CONFLICT")
            require(body["witnessSources"] == list(witnesses.sources), "WITNESS_SET_CHANGED")
            raw = bytes.fromhex(body["rawHex"])
            require(ledger.load_snapshot(raw)["mode"] == "synthetic", "LIVE_LEDGER_WRITE_FORBIDDEN")
            observation_start = self.clock()
            observed = witnesses.observe(base, reviewed_pin, self.clock)
            require(read_candidate() == raw, "CANDIDATE_BYTES_CHANGED")
            self._sources(read_sources, body["sources"])
            require(timedelta(0) <= self.clock() - observation_start <= witnesses.max_age,
                    "WITNESSES_TOO_OLD_AT_COMMIT")
            content_digest = digest(ledger.load_snapshot(raw))
            require(not any(digest(ledger.load_snapshot(x[0])) == content_digest for x in
                            db.execute("SELECT raw FROM generations")), "OLD_CONTENT_REQUIRES_SEPARATE_RESTORE")
            nxt = ticket(base["catalog"], base["seq"]+1, raw, base, body["sources"])
            db.execute("INSERT INTO generations VALUES (?,?,?,?)",
                       (nxt["seq"], journal.encode(nxt), raw, journal.encode(body["sources"])))
            if fault is not None:
                fault()
            self._event(db, "SYNTHETIC_COMMIT", {"id": candidate_id, "ticket": nxt, "witnesses": observed})
            db.execute("DELETE FROM proposals WHERE id=?", (candidate_id,))
            require(timedelta(0) <= self.clock() - observation_start <= witnesses.max_age,
                    "WITNESSES_TOO_OLD_AT_TRANSACTION_PUBLICATION")
        return {"status": "CONDITIONAL_MATCH", "ticket": nxt, "formalAcceptance": False,
                "allSourcesRollbackDetectable": False, "externalWitnessPublication": "NOT_PERFORMED"}

    def export_generation(self, path, seq):
        with self.db() as db:
            self._history(db)
            row = db.execute("SELECT raw,ticket FROM generations WHERE seq=?", (seq,)).fetchone()
            require(row is not None, "GENERATION_UNAVAILABLE")
            raw, anchor = row
        target = Path(path)
        require(target.parent.resolve(strict=True) == self.path.parent.resolve(strict=True) and
                target.suffix == ".json", "RESTORE_TARGET_OUTSIDE_ISOLATION")
        with target.open("xb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        require(target.read_bytes() == raw, "RESTORE_BYTES_MISMATCH")
        return {"status": "BYTES_RESTORED", "ticket": read_json(anchor), "latestness": "UNKNOWN",
                "formalAcceptance": False}

    def _lookup(self, db, rid):
        row = db.execute("SELECT body,state FROM reservations WHERE id=?", (rid,)).fetchone()
        require(row is not None, "RESERVATION_MISSING")
        body = read_json(row["body"])
        require(body["state"] == row["state"], "RESERVATION_STATE_MISMATCH")
        return body

    def _open_reservations(self, db, service, account):
        return [read_json(x["body"]) for x in db.execute(
            "SELECT body FROM reservations WHERE service=? AND account=? ORDER BY id", (service, account))]

    def _capacity(self, db, service, account, now):
        row = db.execute("SELECT body FROM observations WHERE service=? AND account=?", (service, account)).fetchone()
        require(row is not None, "CAPACITY_UNKNOWN")
        return account_view(read_json(row["body"]), self._open_reservations(db, service, account), now)

    def observe_capacity(self, sample, *, reconciliation=None, authenticate=None):
        """Explicit included-write IDs only. Unknown or unproved writes continue to count."""
        sample = read_json(journal.encode(sample))
        reconciliation = read_json(journal.encode(reconciliation or {}))
        with self.db(write=True) as db:
            now = self.clock()
            observation = account_view(sample, [], now)
            service, account = observation["service"], observation["account"]
            require(observation["status"] == "CURRENT", "CAPACITY_SAMPLE_STALE_OR_NOT_MEASURED")
            prior = db.execute("SELECT body FROM observations WHERE service=? AND account=?", (service, account)).fetchone()
            if prior:
                require(instant(sample["observedAt"]) > instant(read_json(prior["body"])["observedAt"]),
                        "CAPACITY_OBSERVATION_NOT_NEWER")
            if reconciliation:
                require(callable(authenticate) and authenticate(sample, reconciliation) is True,
                        "UNVERIFIED_ACCOUNT_SETTLEMENT")
            for rid, proof in reconciliation.items():
                r = self._lookup(db, rid)
                require((r["service"], r["account"]) == (service, account) and
                        r["state"] == "UNRECONCILED" and proof == r["receiptSha"] and
                        instant(sample["observedAt"]) >= instant(r["committedAt"]),
                        "SETTLEMENT_IDENTITY_MISMATCH")
                self._update(db, r, "SETTLED")
            db.execute("""INSERT INTO observations VALUES (?,?,?)
                        ON CONFLICT(service,account) DO UPDATE SET body=excluded.body""",
                       (service, account, journal.encode(sample)))
            self._event(db, "ACCOUNT_CAPACITY", {"service": service, "account": account,
                                                   "sampleSha": digest(sample), "included": sorted(reconciliation)})
            return self._capacity(db, service, account, now)

    def account(self, service, account):
        with self.db() as db:
            return self._capacity(db, service, account, self.clock())

    def _expire_unstarted(self, db, service, account, now):
        for prior in self._open_reservations(db, service, account):
            if prior["state"] == "HELD" and instant(prior["expiresAt"]) <= now:
                self._update(db, prior, "EXPIRED")

    def _still_current(self, sample, request):
        now = self.clock()
        require(now < instant(request["expiresAt"]) and
                timedelta(0) <= now - instant(sample["observedAt"]) <= MAX_OBSERVATION_AGE,
                "AUTHORIZATION_EXPIRED_DURING_CHECK")

    def reserve(self, request, *, confirm=None, admit=None):
        require(isinstance(request, dict) and set(request) == {"id", "service", "account", "store",
                "object", "project", "actor", "size", "expiresAt"}, "INVALID_RESERVATION_REQUEST")
        request = read_json(journal.encode(request))
        require(all(key(request[k]) for k in ("id", "service", "account", "store", "object", "project", "actor"))
                and count(request["size"]) and request["size"] > 0, "INVALID_RESERVATION_IDENTITY")
        with self.db(write=True) as db:
            now = self.clock()
            require(instant(request["expiresAt"]) > now, "RESERVATION_EXPIRED")
            self._expire_unstarted(db, request["service"], request["account"], now)
            prior = db.execute("SELECT body FROM reservations WHERE id=?", (request["id"],)).fetchone()
            if prior:
                current = read_json(prior["body"])
                require(current["requestSha"] == digest(request), "RESERVATION_ID_REUSE")
                return current
            # Storage certification is a distinct check; a positive capacity result
            # cannot authorize a destination restricted by the case or central policy.
            sample = self._capacity(db, request["service"], request["account"], now)
            self._allow(request, sample, request["size"], confirm, admit, "RESERVE")
            self._still_current(sample, request)
            body = {**request, "state": "HELD", "requestSha": digest(request)}
            try:
                db.execute("INSERT INTO reservations VALUES (?,?,?,?,?,?)",
                           (body["id"], body["service"], body["account"], body["object"],
                            body["state"], journal.encode(body)))
            except sqlite3.IntegrityError as err:
                raise Stopped("OBJECT_ALREADY_RESERVED") from err
            self._event(db, "RESERVED", {"id": body["id"]})
            return body

    @staticmethod
    def _allow(request, sample, delta, confirm, admit, phase):
        projected = sample["projectedBytes"] + delta
        require(sample["status"] == "CURRENT" and projected <= sample["total"],
                "CAPACITY_UNKNOWN_STALE_OR_INSUFFICIENT")
        # Admission adapters must apply the recognized repository-specific thresholds,
        # class/ACL and trusted version. They receive the same account sample and total
        # both times; transition into PENDING does not count its own reservation twice.
        binding = {"phase": phase, "requestSha": request.get("requestSha") or digest(request),
                   "sampleSha": digest(sample), "projectedBytes": projected}
        require(callable(admit) and admit(request.copy(), binding.copy(), sample.copy()) is True,
                "DESTINATION_ADMISSION_NOT_VERIFIED")
        if projected*100 >= sample["total"]*90:
            require(callable(confirm) and confirm(binding.copy()) is True, "INDIVIDUAL_CONFIRMATION_REQUIRED")

    def _update(self, db, row, state, **metadata):
        updated = {**row, **metadata, "state": state}
        db.execute("UPDATE reservations SET state=?,body=? WHERE id=?",
                   (state, journal.encode(updated), row["id"]))
        self._event(db, state, {"id": row["id"]})
        return updated

    def start(self, rid, *, confirm=None, admit=None):
        """Mark an isolated planned reservation pending; never upload evidence."""
        with self.db(write=True) as db:
            row, now = self._lookup(db, rid), self.clock()
            require(row["state"] == "HELD" and instant(row["expiresAt"]) > now, "NO_LIVE_RESERVATION")
            sample = self._capacity(db, row["service"], row["account"], now)
            self._allow(row, sample, 0, confirm, admit, "START")
            self._still_current(sample, row)
            return self._update(db, row, "PENDING")

    def record_result(self, rid, transcript, *, authenticate=None):
        """Record simulation outcomes, keep uncertain bytes reserved across timeout."""
        transcript = read_json(journal.encode(transcript))
        with self.db(write=True) as db:
            row, now = self._lookup(db, rid), self.clock()
            require(row["state"] in {"PENDING", "UNCERTAIN"}, "NOT_PENDING")
            outcome = transcript.get("outcome")
            if outcome == "UNCERTAIN":
                return self._update(db, row, "UNCERTAIN")
            require(callable(authenticate) and authenticate(row.copy(), transcript.copy()) is True,
                    "RESULT_NOT_AUTHENTICATED")
            require(transcript.get("requestSha") == row["requestSha"], "RESULT_NOT_BOUND_TO_RESERVATION")
            if outcome == "CONFIRMED_ABSENT":
                return self._update(db, row, "FAILED")
            require(outcome == "COMMITTED" and sha(transcript.get("receiptSha")) and
                    count(transcript.get("actualSize")), "INVALID_UPLOAD_RECEIPT")
            return self._update(db, row, "UNRECONCILED",
                                size=transcript["actualSize"], receiptSha=transcript["receiptSha"],
                                overrun=transcript["actualSize"] > row["size"], committedAt=tstamp(now))


def isolate_reconstruction(document, source_manifest, *, source_readback, output, as_of):
    """Generate a pinned review packet, not an updated current/legacy operations catalog.

    Only caller-approved files/records are read. A readback adapter returns the exact
    SHA-256 of retrieved source objects rather than declaring a verified Boolean.
    Absent current independent evidence, applicability stays HOLD.
    """
    require(callable(source_readback), "SOURCE_READBACK_ADAPTER_REQUIRED")
    data = read_json(journal.encode(document))
    manifest = validate_sources(source_manifest)
    require(bool(manifest), "EMPTY_SOURCE_MANIFEST")
    require(validate_sources(source_readback()) == manifest, "RECONSTRUCTION_SOURCE_SET_MISMATCH")
    report = assemble(data, as_of)
    envelope = {"schema": "eam-review-reconstruction-1", "mode": data["mode"],
                "catalogSha": digest(data), "sourceManifest": manifest,
                "sourceSetSha": digest(manifest), "candidates": report["integration"]["audit"]["candidates"],
                "status": "HOLD", "latestness": "UNKNOWN", "formalAcceptance": False,
                "reason": "Independent live generation and final applicability not demonstrated"}
    if data["mode"] == "synthetic":
        operations.verify_public_view(envelope)
    require(validate_sources(source_readback()) == manifest, "RECONSTRUCTION_SOURCE_SET_CHANGED")
    raw = journal.encode(envelope)
    with Path(output).open("xb") as out:
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    require(Path(output).read_bytes() == raw, "RECONSTRUCTION_PACKET_READBACK_MISMATCH")
    return {"envelope": envelope, "sha256": journal.digest(raw)}
