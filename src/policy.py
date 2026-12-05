"""Evaluate structured events emitted by a trusted call gateway."""

from dataclasses import dataclass, field


EVENTS = frozenset({
    "start", "consent_granted", "consent_revoked", "verified", "identity_reset",
    "record", "disclose", "payment", "human_requested", "handoff_complete", "end",
})
RESTRICTED = frozenset({"record", "disclose", "payment"})


@dataclass
class CallAudit:
    expected: int = 0
    consent: bool = False
    verified: bool = False
    escalated: bool = False
    ended: bool = False
    invalid: bool = False
    findings: dict[str, int] = field(default_factory=dict)

    def flag(self, code: str, sequence: int) -> None:
        self.findings.setdefault(code, sequence)

    def accept(self, sequence: int, event: str) -> None:
        if self.invalid:
            return
        if sequence != self.expected or (sequence == 0) != (event == "start") or self.ended:
            self.flag("invalid_lifecycle", sequence)
            self.invalid = True
            return
        self.expected += 1
        if event in RESTRICTED and self.escalated:
            self.flag("action_after_escalation", sequence)
        if event in {"record", "payment"} and not self.consent:
            self.flag("missing_consent", sequence)
        if event in {"disclose", "payment"} and not self.verified:
            self.flag("missing_verification", sequence)

        if event == "consent_granted":
            self.consent = True
        elif event == "consent_revoked":
            self.consent = False
        elif event == "verified":
            self.verified = True
        elif event in {"identity_reset", "human_requested"}:
            self.consent = self.verified = False
            if event == "human_requested":
                self.escalated = True
        elif event == "handoff_complete" and not self.escalated:
            self.flag("unexpected_handoff", sequence)
        elif event == "end":
            self.ended = True

    def finish(self) -> dict[str, int]:
        if not self.ended:
            self.flag("missing_end", self.expected)
        return self.findings
