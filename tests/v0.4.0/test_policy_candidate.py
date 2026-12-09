"""Non-production decision-table checks; no services or real evidence."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


def custody(saved, match, original=True):
    storage = 'STORED' if saved and original else 'NOT_STORED'
    if match == 'FAIL':
        verification = 'FAIL'
    elif not original:
        verification = 'MISSING_ORIGINAL'
    else:
        verification = match
    return storage, verification, saved and original and match == 'PASS'


def applicability(required, known_fail):
    if known_fail:
        return True, 'FAIL'
    return (True, 'UNKNOWN') if required else (False, 'NOT_TESTED')


def authorization(scope_matches, current, classification_clear, secret, vault_status):
    if not classification_clear or secret:
        return 'STOP_DANGEROUS_OPERATION'
    if not scope_matches or not current:
        return 'NEED_APPROVAL'
    return 'USE_EXISTING_APPROVAL' if vault_status == 'REUSE' else 'VERIFY_DESTINATION'


def stop_propagation(failed_or_unknown, dependent):
    return 'HOLD' if failed_or_unknown and dependent else 'CONTINUE_INDEPENDENT_WORK'


def registry(same, current, changed, observed):
    return 'REUSE' if same and current and not changed and observed else 'RECHECK'


def retention(operational, provider, mandatory_guarantee=False):
    return 'PASS' if operational and (not mandatory_guarantee or provider is True) else 'HOLD'


def ci(public, standard, finite, stopped=False, separate_cost_clear=True):
    if stopped or not finite or not separate_cost_clear:
        return 'HOLD'
    return 'NO_RUNNER_BUDGET_RECHECK' if public is True and standard is True else 'CHECK_RUNNER_BUDGET'


def review(doc_only, changes_dependency, changes_decision):
    if doc_only and not changes_dependency and not changes_decision:
        return 'READBACK'
    return 'INDEPENDENT_REVIEW' if changes_decision else 'SCOPED_CONTROLS'


def device(routine, report_complete, required_evidence, evidence_present):
    if required_evidence or not routine:
        return 'REVIEW_ORIGINALS' if evidence_present else 'UNKNOWN'
    return 'USE_OWNER_REPORT' if report_complete else 'UNKNOWN'


class Candidate(unittest.TestCase):
    def test_registry(self):
        for facts, expected in [
            ((True, True, False, True), 'REUSE'),
            ((True, True, True, True), 'RECHECK'),
            ((True, False, False, True), 'RECHECK'),
            ((False, True, False, True), 'RECHECK'),
            ((True, True, False, False), 'RECHECK'),
        ]:
            with self.subTest(facts=facts):
                self.assertEqual(registry(*facts), expected)

    def test_retention(self):
        for facts, expected in [
            ((True, None), 'PASS'),
            ((False, True), 'HOLD'),
            ((True, None, True), 'HOLD'),
            ((True, True, True), 'PASS'),
        ]:
            with self.subTest(facts=facts):
                self.assertEqual(retention(*facts), expected)

    def test_custody(self):
        for facts, expected in [
            ((True, 'PASS'), ('STORED', 'PASS', True)),
            ((False, 'PASS'), ('NOT_STORED', 'PASS', False)),
            ((True, 'FAIL'), ('STORED', 'FAIL', False)),
            ((True, 'UNKNOWN'), ('STORED', 'UNKNOWN', False)),
            ((True, 'PASS', False), ('NOT_STORED', 'MISSING_ORIGINAL', False)),
            ((False, 'FAIL'), ('NOT_STORED', 'FAIL', False)),
            ((True, 'FAIL', False), ('NOT_STORED', 'FAIL', False)),
        ]:
            with self.subTest(facts=facts):
                self.assertEqual(custody(*facts), expected)

    def test_device_and_review(self):
        self.assertEqual(device(True, True, False, False), 'USE_OWNER_REPORT')
        self.assertEqual(device(True, False, False, False), 'UNKNOWN')
        self.assertEqual(device(True, True, True, False), 'UNKNOWN')
        self.assertEqual(device(False, True, False, True), 'REVIEW_ORIGINALS')
        self.assertEqual(review(True, False, False), 'READBACK')
        self.assertEqual(review(True, True, False), 'SCOPED_CONTROLS')
        self.assertEqual(review(True, True, True), 'INDEPENDENT_REVIEW')

    def test_cost_separation(self):
        self.assertEqual(ci(True, True, True), 'NO_RUNNER_BUDGET_RECHECK')
        self.assertEqual(ci(True, None, True), 'CHECK_RUNNER_BUDGET')
        self.assertEqual(ci(False, True, True), 'CHECK_RUNNER_BUDGET')
        self.assertEqual(ci(True, False, True), 'CHECK_RUNNER_BUDGET')
        self.assertEqual(ci(True, True, True, separate_cost_clear=False), 'HOLD')
        self.assertEqual(ci(True, True, True, stopped=True), 'HOLD')
        self.assertEqual(ci(True, True, False), 'HOLD')

    def test_applicability_authorization_and_isolation(self):
        self.assertEqual(applicability(False, False), (False, 'NOT_TESTED'))
        self.assertEqual(applicability(True, False), (True, 'UNKNOWN'))
        self.assertEqual(applicability(False, True), (True, 'FAIL'))
        self.assertEqual(authorization(True, True, True, False, 'REUSE'), 'USE_EXISTING_APPROVAL')
        self.assertEqual(authorization(False, True, True, False, 'REUSE'), 'NEED_APPROVAL')
        self.assertEqual(authorization(True, False, True, False, 'REUSE'), 'NEED_APPROVAL')
        self.assertEqual(authorization(True, True, False, False, 'REUSE'), 'STOP_DANGEROUS_OPERATION')
        self.assertEqual(authorization(True, True, True, True, 'REUSE'), 'STOP_DANGEROUS_OPERATION')
        self.assertEqual(authorization(True, True, True, False, 'RECHECK'), 'VERIFY_DESTINATION')
        self.assertEqual(stop_propagation(True, True), 'HOLD')
        self.assertEqual(stop_propagation(True, False), 'CONTINUE_INDEPENDENT_WORK')

    def test_docs_scope_and_links(self):
        folder = ROOT / 'docs/v0.4.0'
        policy = (folder / 'policy.md').read_text(encoding='utf-8')
        for marker in ['未発効', 'production_permit=false', '実運用許可6条件',
                       'NOT_APPLICABLE', 'UNKNOWN', 'FAIL', '直接再取得',
                       '既存案件や他repoへ自動適用しない']:
            self.assertIn(marker, policy)
        for p in sorted(folder.glob('*.md')) + [ROOT / 'README.md']:
            content = p.read_text(encoding='utf-8')
            for target in re.findall(r'\]\(([^)\s]+)\)', content):
                if '://' not in target and target.split('#')[0]:
                    self.assertTrue((p.parent / target.split('#')[0]).exists(),
                                    (p.name, target))
        ledger = (folder / 'registry.md').read_text(encoding='utf-8')
        self.assertIn('有効登録（VERIFIED）はまだない', ledger)
        self.assertNotRegex(ledger, r'[A-Za-z]:\\|chatgpt\.com/library|libfile_')


if __name__ == '__main__':
    unittest.main(verbosity=2)
