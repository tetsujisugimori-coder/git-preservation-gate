"""Isolated ledger compare-and-swap model and immutable review receipts."""

from dataclasses import dataclass
from hashlib import sha256
from threading import Lock


def digest(data):
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class LedgerState:
    generation: int
    content: bytes

    @property
    def sha256(self):
        return digest(self.content)


@dataclass(frozen=True)
class Candidate:
    evidence_id: str
    evidence_sha256: str
    qualification_sha256: str
    base_generation: int
    base_sha256: str
    proposed_content: bytes


@dataclass(frozen=True)
class Receipt:
    reviewer: str
    candidate: Candidate
    evidence_sha256: str
    qualification_sha256: str


class Ledger:
    def __init__(self, initial):
        self.state = initial
        self.receipts = []
        self.attempts = []
        self._lock = Lock()

    def record_review(self, candidate, reviewer, evidence, qualification):
        evidence_sha256 = digest(evidence)
        qualification_sha256 = digest(qualification)
        if (
            evidence_sha256 != candidate.evidence_sha256
            or qualification_sha256 != candidate.qualification_sha256
        ):
            raise ValueError("Review inputs did not match candidate")
        receipt = Receipt(reviewer, candidate, evidence_sha256, qualification_sha256)
        with self._lock:
            self.receipts.append(receipt)
        return receipt

    def commit(self, candidate, receipt, evidence, qualification, *, latest_known):
        with self._lock:
            if not latest_known:
                result = "LATEST_UNKNOWN"
            elif self.state.generation != candidate.base_generation:
                result = "GENERATION_CONFLICT"
            elif self.state.sha256 != candidate.base_sha256:
                result = "BASE_CONTENT_CHANGED"
            elif receipt not in self.receipts or receipt.candidate != candidate:
                result = "RECEIPT_CANDIDATE_MISMATCH"
            elif digest(evidence) != receipt.evidence_sha256:
                result = "EVIDENCE_CHANGED"
            elif digest(qualification) != receipt.qualification_sha256:
                result = "QUALIFICATION_CHANGED"
            else:
                self.state = LedgerState(self.state.generation + 1, candidate.proposed_content)
                result = "COMMITTED"
            self.attempts.append((candidate, result))
            return result
