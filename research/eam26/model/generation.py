"""Read-only synthetic evaluation of independently anchored generations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Version:
    generation: int
    sha256: str


@dataclass(frozen=True)
class Anchor:
    version: Version
    domain: str
    trust_verified: bool


def evaluate(current, certificate, anchors, ledger_domain, backup=None):
    """Return a disposition for a fixed ledger, without installing any copy."""
    trusted = [
        anchor.version
        for anchor in anchors
        if anchor.trust_verified and anchor.domain != ledger_domain
    ]
    if not trusted:
        return "UNKNOWN", "NO_TRUSTED_INDEPENDENT_ANCHOR"

    highest = max(version.generation for version in trusted)
    latest_versions = {version for version in trusted if version.generation == highest}
    if len(latest_versions) > 1:
        return "HOLD", "ANCHOR_DIGEST_CONFLICT"
    latest = latest_versions.pop()

    if current is None:
        if backup == latest:
            return "HOLD", "RESTORE_CANDIDATE_MATCHES_ANCHOR"
        return "HOLD", "NO_VERIFIED_RESTORE_COPY"
    if current.generation < latest.generation:
        return "HOLD", "ROLLBACK_DETECTED"
    if current.generation > latest.generation:
        return "UNKNOWN", "CURRENT_AHEAD_OF_INDEPENDENT_ANCHOR"
    if current.sha256 != latest.sha256:
        return "FAIL", "LEDGER_DIGEST_MISMATCH"
    if certificate != current:
        return "HOLD", "CERTIFICATE_MISSING_OR_MISMATCHED"
    return "PASS", "LEDGER_AND_CERTIFICATE_MATCH_ANCHOR"
