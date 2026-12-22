import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from clubalpha.contextual_interaction import contextualize_prediction
from clubalpha.decision_policy import evaluate_side, evaluate_total
from clubalpha.fixture_calibration import calibrate_fixture_forecast
from clubalpha.forecast_boundary import is_research_only
from clubalpha.market_gate import build_market_gate
from research import build_matchweek_decisions_v1
from web.scripts import build_site_data, dashboard_data, publish_if_changed
from scripts.refresh_club_form import run
from clubalpha.club_form_refresh import verify_form_manifest, VERSION, sha256, utc


ROOT = Path(__file__).resolve().parents[1]


class ResearchOnlyBoundaryTests(unittest.TestCase):
    def test_research_restriction_survives_context_and_calibration(self):
        def load(path):
            return json.loads((ROOT / path).read_text())

        baseline = json.loads((ROOT / "artifacts/current_matchweek/2026-12-16-mw16-provisional/predictions.jsonl").read_text().splitlines()[0])
        styles = {r["team"]: r for r in load("artifacts/style_matchup/2026-12-10/style-matchups.json")["teams"]}
        context_config = load("config/contextual-interaction-v1.json")
        fixture = baseline["fixture"]
        home, away = styles[fixture["home_team"]], styles[fixture["away_team"]]
        original = contextualize_prediction(baseline, home, away, context_config)
        restricted = contextualize_prediction({**baseline, "quality_flags": ["research_only_form_refresh"]}, home, away, context_config)
        self.assertFalse(is_research_only(original))
        self.assertTrue(is_research_only(restricted))
        self.assertTrue(is_research_only(restricted["contextual"]))
        self.assertEqual(restricted["contextual"]["probabilities"], original["contextual"]["probabilities"])
        calibrated = calibrate_fixture_forecast({**restricted["contextual"], "fixture": fixture},
            load("artifacts/fixture_calibration/2026-12-07-mw14-settled/calibration.json"),
            load("config/fixture-calibration-v1.json"))
        self.assertTrue(is_research_only(calibrated))
        with self.assertRaisesRegex(ValueError, "research_only_forecast_rejected"):
            evaluate_total(calibrated, {})
        with self.assertRaisesRegex(ValueError, "research_only_forecast_rejected"):
            evaluate_side(baseline, restricted, {}, {})
        with self.assertRaisesRegex(ValueError, "research_only_forecast_rejected"):
            build_market_gate({"fixtures": [{"research_only": True}]}, [], {})

    def test_decision_cli_rejects_row_and_adjacent_manifest_before_any_output(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            base = directory / "base" / "predictions.jsonl"
            ctx = directory / "context" / "predictions.jsonl"
            for p in (base, ctx):
                p.parent.mkdir()
                p.write_text("{}\n")
            output = directory / "decisions.json"
            args = argparse.Namespace(baseline=base, contextual=ctx, output=output)
            with patch.object(build_matchweek_decisions_v1, "parse_args", return_value=args):
                base.write_text('{"research_only": true}\n')
                with self.assertRaisesRegex(ValueError, "decision baseline"):
                    build_matchweek_decisions_v1.main()
                base.write_text("{}\n")
                ctx.with_name("manifest.json").write_text('{"form_refresh":{"research_only":true}}')
                with self.assertRaisesRegex(ValueError, "decision contextual"):
                    build_matchweek_decisions_v1.main()
            self.assertFalse(output.exists())

    def test_publisher_rejects_before_build_or_network_and_site_loader_rejects_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            directory = root / "web/public/data"
            directory.mkdir(parents=True)
            (directory / "site.json").write_text('{"nested":[{"status":"research_only_tactical_alpha"}]}')
            (root / ".vercel").mkdir()
            (root / ".vercel/project.json").write_text(json.dumps({"projectName": publish_if_changed.PROJECT}))
            exe = root / "test-exe"
            exe.touch()
            with patch.object(publish_if_changed, "ROOT", root), \
                 patch.object(publish_if_changed.subprocess, "check_output", return_value=b""), \
                 patch.object(publish_if_changed, "run") as command, \
                 patch.object(publish_if_changed, "live_data") as live, \
                 patch("sys.argv", ["publisher", "--vercel-cli", str(exe), "--node", str(exe)]):
                with self.assertRaisesRegex(ValueError, "publisher"):
                    publish_if_changed.main()
                command.assert_not_called()
                live.assert_not_called()
            (directory / "predictions.jsonl").write_text("{}\n")
            (directory / "manifest.json").write_text('{"research_only":true}')
            with self.assertRaisesRegex(ValueError, "site source"):
                build_site_data.load_jsonl(directory / "predictions.jsonl")
            decisions = root / "matchweek_research/test/decisions.json"
            decisions.parent.mkdir(parents=True)
            decisions.write_text('{"research_only":true}')
            with self.assertRaisesRegex(ValueError, "dashboard source"):
                dashboard_data.fixture_slates(root)
            # A compacted decision packet cannot erase its archived source's
            # restriction when the provenance pointer is still available.
            artifacts = root / "artifacts"
            relative = Path("artifacts/contextual_interaction/test/predictions.jsonl")
            forecast = root / relative
            forecast.parent.mkdir(parents=True)
            forecast.write_text('{"research_only":true}\n')
            decision = artifacts / "matchweek_research/test/decisions.json"
            decision.parent.mkdir(parents=True)
            decision.write_text(json.dumps({"provenance": {str(relative): "test"}}))
            with self.assertRaisesRegex(ValueError, "dashboard source"):
                dashboard_data.fixture_slates(artifacts)

    def test_free_text_permission_does_not_clear_fpl_core_hold(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "form.jsonl"
            path.write_text("{}\n")
            with self.assertRaisesRegex(ValueError, "fpl_core_source_permission_unverified"):
                run({}, "2026-12-21T20:08:27Z", Path(temp) / "out", research_only=False,
                    permission_reference="public github repository")
            manifest = {"version": VERSION, "cutoff_utc": "2026-12-21T20:08:27Z", "complete": True,
                        "research_only": False, "permission_reference": "public", "form_sha256": sha256(path),
                        "counts": {"blocking_issues": 0, "missing_eligible_finals": 0}}
            with self.assertRaisesRegex(ValueError, "fpl_core_source_permission_unverified"):
                verify_form_manifest(path, manifest, utc(manifest["cutoff_utc"]), research_only=False)


if __name__ == "__main__":
    unittest.main()
