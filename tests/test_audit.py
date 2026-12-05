import io
from itertools import product
import json
import unittest

from src.audit import InputError, audit
from src.policy import CallAudit


def encode(call_id, events):
    return b"".join(
        (json.dumps({"call_id": call_id, "seq": seq, "event": event}) + "\n").encode()
        for seq, event in enumerate(events)
    )


class PolicyTests(unittest.TestCase):
    def evaluate(self, events):
        call = CallAudit()
        for seq, event in enumerate(("start", *events, "end")):
            call.accept(seq, event)
        return call.finish()

    def test_payment_requires_consent_and_verification(self):
        for consent, verified in product((False, True), repeat=2):
            with self.subTest(consent=consent, verified=verified):
                setup = ["consent_granted"] if consent else []
                if verified:
                    setup.append("verified")
                findings = self.evaluate([*setup, "payment"])
                self.assertEqual("missing_consent" in findings, not consent)
                self.assertEqual("missing_verification" in findings, not verified)

    def test_revocation_and_restoration(self):
        prefix = ["verified", "consent_granted", "consent_revoked"]
        self.assertEqual(self.evaluate([*prefix, "record", "record"]), {"missing_consent": 4})
        self.assertEqual(self.evaluate([*prefix, "consent_granted", "payment"]), {})

    def test_identity_reset_clears_both_permissions(self):
        self.assertEqual(self.evaluate(["verified", "consent_granted", "identity_reset", "payment"]),
                         {"missing_consent": 4, "missing_verification": 4})

    def test_escalation_is_sticky_after_handoff_and_reauthorization(self):
        self.assertEqual(self.evaluate(["human_requested", "handoff_complete", "verified",
                                        "consent_granted", "payment", "disclose", "record"]),
                         {"action_after_escalation": 5})

    def test_handoff_without_request(self):
        self.assertEqual(self.evaluate(["handoff_complete"]), {"unexpected_handoff": 1})

    def test_gap_duplicate_and_invalid_start(self):
        for events in (((0, "start"), (2, "verified")),
                       ((0, "start"), (0, "verified")),
                       ((0, "verified"),),
                       ((0, "start"), (1, "start"))):
            with self.subTest(events=events):
                call = CallAudit()
                for seq, event in events:
                    call.accept(seq, event)
                self.assertIn("invalid_lifecycle", call.finish())
                self.assertIn("missing_end", call.finish())

    def test_events_after_end(self):
        call = CallAudit()
        for seq, event in enumerate(("start", "end", "record")):
            call.accept(seq, event)
        self.assertEqual(call.finish(), {"invalid_lifecycle": 2})


class StreamTests(unittest.TestCase):
    def test_intercall_isolation_and_details(self):
        source = io.BytesIO(encode(5, ["start", "verified", "consent_granted", "end"])
                            + encode(7, ["start", "payment", "end"])
                            + encode(9, ["start"]))
        details = io.StringIO()
        summary = audit(source, details)
        self.assertEqual((summary.calls, summary.events, summary.flagged_calls), (3, 8, 2))
        self.assertEqual(summary.findings,
                         {"missing_consent": 1, "missing_verification": 1, "missing_end": 1})
        self.assertEqual([json.loads(line)["call_id"] for line in details.getvalue().splitlines()], [7, 9])

    def test_descending_id_rejected(self):
        with self.assertRaisesRegex(InputError, "line 2"):
            audit(io.BytesIO(encode(8, ["start"]) + encode(2, ["start"])))

    def test_malformed_input_fails_loudly(self):
        for raw in (b"x" * 1025, b'\xff', b'[]', b'{"call_id":1,"seq":0,"event":"unknown"}',
                    b'{"call_id":true,"seq":0,"event":"start"}',
                    b'{"call_id":1,"call_id":2,"seq":0,"event":"start"}',
                    b'{"call_id":1,"seq":0,"event":"start","text":"private"}'):
            with self.subTest(raw=raw[:20]), self.assertRaisesRegex(InputError, "line 1"):
                audit(io.BytesIO(raw))

    def test_empty_input(self):
        self.assertEqual(audit(io.BytesIO()).calls, 0)
