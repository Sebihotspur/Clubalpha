#!/usr/bin/env python3
"""Record official PL evidence or read statuses for the existing Dot job."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.audit_workflow import model_pin, read_json, register_schedule, write_new
from clubalpha.fixture_audit import (alert_batches, append, digest, index_journals, metrics,
                                     publication_metrics, require, summary, validate_lock)
from clubalpha.paper_entry_audit import football_first_reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, default=ROOT / "artifacts/fixture_audit/premier-league")
    parser.add_argument("--lock", type=Path, default=ROOT / "config/pl-prospective-test-lock.json")
    commands = parser.add_subparsers(dest="action", required=True)
    schedule = commands.add_parser("register-schedule")
    schedule.add_argument("--input", type=Path, required=True)
    evidence = commands.add_parser("record")
    evidence.add_argument("--match-id", type=int, required=True)
    evidence.add_argument("--kind", required=True, choices=("team_news", "lineup", "price",
        "approval", "entry", "final", "correction", "closing", "notification", "job"))
    evidence.add_argument("--input", type=Path, required=True)
    evidence.add_argument("--gate", type=Path)
    for action in ("status", "dot"):
        sub = commands.add_parser(action)
        sub.add_argument("--output", type=Path)
        if action == "status":
            sub.add_argument("--production-dashboard", type=Path,
                             help="Independently retrieved production dashboard.json, not the local build")
    lock_cmd = commands.add_parser("lock-test")
    lock_cmd.add_argument("--reviewed-input", type=Path, required=True)
    lock_cmd.add_argument("--calibration", type=Path, required=True)
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    if args.action == "register-schedule":
        register_schedule(args.journal, read_json(args.input))
    elif args.action == "record":
        data = read_json(args.input)
        if args.kind == "entry":
            require(args.gate and args.gate.is_file(), "a verified final gate is required")
            gate = read_json(args.gate)
            require(gate["stage"] == "final", "gate did not run with final evidence")
            fixture = next(row for row in gate["fixtures"] if row["match_id"] == args.match_id)
            item = fixture["side" if data["market"] == "one_x_two" else "total"]
            require(item["market"] == data["market"] and item["football_call"] == data["outcome"]
                    and football_first_reason(gate, item) == "model_cleared_for_approval",
                    "the model call or executable quote did not clear pre-kickoff review")
            data = {**data, "gate_sha256": digest(gate), "final_gate_passed": True, "paper_only": True}
        print(json.dumps(append(args.journal, args.match_id, args.kind, data)))
    elif args.action == "lock-test":
        lock = read_json(args.reviewed_input)
        validate_lock(lock, now)
        actual = model_pin(ROOT, args.calibration, lock["settings"])
        require(all(actual[k] == lock[k] for k in ("commit", "code_sha256", "settings_sha256",
                                                  "calibration_sha256")), "reviewed lock differs from checkout")
        write_new(args.lock, lock)
    else:
        lock = read_json(args.lock) if args.lock.exists() else None
        rows = [summary(events, now, lock) for events in index_journals(args.journal).values()]
        value = {"batches": alert_batches(rows, now)} if args.action == "dot" else {
            "fixtures": rows, "metrics": metrics(rows),
            "public_posting": publication_metrics(rows, read_json(args.production_dashboard))
            if args.production_dashboard else None,
        }
        if args.output:
            write_new(args.output, value)
        print(json.dumps(value, indent=2))


if __name__ == "__main__":
    main()
