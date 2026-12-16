#!/usr/bin/env python3
"""Emit a paper decision audit before kickoff; exit 2 if any flag is unverified."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clubalpha.paper_entry_audit import audit_flags
from clubalpha.audit_workflow import gate_report, record_gate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--forecast-lock", type=Path)
    inputs.add_argument("--decisions", type=Path, help="Saved output from the actual PL decision builder")
    parser.add_argument("--journal", type=Path, help="Append strictly pre-kickoff decisions to this journal")
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("audit output already exists")
    now = datetime.now(timezone.utc)
    gate = json.loads(args.gate.read_text()) if args.gate and args.gate.is_file() else None
    if args.journal and not args.decisions:
        parser.error("--journal requires --decisions")
    if args.decisions:
        packet = json.loads(args.decisions.read_text())
        report = (record_gate(args.journal, packet, gate, now) if args.journal
                  else gate_report(packet, gate, now))
    else:
        report = audit_flags(json.loads(args.forecast_lock.read_text()), gate,
                             observed_at=now.isoformat())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Never replace a previously recorded observation.
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print(json.dumps(report["summary"]))
    return 2 if report["summary"]["unverified"] else 0


if __name__ == "__main__":
    sys.exit(main())
