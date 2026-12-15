#!/usr/bin/env python3
"""Build the execution-aware paper gate from frozen calls and market books."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.market_gate import build_market_gate  # noqa: E402
from clubalpha.audit_workflow import record_gate, write_new  # noqa: E402
from clubalpha.fixture_audit import digest, file_hash  # noqa: E402


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--polymarket", type=Path)
    parser.add_argument("--kalshi", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--discretionary", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fixture-audit", type=Path)
    parser.add_argument("--audit-report", type=Path)
    args = parser.parse_args()
    snapshots = [path for path in (args.polymarket, args.kalshi) if path is not None]
    if not snapshots and not args.fixture_audit:
        parser.error("supply at least one market snapshot")
    if bool(args.fixture_audit) != bool(args.audit_report):
        parser.error("--fixture-audit and --audit-report must be used together")
    if args.audit_report and (args.audit_report.exists() or args.output.exists()):
        parser.error("refusing to overwrite an existing gate or audit report")

    decisions = load_json(args.decisions)
    artifact = build_market_gate(
        decisions,
        [load_json(path) for path in snapshots],
        load_json(args.config),
        load_json(args.discretionary) if args.discretionary else None,
    )
    if args.fixture_audit:
        artifact["audit_capture"] = {
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "decision_sha256": digest(decisions),
            "config_sha256": file_hash(args.config),
            "price_snapshots_sha256": [file_hash(path) for path in snapshots],
        }
        write_new(args.output, artifact)
        report = record_gate(args.fixture_audit, decisions, artifact)
        write_new(args.audit_report, report)
        print(json.dumps(report["summary"], indent=2))
        raise SystemExit(2 if report["summary"].get("unverified") else 0)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"output": str(args.output), **artifact["summary"]}, indent=2))


if __name__ == "__main__":
    main()

