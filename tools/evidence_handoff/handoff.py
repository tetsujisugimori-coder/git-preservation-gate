"""Stage P: synthetic-only save/resume, reusing the PR #35 ZIP protocol."""
from __future__ import annotations

import argparse
import errno
import json
from pathlib import Path
import tempfile
from datetime import datetime, timezone, timedelta
from zipfile import ZipFile

from tools.level2 import receipt as r
from tools.stage1b2 import adapter as a


def overlap(x, y):
    return x == y or x in y.parents or y in x.parents


def snapshot(request, approval, journal_root, verify_root):
    a.validate(request, approval)
    r.metadata(request)
    if request['level'] != 2 or request['archive_required'] is not True:
        raise a.Rejected('LEVEL2_REQUIRED')
    roots = [a.plain_directory(p) for p in
             (request['source_root'], request['destination'], journal_root, verify_root)]
    for i, x in enumerate(roots):
        if any(overlap(x, y) for y in roots[i + 1:]):
            raise a.Rejected('ROOT_OVERLAP')
    return roots


def occupied(path):
    # Propagate unreadable/offline instead of treating it as absent.
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def run(request, approval, journal_root, verify_root, verification_id,
        *, pinned_receipt_hash=None):
    """Never reuse a failed or interrupted attempt. Resume is verification only.

    A pin must be supplied from an independently retained record on resume.
    Rebinding paths across machines changes the existing approval digest.
    """
    try:
        a.identifier(verification_id)
        _, destination, journal_root, verify_root = snapshot(
            request, approval, journal_root, verify_root)
        attempt_id = request['attempt_id']
        journal = journal_root / attempt_id
        evidence_dir = destination / attempt_id
        area = verify_root / verification_id
        if occupied(area):
            return result('BLOCKED', 'VERIFICATION_ID_ALREADY_USED')
        if occupied(journal):
            a.no_links(journal)
            if not pinned_receipt_hash:
                return result('BLOCKED', 'PIN_REQUIRED_NO_REWRITE')
            try:
                pin = a.regular_bytes(journal / 'save.json')
                saved = json.loads(pin)
            except (ValueError, OSError):
                return result('BLOCKED', 'INTERRUPTED_OR_INVALID_JOURNAL')
            if a.digest(pin) != pinned_receipt_hash:
                return result('FAIL', 'RECEIPT_DIGEST_MISMATCH')
            if (not isinstance(saved, dict) or saved.get('kind') != 'save-receipt'
                    or saved.get('approval_sha256') != a.digest(a.encoded(approval))
                    or saved.get('request_sha256') != a.digest(a.encoded(request))):
                return result('BLOCKED', 'NOT_A_BOUND_SUCCESS_RECEIPT')
            mode = 'RESUME_VERIFY_ONLY'
        else:
            if pinned_receipt_hash is not None or occupied(evidence_dir):
                return result('BLOCKED', 'JOURNAL_MISSING_NO_REWRITE')
            saved = r.save(request, approval, journal)
            if saved['kind'] != 'save-receipt':
                return result(saved['CUSTODY_STATUS'], 'SAVE_DID_NOT_COMPLETE', save=saved)
            pinned_receipt_hash = a.digest(a.encoded(saved))
            try:
                pin = a.regular_bytes(journal / 'save.json')
            except (OSError, a.Rejected):
                return result('BLOCKED', 'IMMEDIATE_RECEIPT_READBACK_UNAVAILABLE',
                              save=saved, receipt_sha256=pinned_receipt_hash)
            if a.digest(pin) != pinned_receipt_hash:
                return result('FAIL', 'IMMEDIATE_RECEIPT_READBACK_MISMATCH',
                              save=saved, receipt_sha256=pinned_receipt_hash)
            mode = 'NEW_SAVE'
        try:
            verification = r.verify(request, journal, pinned_receipt_hash, area)
        except (OSError, ValueError, KeyError, TypeError, a.Rejected) as e:
            # The durable save is a separate fact; keep its pin for a new
            # verifier. Do not fabricate an immutable event when writing failed.
            reason = ('NO_SPACE' if isinstance(e, OSError) and e.errno == errno.ENOSPC
                      else 'VERIFICATION_EVENT_UNAVAILABLE')
            return result('BLOCKED', reason, save=saved, receipt_sha256=pinned_receipt_hash,
                          verification=dict(status='BLOCKED', event_recorded='UNKNOWN',
                                            independence='NOT_TESTED'))
        return result(verification['VERIFICATION_STATUS'], mode, save=saved,
                      receipt_sha256=pinned_receipt_hash, verification=verification)
    except a.Rejected as e:
        return result(e.status, e.reason)
    except (OSError, ValueError, KeyError, TypeError) as e:
        reason = 'INCOMPLETE_OR_IO'
        if isinstance(e, OSError) and e.errno == errno.ENOSPC:
            reason = 'NO_SPACE'
        if isinstance(e, FileExistsError):
            reason = 'CONCURRENT_OR_EXISTING_ATTEMPT'
        return result('BLOCKED', reason)


def result(status, reason, **extra):
    return dict(status=status, reason=reason, synthetic_only=True, production_permit=False,
                **extra)


def demo_inputs(root):
    for name in ('source', 'storage', 'journal', 'verification'):
        (root / name).mkdir()
    payload = b'Synthetic example only.\n'
    archive = root / 'source' / 'fixture.zip'
    with ZipFile(archive, 'x') as zf:
        zf.writestr('payload.txt', payload)
        zf.writestr('manifest.json', a.encoded(dict(
            head='1'*40, tree='2'*40, files=[
                dict(path='payload.txt', size=len(payload), sha256=a.digest(payload))])))
    data = archive.read_bytes()
    request = dict(
        synthetic_only=True, risk=dict(confidential=False, destructive=False,
                                       strong_authenticity=False),
        level=2, object_kind='synthetic-evidence', archive_required=True,
        attempt_id='demo', object_id='demo-fixture', mode='handoff', actor='synthetic-demo',
        source_root=str(root / 'source'), destination=str(root / 'storage'),
        files=[dict(path='fixture.zip', size=len(data), sha256=a.digest(data))],
        receipt_metadata=dict(
            repository='example/synthetic', issue_pr='none', artifact_id='demo',
            head='1'*40, tree='2'*40, environment='demo-local',
            policy_version='v0.2.0 runtime fixture', policy_commit='3'*40,
            approval_id='fixture-only', destination_id='tempdir-demo',
            acquisition_route='generated-fixture', acquired_at=a.timestamp()))
    now = datetime.now(timezone.utc)
    approval = dict(authorization_verified=True, synthetic_only=True, production_permit=False,
                    **{k:request[k] for k in ('object_id','actor','source_root','destination','mode')},
                    request_sha256=a.digest(a.encoded(request)), acl_status='PASS',
                    valid_from=(now-timedelta(minutes=5)).isoformat(),
                    valid_until=(now+timedelta(hours=1)).isoformat(),
                    retention_until=(now+timedelta(days=366)).isoformat(),
                    operations=['create','read'], delete_move_overwrite='prohibited')
    return request, approval


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['demo'], help='Generate a fixed synthetic ZIP in a fresh tempdir')
    p.parse_args()
    root = Path(tempfile.mkdtemp(prefix='synthetic-evidence-handoff-')).resolve()
    q, approval = demo_inputs(root)
    event = run(q, approval, root/'journal', root/'verification', 'initial')
    print(json.dumps({'scratch': str(root), 'result': event}, ensure_ascii=False))
    return 0 if event['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
