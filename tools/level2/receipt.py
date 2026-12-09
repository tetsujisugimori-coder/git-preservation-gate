"""Synthetic Level 2 ZIP receipt extension. No real-storage adapter or permit.
Trusted approval provenance/ACL observations are caller responsibilities.
"""
import io
import json
import stat
import zipfile
from pathlib import Path
from tools.stage1b2 import adapter as a


def inspect_zip(data, head, tree):
    """Bounded canonical manifest protocol; no extraction or format guessing."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        if not entries or len(entries) > 4096:
            raise a.Rejected('ZIP_ENTRY_LIMIT')
        names = set()
        total = 0
        for e in entries:
            a.safe_name(e.filename)
            key = e.filename.casefold()
            if key in names:
                raise a.Rejected('ZIP_DUPLICATE')
            names.add(key)
            if e.is_dir() or stat.S_ISLNK(e.external_attr >> 16) or e.flag_bits & 1:
                raise a.Rejected('ZIP_ENTRY_TYPE')
            if e.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise a.Rejected('ZIP_COMPRESSION_UNSUPPORTED')
            total += e.file_size
            if total > a.MAX_BYTES:
                raise a.Rejected('ZIP_EXPANDED_LIMIT')
        # Reading every entry validates CRC, including manifest.
        content = {e.filename: z.read(e) for e in entries}
    m = json.loads(content['manifest.json'])
    if m['head'] != head or m['tree'] != tree:
        raise a.Rejected('ZIP_IDENTITY')
    files = m['files']
    if not isinstance(files, list) or not files:
        raise a.Rejected('ZIP_EMPTY_MANIFEST')
    paths = [f['path'] for f in files]
    if len(set(paths)) != len(paths) or set(paths) != set(content) - {'manifest.json'}:
        raise a.Rejected('ZIP_MANIFEST_SET')
    for f in files:
        b = content[f['path']]
        if type(f['size']) is not int or f['size'] != len(b) or f['sha256'] != a.digest(b):
            raise a.Rejected('ZIP_MANIFEST_CONTENT')
    return dict(status='PASS', entries=len(entries), crc='PASS', paths='PASS',
                manifest='PASS', head=head, tree=tree)


def metadata(request):
    m = request['receipt_metadata']
    for k in ('repository', 'issue_pr', 'artifact_id', 'head', 'tree',
              'environment', 'policy_version', 'policy_commit', 'approval_id',
              'destination_id', 'acquisition_route', 'acquired_at'):
        if not isinstance(m[k], str) or not m[k]:
            raise a.Rejected('METADATA_SCHEMA')
    import re
    for k in ('head', 'tree', 'policy_commit'):
        if not re.fullmatch('[0-9a-f]{40}', m[k]):
            raise a.Rejected('METADATA_OID')
    if len(request['files']) != 1:
        raise a.Rejected('ONE_ZIP_REQUIRED')
    return m


def states(custody, verification):
    return dict(CUSTODY_STATUS=custody, VERIFICATION_STATUS=verification,
                INDEPENDENCE_STATUS='NOT_TESTED', ACCEPTANCE_STATUS=(
                    'FAIL' if 'FAIL' in (custody, verification) else
                    'BLOCKED' if 'BLOCKED' in (custody, verification) else 'PARTIAL'))


def save(request, approval, journal):
    """Fresh caller-owned journal directory. Existing evidence is never replaced.
    Receipt is emitted only after adapter save AND ZIP readback succeed.
    Failures are operation events, never success receipts.
    """
    journal = Path(journal)
    journal.mkdir(mode=0o700)  # atomic reservation; collisions fail closed
    try:
        m = metadata(request)
        a.validate(request, approval)
        if request['level'] != 2 or request['archive_required'] is not True:
            raise a.Rejected('LEVEL2_REQUIRED')
        f = request['files'][0]
        original = a.regular_bytes(Path(request['source_root']) / a.safe_name(f['path']))
        if len(original) != f['size'] or a.digest(original) != f['sha256']:
            raise a.Rejected('SOURCE_MISMATCH')
        check = inspect_zip(original, m['head'], m['tree'])
        out = a.save(request, approval)
        if out['status'] != 'PASS':
            event = dict(kind='save-failure', operation=out,
                         **states(out['status'], 'NOT_TESTED'))
        else:
            saved = Path(request['destination']) / request['attempt_id']
            b = a.regular_bytes(saved / 'data' / f['path'])
            if b != original:
                raise a.Rejected('SAVE_READBACK_MISMATCH')
            inspect_zip(b, m['head'], m['tree'])
            event = dict(kind='save-receipt', schema='level2-synthetic-receipt-1',
                         receipt_id=request['attempt_id'], **m, original_file=f,
                         saved_at_utc=a.timestamp(), actor=request['actor'],
                         request_sha256=a.digest(a.encoded(request)),
                         approval_sha256=a.digest(a.encoded(approval)),
                         storage_receipt_sha256=out['receipt_sha256'],
                         retention_until=approval['retention_until'],
                         access_check=approval['acl_status'], operation=out,
                         retrieval_result='NOT_TESTED', retrieved_sha256=None,
                         all_bytes='NOT_TESTED', zip=check,
                         **states('PASS', 'NOT_TESTED'))
    except (a.Rejected, OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
        status = e.status if isinstance(e, a.Rejected) else 'BLOCKED'
        event = dict(kind='save-failure', reason=e.reason if isinstance(e, a.Rejected) else 'INPUT_OR_IO',
                     **states(status, 'NOT_TESTED'))
    event.update(synthetic_only=True, production_permit=False, recorded_at_utc=a.timestamp())
    a.publish_new(journal / 'save.json', a.encoded(event))
    return event


def verify(request, journal, expected_save_sha256, area):
    """New work area per verification. Append-only child event binds old receipt.
    Direct destination read; no independence/acceptance promotion by this function.
    """
    area = Path(area)
    if not area.is_absolute() or '..' in area.parts:
        raise a.Rejected('AREA_PATH')
    a.no_links(area)
    for root in (Path(request['source_root']), Path(request['destination']), Path(journal)):
        if area == root or area in root.parents or root in area.parents:
            raise a.Rejected('AREA_OVERLAP')
    area.mkdir(mode=0o700)
    old = None
    try:
        rb = a.regular_bytes(Path(journal) / 'save.json')
        if a.digest(rb) != expected_save_sha256:
            raise a.Rejected('RECEIPT_DIGEST')
        old = json.loads(rb)
        if not isinstance(old, dict):
            old = None
            raise a.Rejected('RECEIPT_SCHEMA')
        if old['kind'] != 'save-receipt' or old['request_sha256'] != a.digest(a.encoded(request)):
            raise a.Rejected('RECEIPT_BINDING')
        saved = Path(request['destination']) / request['attempt_id']
        # Prevent a source/workspace copy masquerading as direct storage readback.
        a.no_links(area)
        for root in (Path(request['source_root']), Path(request['destination'])):
            if area == root or area in root.parents or root in area.parents:
                raise a.Rejected('AREA_OVERLAP')
        out = a.retrieve(saved, request['source_root'], old['storage_receipt_sha256'])
        if out['status'] != 'PASS':
            raise a.Rejected(out['reason'], out['status'])
        f = old['original_file']
        b = a.regular_bytes(saved / 'data' / f['path'])
        a.publish_new(area / 'retrieved.zip', b)
        original = a.regular_bytes(Path(request['source_root']) / f['path'])
        if len(b) != f['size'] or a.digest(b) != f['sha256'] or b != original:
            raise a.Rejected('ALL_BYTES_MISMATCH')
        check = inspect_zip(b, old['head'], old['tree'])
        event = dict(kind='verification-event', retrieval_result='PASS',
                     retrieved_size=len(b), retrieved_sha256=a.digest(b),
                     all_bytes='PASS', zip=check, **states('PASS', 'PASS'))
    except (a.Rejected, OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
        status = e.status if isinstance(e, a.Rejected) else 'BLOCKED'
        event = dict(kind='verification-failure', retrieval_result=status,
                     reason=e.reason if isinstance(e, a.Rejected) else 'INPUT_OR_IO',
                     all_bytes='NOT_TESTED', **states(old.get('CUSTODY_STATUS', 'UNKNOWN') if old else 'UNKNOWN', status))
    event.update(parent_receipt_sha256=expected_save_sha256, recorded_at_utc=a.timestamp(),
                 synthetic_only=True, production_permit=False,
                 independence='Same caller unless independently established; shared owner/host not isolated')
    a.publish_new(area / 'verification.json', a.encoded(event))
    return event
