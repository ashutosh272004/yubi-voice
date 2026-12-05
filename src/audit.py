"""Stream sorted JSON Lines and report one finding per rule per call."""

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys
from typing import BinaryIO, TextIO

from src.policy import CallAudit, EVENTS


MAX_LINE = 1024
FIELDS = {"call_id", "seq", "event"}


class InputError(ValueError):
    pass


def unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate field")
        result[key] = value
    return result


def parse(raw: bytes) -> tuple[int, int, str]:
    if len(raw) > MAX_LINE:
        raise InputError("event too large")
    try:
        row = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise InputError("invalid JSON event") from exc
    if not isinstance(row, dict) or row.keys() != FIELDS:
        raise InputError("incorrect event fields")
    call_id, seq, event = row["call_id"], row["seq"], row["event"]
    if any(type(number) is not int or not 0 <= number < 2**63 for number in (call_id, seq)):
        raise InputError("invalid call_id or seq")
    if not isinstance(event, str) or event not in EVENTS:
        raise InputError("unknown event")
    return call_id, seq, event


@dataclass
class Summary:
    calls: int = 0
    events: int = 0
    flagged_calls: int = 0
    findings: Counter = field(default_factory=Counter)

    def add_call(self, call_id: int, call: CallAudit, output: TextIO | None) -> None:
        found = call.finish()
        self.calls += 1
        self.flagged_calls += bool(found)
        self.findings.update(found.keys())
        if found and output is not None:
            print(json.dumps({"call_id": call_id, "findings": found}, sort_keys=True), file=output)

    def as_dict(self) -> dict:
        return vars(self)


def audit(source: BinaryIO, output: TextIO | None = None) -> Summary:
    previous = -1
    current = CallAudit()
    summary = Summary()
    line_number = 0
    while raw := source.readline(MAX_LINE + 1):
        line_number += 1
        try:
            call_id, seq, event = parse(raw)
            if call_id < previous:
                raise InputError("call_id decreased")
        except InputError as exc:
            raise InputError(f"line {line_number}: {exc}") from exc
        if call_id != previous:
            if previous >= 0:
                summary.add_call(previous, current, output)
            previous, current = call_id, CallAudit()
        current.accept(seq, event)
        summary.events += 1
    if previous >= 0:
        summary.add_call(previous, current, output)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--details", action="store_true", help="emit flagged call records before summary")
    parser.add_argument("--fail-on-findings", action="store_true", help="return exit status 1 for any finding")
    args = parser.parse_args()
    try:
        with args.input.open("rb") as source:
            summary = audit(source, sys.stdout if args.details else None)
    except (InputError, OSError) as exc:
        print(f"Audit incomplete: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"summary": summary.as_dict()}, sort_keys=True))
    return int(args.fail_on_findings and summary.flagged_calls > 0)


if __name__ == "__main__":
    raise SystemExit(main())
