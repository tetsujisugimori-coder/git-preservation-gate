"""EAM17 read-only adapter contract and synthetic transaction core. Not a Drive client."""
from hashlib import sha256
import json
import re
import sqlite3
from secrets import token_hex

def digest(payload):
    return sha256(payload).hexdigest()

def encode(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()

def canonical_manifest(doc):
    return digest(encode(doc))

def token(value):
    return isinstance(value,str) and bool(value) and value.strip()==value

def valid_hash(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-f]{64}", value) is not None

def observation(receipt, before, after, payload, *, pinned_version=None, online=True):
    """Only a trusted adapter may supply observations and a byte-stream version binding.
    Two metadata reads alone are explicitly insufficient. Non-shortcut directly certified chain only."""
    if not online:
        return "OFFLINE_UNKNOWN"
    if before is None or after is None or payload is None:
        return "OBSERVATION_UNKNOWN"
    if any("version" not in ob or not token(ob["version"]) for ob in (before,after)):
        return "VERSION_UNKNOWN"
    for ob in (before,after):
        if ob.get("id") != receipt["id"] or ob.get("shortcut") is not False:
            return "OBJECT_MISMATCH"
        chain = ob.get("parent_chain")
        if not isinstance(chain,list) or not chain or not all(map(token,chain)) or len(set(chain))!=len(chain):
            return "ANCESTRY_UNKNOWN"
        if chain != receipt["certified_parent_chain"]:
            return "ANCESTRY_MISMATCH"
    if before["version"]!=after["version"] or before["parent_chain"]!=after["parent_chain"]:
        return "OBSERVATION_CHANGED"
    if not token(pinned_version):
        return "STREAM_VERSION_UNKNOWN"
    if pinned_version != before["version"]:
        return "STREAM_VERSION_MISMATCH"
    if len(payload)!=receipt["size"] or digest(payload)!=receipt["sha256"]:
        return "BYTES_MISMATCH"
    return "CANDIDATE_ONLY"

def stamp(seq,payload_sha,parent_stamp_sha,committed_at,commit_id,receipt_sha):
    return dict(seq=seq, payload_sha=payload_sha, parent_stamp_sha=parent_stamp_sha,
                committed_at=committed_at, commit_id=commit_id, receipt_sha=receipt_sha)

def valid_stamp(s):
    if not isinstance(s,dict) or set(s)!=set(stamp(0,"","","","","")):
        return False
    if type(s["seq"]) is not int or s["seq"]<0:
        return False
    if not (valid_hash(s["payload_sha"]) and valid_hash(s["receipt_sha"])):
        return False
    if not (token(s["committed_at"]) and token(s["commit_id"])):
        return False
    return s["parent_stamp_sha"] is None if s["seq"]==0 else valid_hash(s["parent_stamp_sha"])

def freshness(local,sources):
    """Fixture trusted-source assumption; does not verify provider independence or signatures."""
    if not sources or any(s is None for s in sources.values()):
        return "WITNESS_UNKNOWN"
    if not valid_stamp(local) or not all(map(valid_stamp,sources.values())):
        return "WITNESS_INVALID"
    pointers = {canonical_manifest(s) for s in sources.values()}
    if len(pointers)>1:
        return "WITNESS_CONFLICT"
    ext=next(iter(sources.values()))
    if local["seq"]<ext["seq"]:
        return "ROLLBACK_DETECTED"
    if local!=ext:
        return "LOCAL_WITNESS_MISMATCH"
    return "AGREES_NOT_INDEPENDENCE_PROOF"

class Stopped(Exception):
    pass

class Trial:
    """SQLite synthetic transaction and separate in-process witness fixture. No live writes."""
    def __init__(self, conn, head):
        self.conn=conn
        conn.execute("CREATE TABLE IF NOT EXISTS heads (slot INTEGER PRIMARY KEY CHECK(slot=1), stamp TEXT NOT NULL)")
        conn.execute("INSERT OR IGNORE INTO heads VALUES(1,?)",(encode(head).decode(),))
        conn.execute("CREATE TABLE IF NOT EXISTS versions (hash TEXT PRIMARY KEY, stamp TEXT NOT NULL)")
        conn.execute("INSERT OR IGNORE INTO versions VALUES(?,?)",(canonical_manifest(head),encode(head).decode()))
        conn.execute("CREATE TABLE IF NOT EXISTS quarantine (event TEXT NOT NULL, expected TEXT, observed TEXT)")
        conn.commit()
        self.latest_ticket=None
        self.pending={}
        conn.execute("CREATE TABLE IF NOT EXISTS version_payloads (hash TEXT PRIMARY KEY, payload BLOB NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS quarantine_payloads (request TEXT, role TEXT, payload BLOB NOT NULL)")
        conn.commit()

    def head(self):
        return json.loads(self.conn.execute("SELECT stamp FROM heads WHERE slot=1").fetchone()[0])

    def begin(self, payload, observed_identity):
        if not token(observed_identity):
            raise ValueError("Expected immutable, nonempty observation identity")
        raw=bytes(payload)
        ident=token_hex(32)
        self.pending[ident]=(digest(raw),observed_identity,canonical_manifest(self.head()),raw)
        self.latest_ticket=ident
        return ident

    def hold(self, reason, ticket, payload):
        self.conn.execute("INSERT INTO quarantine VALUES(?,?,?)",
                          (reason,encode(ticket).decode(),payload.hex()))
        pending=self.pending.get(ticket) if isinstance(ticket,str) else None
        for role, data in (("preview",pending[3] if pending else None),("at_commit",payload)):
            if data is not None:
                self.conn.execute("INSERT INTO quarantine_payloads VALUES(?,?,?)",(ticket if token(ticket) else "unrecognized",role,data))
        self.conn.commit()
        return reason

    def commit(self,ticket,payload,observed_identity,witness,proposal,*,online=True,interrupt=False):
        checked=self.pending.get(ticket) if isinstance(ticket,str) else None
        if checked is None:
            return self.hold("TICKET_UNRECOGNIZED",None,payload)
        if not online:
            return self.hold("OFFLINE_UNKNOWN",ticket,payload)
        if self.latest_ticket!=ticket:
            return self.hold("STALE_RESULT",ticket,payload)
        if not token(observed_identity) or (digest(payload),observed_identity)!=checked[:2]:
            return self.hold("TARGET_CHANGED",ticket,payload)
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            old=self.head()
            if checked[2]!=canonical_manifest(old):
                raise Stopped("GENERATION_CHANGED")
            result=freshness(old,witness)
            if result!="AGREES_NOT_INDEPENDENCE_PROOF":
                raise Stopped(result)
            if (not valid_stamp(proposal) or proposal["seq"]!=old["seq"]+1
                or proposal["parent_stamp_sha"]!=canonical_manifest(old)
                or proposal["payload_sha"]!=digest(payload)):
                raise Stopped("INVALID_SUCCESSOR")
            self.conn.execute("INSERT INTO versions VALUES(?,?)",
                              (canonical_manifest(proposal),encode(proposal).decode()))
            self.conn.execute("INSERT INTO version_payloads VALUES(?,?)", (canonical_manifest(proposal),payload))
            self.conn.execute("UPDATE heads SET stamp=? WHERE slot=1",(encode(proposal).decode(),))
            if interrupt:
                raise Stopped("INTERRUPTED_ROLLED_BACK")
            self.conn.commit()
            return "SYNTHETIC_LOCAL_COMMIT_WITNESS_PENDING"
        except Stopped as e:
            self.conn.rollback()
            return self.hold(str(e),ticket,payload)

def compare_receipts(receipts):
    """No last-writer wins. Identical duplicates collapse; conflicting records survive."""
    candidates={}
    for r in receipts:
        candidates.setdefault(r["evidence_id"],{})[canonical_manifest(r)] = r
    return {k:{"status":"CONFLICT_KEEP_ALL" if len(v)>1 else "CANDIDATE_ONLY",
               "candidates":list(v.values())} for k,v in candidates.items()}
