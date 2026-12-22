"""Offline provenance regression controls; synthetic approvals never go live."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from clubalpha.forecast_boundary import (
    DECISION_VERSION, DECISION_PROVENANCE_VERSION, FROZEN_LEGACY_DECISIONS,
    BASELINE_INPUTS, build_decision_provenance, require_operational_artifact,
)
from research import build_matchweek_decisions_v1
from research import run_contextual_next_round_v1
from web.scripts import dashboard_data, publish_if_changed


ROOT = Path(__file__).resolve().parents[1]


def write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc) + "\n")
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PacketFixture:
    def __init__(self, root):
        root = root.resolve()
        self.root = root
        self.path = root / "artifacts/matchweek_research/example/decisions.json"
        self.sources = {role: root / name for role, name in {
            "baseline": "artifacts/current_matchweek/example/predictions.jsonl",
            "contextual": "artifacts/contextual_interaction/example/predictions.jsonl",
            "prematch_load": "artifacts/prematch_load/example/prematch-load.json",
            "calibration": "artifacts/fixture_calibration/example/calibration.json",
            "calibration_config": "config/fixture-calibration-v1.json",
            "decision_config": "config/decision-policy-v1.json",
        }.items()}
        self.fixtures = [{"match_id": n, "home_team": "Home" + str(n), "away_team": "Away" + str(n),
                          "kickoff_utc": "2027-01-01T15:00:00Z"} for n in range(1, 11)]
        self.rows = [{"fixture": f, "status": "shadow_only"} for f in self.fixtures]
        for role, path in self.sources.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            if role in ("baseline", "contextual"):
                path.write_text("".join(json.dumps(row) + "\n" for row in self.rows))
            else:
                write(path, {})
        self.form = write(root / "data/processed/example/club_form.jsonl", {"synthetic": True})
        self.refresh = write(root / "data/processed/example/refresh-manifest.json", {
            "version": "synthetic_future_adapter_for_integrity_test_only", "research_only": False, "complete": True,
            "cutoff_utc": "2026-12-31T13:00:00+00:00", "form_sha256": digest(self.form),
            "counts": {"blocking_issues": 0, "missing_eligible_finals": 0},
        })
        self.baseline_inputs = {key: write(root / "data/processed/example" / (key + ".json"), {"synthetic": key})
                                for key in BASELINE_INPUTS - {"club_form"}}
        self.baseline_inputs["club_form"] = self.form
        self.style = write(root / "artifacts/style_matchup/example/style-matchups.json", {"synthetic": True})
        self.context_config = write(root / "config/contextual-interaction-v1.json", {"synthetic": True})
        self.rebuild_sidecars()

    def rel(self, path):
        return str(path.relative_to(self.root))

    def rebuild_sidecars(self):
        baseline, contextual = self.sources["baseline"], self.sources["contextual"]
        for role, pred in (("baseline", baseline), ("contextual", contextual)):
            report = write(pred.with_name("report.json"), {"source_provenance": {"baseline": {"sha256": digest(baseline)},
                "style_snapshot": {"sha256": digest(self.style)}, "config": {"sha256": digest(self.context_config)}}})
            version = "clubalpha_current_matchweek_manifest_v1" if role == "baseline" else "clubalpha_contextual_source_manifest_v2"
            manifest = {"version": version, "outputs": {"predictions": digest(pred), "report": digest(report)}, "inputs": {}}
            if role == "baseline":
                manifest["inputs"] = {key: {"path": self.rel(p), "sha256": digest(p)} for key, p in self.baseline_inputs.items()}
                manifest["form_refresh"] = {"path": self.rel(self.refresh), "sha256": digest(self.refresh),
                    "research_only": False, "cutoff_utc": "2026-12-31T13:00:00+00:00"}
            else:
                manifest["inputs"] = {key: {"path": self.rel(p), "sha256": digest(p)} for key, p in
                                      {"baseline_predictions": baseline, "style_matchup": self.style, "contextual_config": self.context_config}.items()}
            write(pred.with_name("manifest.json"), manifest)

    def save(self):
        # The production adapter is on hold; mock ONLY a future source
        # clearance to exercise the valid integrity path with synthetic data.
        with patch("clubalpha.club_form_refresh.verify_form_manifest"):
            provenance, _ = build_decision_provenance(self.root, self.sources)
        self.doc = {"version": DECISION_VERSION, "fixtures": self.fixtures, **provenance}
        write(self.path, self.doc)

    def check(self):
        return require_operational_artifact(self.path, self.doc, boundary="test decision")


class DecisionProvenanceTests(unittest.TestCase):
    def test_exact_missing_provenance_reproducer_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp).resolve() / "artifacts/matchweek_research/example/decisions.json"
            doc = {"provenance": {"artifacts/contextual_interaction/example/predictions.jsonl": "test"}}
            write(p, doc)
            with self.assertRaisesRegex(ValueError, "forecast_provenance_rejected"):
                require_operational_artifact(p, doc, boundary="dashboard source")

    def test_new_packet_requires_existing_matching_primary_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            sample = PacketFixture(Path(temp)); sample.save()
            with patch("clubalpha.club_form_refresh.verify_form_manifest"):
                self.assertEqual(sample.check(), sample.doc)
            ctx = sample.sources["contextual"]
            original = ctx.read_bytes()
            ctx.unlink()
            with self.assertRaisesRegex(ValueError, "source_missing.*contextual_interaction"):
                sample.check()
            ctx.write_bytes(original + b"\n")
            with self.assertRaisesRegex(ValueError, "source_sha256_mismatch.*contextual_interaction"):
                sample.check()
            ctx.write_bytes(original)
            sample.doc["provenance"][sample.rel(ctx)] = "test"
            write(sample.path, sample.doc)
            with self.assertRaisesRegex(ValueError, "malformed_sha256"):
                sample.check()

    def test_new_packet_requires_all_roles_and_manifest_report_and_form_receipts(self):
        with tempfile.TemporaryDirectory() as temp:
            s = PacketFixture(Path(temp)); s.save()
            original = dict(s.doc["provenance_roles"])
            s.doc["provenance_roles"].pop("prematch_load")
            write(s.path, s.doc)
            with self.assertRaisesRegex(ValueError, "required_primary_roles"):
                s.check()
            s.doc["provenance_roles"] = original
            write(s.path, s.doc)
            report = s.sources["baseline"].with_name("report.json")
            old = report.read_bytes()
            report.unlink()
            with self.assertRaisesRegex(ValueError, "source_missing.*report.json"):
                s.check()
            report.write_bytes(old)
            s.refresh.unlink()
            with self.assertRaisesRegex(ValueError, "source_missing.*refresh-manifest"):
                s.check()

    def test_changed_sidecar_or_missing_linked_receipt_not_accepted(self):
        with tempfile.TemporaryDirectory() as temp:
            s = PacketFixture(Path(temp)); s.save()
            manifest = s.sources["contextual"].with_name("manifest.json")
            old = json.loads(manifest.read_text())
            write(manifest, {**old, "extra": "unbound alteration"})
            with patch("clubalpha.club_form_refresh.verify_form_manifest"), self.assertRaisesRegex(ValueError, "mismatched_forecast_receipts"):
                s.check()
            old["inputs"]["baseline_predictions"]["sha256"] = "0" * 64
            write(manifest, old)
            with patch("clubalpha.club_form_refresh.verify_form_manifest"), self.assertRaisesRegex(ValueError, "forecast_input_source_missing_or_hash_mismatch|contextual_baseline_receipt_mismatch"):
                s.check()

    def test_new_format_rejects_missing_or_changed_nested_forecast_input(self):
        with tempfile.TemporaryDirectory() as temp:
            s = PacketFixture(Path(temp)); s.save()
            source = s.baseline_inputs["scored_history"]
            original = source.read_bytes()
            source.unlink()
            with self.assertRaisesRegex(ValueError, "forecast_input_source_missing_or_hash_mismatch:baseline/scored_history"):
                s.check()
            source.write_bytes(original)
            s.style.write_text('{"altered":true}')
            with self.assertRaisesRegex(ValueError, "forecast_input_source_missing_or_hash_mismatch:contextual/style_matchup"):
                s.check()

    def test_restricted_linked_rows_and_restricted_sidecar_rejected_even_with_matching_hash(self):
        for kind in ("rows", "sidecar"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                s = PacketFixture(Path(temp)); s.save()
                pred = s.sources["contextual"]
                if kind == "rows":
                    pred.write_text('{"research_only":true}\n')
                    s.doc["provenance"][s.rel(pred)] = digest(pred)
                    s.rebuild_sidecars()
                else:
                    m = pred.with_name("manifest.json")
                    write(m, {**json.loads(m.read_text()), "research_only": True})
                    s.doc["forecast_receipts"]["contextual_manifest"]["sha256"] = digest(m)
                write(s.path, s.doc)
                with self.assertRaisesRegex(ValueError, "research_only_forecast_rejected"):
                    s.check()

    def test_new_writer_does_not_clear_unknown_or_fpl_permission(self):
        with tempfile.TemporaryDirectory() as temp:
            s = PacketFixture(Path(temp)); s.save()
            with self.assertRaisesRegex(ValueError, "form_source_clearance_or_receipt_rejected"):
                s.check()
            refresh = json.loads(s.refresh.read_text()); refresh["version"] = "pl_club_form_refresh_v1"
            write(s.refresh, refresh); s.rebuild_sidecars()
            with self.assertRaisesRegex(ValueError, "fpl_core_source_permission_unverified"):
                build_decision_provenance(s.root, s.sources)
            manifest = s.sources["baseline"].with_name("manifest.json")
            doc = json.loads(manifest.read_text()); doc.pop("form_refresh"); write(manifest, doc)
            with self.assertRaisesRegex(ValueError, "missing_required_form_refresh_receipt"):
                build_decision_provenance(s.root, s.sources)

    def test_decision_writer_refuses_missing_receipt_before_decisions(self):
        with tempfile.TemporaryDirectory() as temp:
            s = PacketFixture(Path(temp))
            s.sources["contextual"].with_name("manifest.json").unlink()
            args = argparse.Namespace(output=s.path, **s.sources)
            with patch.object(build_matchweek_decisions_v1, "ROOT", s.root), \
                 patch.object(build_matchweek_decisions_v1, "parse_args", return_value=args), \
                 patch.object(build_matchweek_decisions_v1, "evaluate_side") as evaluate, \
                 patch("clubalpha.club_form_refresh.verify_form_manifest"):
                with self.assertRaisesRegex(ValueError, "source_missing.*contextual_interaction.*manifest"):
                    build_matchweek_decisions_v1.main()
                evaluate.assert_not_called()
            self.assertFalse(s.path.exists())

    def test_contextual_writer_emits_actual_hash_bound_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp).resolve() / "context"
            baseline = ROOT / "artifacts/current_matchweek/2026-12-16-mw16-provisional/predictions.jsonl"
            style = ROOT / "artifacts/style_matchup/2026-12-10/style-matchups.json"
            cfg = ROOT / "config/contextual-interaction-v1.json"
            args = argparse.Namespace(baseline=baseline, style_snapshot=style, config=cfg, output_dir=output, competition="Premier League")
            # Replay the actual frozen baseline only in temporary storage.
            with patch.object(run_contextual_next_round_v1, "parse_args", return_value=args):
                run_contextual_next_round_v1.main()
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(manifest["version"], "clubalpha_contextual_source_manifest_v2")
            self.assertEqual(manifest["inputs"]["baseline_predictions"]["sha256"], digest(baseline))
            self.assertEqual(manifest["outputs"]["predictions"], digest(output / "predictions.jsonl"))
            self.assertEqual(manifest["outputs"]["report"], digest(output / "report.json"))

    def test_publisher_source_failure_prevents_network_or_deploy(self):
        with tempfile.TemporaryDirectory() as temp:
            s = PacketFixture(Path(temp)); s.save()
            s.sources["contextual"].unlink()
            (s.root / "web/public/data").mkdir(parents=True)
            write(s.root / ".vercel/project.json", {"projectName": publish_if_changed.PROJECT})
            exe = s.root / "test-exe"; exe.touch()

            def local_build(*args, **kwargs):
                # This is the actual dashboard source loader called by the
                # local site build. The external publisher itself is mocked.
                dashboard_data.fixture_slates(s.root / "artifacts")

            with patch.object(publish_if_changed, "ROOT", s.root), \
                 patch.object(publish_if_changed.subprocess, "check_output", return_value=b""), \
                 patch.object(publish_if_changed, "run", side_effect=local_build) as command, \
                 patch.object(publish_if_changed, "live_data") as live, \
                 patch("sys.argv", ["publisher", "--vercel-cli", str(exe), "--node", str(exe)]):
                with self.assertRaisesRegex(ValueError, "source_missing.*contextual_interaction"):
                    publish_if_changed.main()
                command.assert_called_once()
                live.assert_not_called()

    def test_original_eight_frozen_controls_and_tampered_legacy_bytes(self):
        for slug, expected in FROZEN_LEGACY_DECISIONS.items():
            with self.subTest(slug=slug):
                path = ROOT / "artifacts/matchweek_research" / slug / "decisions.json"
                self.assertEqual(digest(path), expected)
                doc = json.loads(path.read_text())
                self.assertEqual(require_operational_artifact(path, doc, boundary="legacy control"), doc)
        slug = "2026-12-16-mw16-provisional"
        source = ROOT / "artifacts/matchweek_research" / slug / "decisions.json"
        doc = json.loads(source.read_text())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            dest = root / source.relative_to(ROOT)
            dest.parent.mkdir(parents=True)
            shutil.copy2(source, dest)
            # Exact control identity is not a blanket bypass for absent links.
            with self.assertRaisesRegex(ValueError, "source_missing"):
                require_operational_artifact(dest, doc, boundary="legacy control")
            doc["status"] = "edited"
            write(dest, doc)
            with self.assertRaisesRegex(ValueError, "unapproved_legacy"):
                require_operational_artifact(dest, doc, boundary="legacy control")


if __name__ == "__main__":
    unittest.main()
