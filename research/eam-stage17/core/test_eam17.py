import unittest, sqlite3, sys
from eam17 import *

payload=b"isolated synthetic evidence"
changed=b"another synthetic evidence"
r={"id":"abc","certified_parent_chain":["folder","certified"],"size":len(payload),"sha256":digest(payload)}
m={"id":"abc","parent_chain":["folder","certified"],"version":"9007199254740993","shortcut":False}
g0=stamp(0,digest(b"genesis"),None,"2026-12-13T00:00:00Z","commit0",digest(b"r0"))
def child(old=g0, p=payload, name="commit1"):
    return stamp(old["seq"]+1,digest(p),canonical_manifest(old),"2026-12-13T01:00:00Z",name,digest(b"r1"))
g1=child()

class Tests(unittest.TestCase):
    def trial(self):
        return Trial(sqlite3.connect(":memory:"),g0)
    def test_binding(self):
        self.assertEqual(observation(r,m,m,payload,pinned_version=m["version"]),"CANDIDATE_ONLY")
    def test_wrong_copied_id(self):
        self.assertEqual(observation(r,m,{**m,"id":"renamed-copy"},payload,pinned_version=m["version"]),"OBJECT_MISMATCH")
    def test_parent(self):
        self.assertEqual(observation(r,m,{**m,"parent_chain":["other","certified"]},payload,pinned_version=m["version"]),"ANCESTRY_MISMATCH")
    def test_ancestry_unknown(self):
        self.assertEqual(observation(r,m,{**m,"parent_chain":[]},payload,pinned_version=m["version"]),"ANCESTRY_UNKNOWN")
    def test_shortcut(self):
        self.assertEqual(observation(r,m,{**m,"shortcut":True},payload,pinned_version=m["version"]),"OBJECT_MISMATCH")
    def test_revision_opaque(self):
        self.assertEqual(observation(r,m,{**m,"version":"9007199254740992"},payload,pinned_version=m["version"]),"OBSERVATION_CHANGED")
    def test_metadata_not_stream_binding(self):
        self.assertEqual(observation(r,m,m,payload),"STREAM_VERSION_UNKNOWN")
    def test_unknown_and_mismatched_version(self):
        self.assertEqual(observation(r,{**m,"version":None},m,payload),"VERSION_UNKNOWN")
        self.assertEqual(observation(r,m,m,payload,pinned_version="1"),"STREAM_VERSION_MISMATCH")
    def test_bytes_changed(self):
        self.assertEqual(observation(r,m,m,changed,pinned_version=m["version"]),"BYTES_MISMATCH")
    def test_ga1_ledger_only(self):
        self.assertEqual(freshness(g0,{"external":g1}),"ROLLBACK_DETECTED")
    def test_ga2_ledger_receipt_both(self):
        self.assertEqual(freshness({**g0,"receipt_sha":digest(b"old receipt")},{"external":g1}),"ROLLBACK_DETECTED")
    def test_ga3_ledger_audit_both(self):
        outdated_audit={"head":g0,"old_audit":True}
        self.assertEqual(freshness(outdated_audit["head"],{"external":g1}),"ROLLBACK_DETECTED")
    def test_ga4_missing(self):
        self.assertEqual(freshness(g0,{"external":None}),"WITNESS_UNKNOWN")
    def test_ga5_all_revert(self):
        self.assertEqual(freshness(g0,{"external":g0}),"AGREES_NOT_INDEPENDENCE_PROOF")
    def test_ga6_split_witness(self):
        self.assertEqual(freshness(g1,{"one":g1,"two":child(name="different")}),"WITNESS_CONFLICT")
    def test_ga7_after_validate(self):
        t=self.trial(); ticket=t.begin(payload,"observed-id-version")
        self.assertEqual(t.commit(ticket,changed,"observed-id-version",{"fixture":g0},g1),"TARGET_CHANGED")
        self.assertEqual(t.head(),g0)
        self.assertEqual(t.conn.execute("SELECT observed FROM quarantine").fetchone()[0],changed.hex())
        self.assertEqual(t.conn.execute("SELECT role,payload FROM quarantine_payloads ORDER BY role").fetchall(),[("at_commit",changed),("preview",payload)])
    def test_ga8_late(self):
        t=self.trial(); old=t.begin(payload,"a"); t.begin(payload,"b")
        self.assertEqual(t.commit(old,payload,"a",{"fixture":g0},g1),"STALE_RESULT")
    def test_ga9_offline(self):
        t=self.trial(); ticket=t.begin(payload,"a")
        self.assertEqual(t.commit(ticket,payload,"a",{"fixture":g0},g1,online=False),"OFFLINE_UNKNOWN")
    def test_ga10_interrupted(self):
        t=self.trial(); ticket=t.begin(payload,"a")
        self.assertEqual(t.commit(ticket,payload,"a",{"fixture":g0},g1,interrupt=True),"INTERRUPTED_ROLLED_BACK")
        self.assertEqual(t.head(),g0)
        self.assertEqual(t.conn.execute("SELECT COUNT(*) FROM versions").fetchone()[0],1)
    def test_positive_and_replay(self):
        t=self.trial(); ticket=t.begin(payload,"a")
        self.assertEqual(t.commit(ticket,payload,"a",{"fixture":g0},g1),"SYNTHETIC_LOCAL_COMMIT_WITNESS_PENDING")
        self.assertEqual(t.head(),g1)
        self.assertEqual(t.commit(ticket,payload,"a",{"fixture":g0},g1),"GENERATION_CHANGED")
    def test_p2_mutable_identity_rejected(self):
        t=self.trial()
        with self.assertRaises(ValueError):
            t.begin(payload,["preview"])
        self.assertEqual(t.head(),g0)
    def test_p2_modified_token(self):
        t=self.trial(); ident=t.begin(payload,"a")
        self.assertEqual(t.commit((ident,"b"),payload,"b",{"fixture":g0},g1),"TICKET_UNRECOGNIZED")
        self.assertEqual(t.head(),g0)
    def test_p2_fabricated(self):
        t=self.trial(); t.begin(payload,"a")
        self.assertEqual(t.commit("0"*64,payload,"a",{"fixture":g0},g1),"TICKET_UNRECOGNIZED")
        self.assertEqual(t.head(),g0)
    def test_p2_cross_instance(self):
        a=self.trial(); b=self.trial()
        ident=a.begin(payload,"a"); other=b.begin(payload,"b")
        self.assertNotEqual(ident,other)
        self.assertEqual(b.commit(ident,payload,"a",{"fixture":g0},g1),"TICKET_UNRECOGNIZED")
        self.assertEqual(b.head(),g0)
    def test_conflicting_receipts(self):
        a={"evidence_id":"E1","status":"approved"}
        b={"evidence_id":"E1","status":"hold"}
        x=compare_receipts([a,b,a])["E1"]
        self.assertEqual(x["status"],"CONFLICT_KEEP_ALL")
        self.assertEqual(x["candidates"],[a,b])
    def test_invalid_stamp(self):
        self.assertEqual(freshness(g1,{"external":{**g1,"seq":True}}),"WITNESS_INVALID")
if __name__=="__main__":
    unittest.main(verbosity=2)
