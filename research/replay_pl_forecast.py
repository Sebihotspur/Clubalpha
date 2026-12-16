#!/usr/bin/env python3
"""Reproduce the archived MW15 inference layers without data collection or writes to archives."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clubalpha.audit_workflow import read_json, verify_path
from clubalpha.fixture_audit import file_hash, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT,
                        help="Checkout retaining the original verified local data")
    args = parser.parse_args()
    root = args.source_root.resolve()
    stem = "2026-12-10-mw15-prekickoff"
    base = read_json(root / "artifacts/current_matchweek" / stem / "manifest.json")
    context = read_json(root / "artifacts/contextual_interaction" / stem / "manifest.json")
    archived = root / context["outputs"]["decision_packet"]["path"]
    require(file_hash(archived) == context["outputs"]["decision_packet"]["sha256"], "decision hash mismatch")
    expected = read_json(archived)
    paths = {key: verify_path(root, val["path"], val["sha256"]) for key, val in base["inputs"].items()}
    sources = {key: verify_path(root, val["path"], val["sha256"]) for key, val in context["inputs"].items()}
    for path, checksum in expected["provenance"].items():
        verify_path(root, path, checksum)

    def run(script, **kwargs):
        argv = [sys.executable, str(root / "research" / script)]
        for key, value in kwargs.items():
            argv += ["--" + key.replace("_", "-"), str(value)]
        subprocess.run(argv, cwd=root, check=True)

    with TemporaryDirectory(prefix="clubalpha-mw15-replay-") as temp:
        work = Path(temp)
        run("build_current_matchweek_v1.py", as_of=base["as_of"], round=15,
            **paths, output_dir=work / "base")
        base_file = work / "base/predictions.jsonl"
        require(file_hash(base_file) == base["outputs"]["predictions"], "baseline replay differs")
        run("run_contextual_next_round_v1.py", baseline=base_file, style_snapshot=sources["style_matchup"],
            config=root / "config/contextual-interaction-v1.json", output_dir=work / "context")
        context_file = work / "context/predictions.jsonl"
        require(file_hash(context_file) == context["outputs"]["predictions"], "context replay differs")
        # Use the original relative paths when replaying the published decision packet;
        # paths are provenance fields and should not vary with the temporary directory.
        run("build_matchweek_decisions_v1.py", as_of=base["as_of"], round=15, stage="provisional",
            baseline=sources["baseline_predictions"],
            contextual=root / "artifacts/contextual_interaction" / stem / "predictions.jsonl",
            prematch_load=sources["prematch_load"], calibration=sources["fixture_calibration"],
            calibration_config=root / "config/fixture-calibration-v1.json",
            decision_config=root / "config/decision-policy-v1.json", output=work / "decisions.json")
        actual = read_json(work / "decisions.json")
        actual.pop("generated_at_utc")
        expected.pop("generated_at_utc")
        require(actual == expected, "decision replay differs")
    print(json.dumps({"mode": "retrospective_replay", "matches": 10,
                      "baseline_bytes_match": True, "contextual_bytes_match": True,
                      "decision_content_matches": True, "new_forecasts_saved": 0}))


if __name__ == "__main__":
    main()
