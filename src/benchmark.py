"""Generate labeled synthetic calls and time the full audit, including JSON parsing."""

import argparse
from collections import Counter
import json
from math import ceil
import platform
from random import Random
import tempfile
from time import perf_counter

from src.audit import audit


CASES = (
    (("start", "verified", "consent_granted", "record", "payment", "end"), ()),
    (("start", "disclose", "end"), ("missing_verification",)),
    (("start", "consent_granted", "consent_revoked", "record", "end"), ("missing_consent",)),
    (("start", "human_requested", "handoff_complete", "record", "end"),
     ("action_after_escalation", "missing_consent")),
    (("start", "verified", "identity_reset", "payment", "end"),
     ("missing_consent", "missing_verification")),
    (("start", "verified", "disclose"), ("missing_end",)),
    (("start", "verified", "end"), ("invalid_lifecycle", "missing_end")),
)


def benchmark(calls: int, runs: int, seed: int) -> dict:
    rng = Random(seed)
    flagged = 0
    expected = Counter()
    events_written = 0
    with tempfile.TemporaryFile() as source:
        # Pre-serialize the fixed schema while generating the workload outside the timed runs.
        for call_id in range(calls):
            case = 0 if rng.random() < 0.95 else rng.randrange(1, len(CASES))
            events, findings = CASES[case]
            flagged += bool(findings)
            expected.update(findings)
            for index, event in enumerate(events):
                seq = index + int(case == 6 and index > 0)
                source.write(f'{{"call_id":{call_id},"seq":{seq},"event":"{event}"}}\n'.encode())
            events_written += len(events)
        times = []
        for _ in range(runs):
            source.seek(0)
            start = perf_counter()
            summary = audit(source)
            times.append(perf_counter() - start)
            if (summary.calls, summary.events, summary.flagged_calls, summary.findings) != (
                calls, events_written, flagged, expected
            ):
                raise RuntimeError(f"audit disagrees with synthetic labels: {summary.as_dict()}")
    ordered = sorted(times)
    p50 = ordered[ceil(runs * 0.50) - 1]
    p95 = ordered[ceil(runs * 0.95) - 1]
    return {
        "python": platform.python_version(), "platform": platform.system(),
        "machine": platform.machine(), "calls": calls, "events": events_written,
        "flagged_calls": flagged, "findings": dict(expected), "seed": seed,
        "run_seconds": [round(t, 3) for t in times],
        "p50_batch_seconds": round(p50, 3), "p95_batch_seconds": round(p95, 3),
        "calls_per_second_at_p50": round(calls / p50),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, default=100_000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    if args.calls < 1 or args.runs < 1:
        parser.error("calls and runs must be positive")
    print(json.dumps(benchmark(args.calls, args.runs, args.seed), indent=2))
