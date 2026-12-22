import csv
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from clubalpha.club_form_refresh import (
    TEAM_IDS, VERSION, check_capture, reconcile, sha256, utc,
    verify_form_manifest, verify_forecast_fixtures,
)
from scripts.refresh_club_form import run


CUTOFF = utc("2026-12-21T20:08:27Z")
TEAMS = [{"id": i, "code": 100 + i} for i in TEAM_IDS]


def fixture(mid, home, away, kickoff, gw=15):
    return {"match_id": mid, "home_team_id": TEAM_IDS[home], "away_team_id": TEAM_IDS[away],
            "home_team": f"Club {home}", "away_team": f"Club {away}", "kickoff_utc": kickoff,
            "round": gw, "source_scope": "premier_league_current", "competition_id": 47,
            "season": "2026/2027"}


def official(row, league_id=1, **kwargs):
    ids = {v: k for k, v in TEAM_IDS.items()}
    return {"id": league_id, "team_h": ids[row["home_team_id"]], "team_a": ids[row["away_team_id"]],
            "event": row["round"], "kickoff_time": row["kickoff_utc"], "finished": True,
            "finished_provisional": True, "team_h_score": 2, "team_a_score": 1, **kwargs}


def source(row, **kwargs):
    ref = official(row)
    return {"tournament": "prem", "fotmob_id": str(row["match_id"]) + ".0", "match_id": "fixture-" + str(row["match_id"]),
            "match_url": "/matches/a#" + str(row["match_id"]), "gameweek": str(row["round"]),
            "kickoff_time": row["kickoff_utc"].replace("Z", ""), "finished": "True", "stats_processed": "True",
            "home_team": str(ref["team_h"] + 100), "away_team": str(ref["team_a"] + 100),
            "home_score": "2", "away_score": "1", "home_expected_goals_xg": "1.75", "away_expected_goals_xg": "0.9",
            "home_shots_on_target": "5", "away_shots_on_target": "2", "home_big_chances": "3", "away_big_chances": "0", **kwargs}


def evidence(time="2026-12-21T19:00:00Z", **kwargs):
    return {"observed_at_utc": time, "source": "pinned test", "source_commit": "test", **kwargs}


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.old = fixture(1, 1, 3, "2026-12-13T14:00:00Z")
        self.new = fixture(2, 3, 19, "2026-12-19T15:00:00Z", 16)
        self.future = fixture(3, 19, 3, "2026-12-26T15:00:00Z", 17)
        self.registry = [self.old, self.new, self.future]
        self.league = [official(self.old), official(self.new, league_id=2),
                       official(self.future, league_id=3, finished=False, finished_provisional=False,
                                team_h_score=None, team_a_score=None)]
        self.old_rows, first = reconcile([], [self.old], [self.league[0]], TEAMS,
                                         [(source(self.old), evidence())], {}, CUTOFF)
        self.assertEqual(first["counts"]["appended_finals"], 1)

    def run_refresh(self, *candidate, baseline=None, league=None, corroborated=None):
        return reconcile(self.old_rows if baseline is None else baseline, self.registry,
                         self.league if league is None else league, TEAMS, list(candidate),
                         corroborated or {}, CUTOFF)

    def test_matchweek_rollover_once_preserves_other_inputs(self):
        old = deepcopy(self.old_rows)
        rows, audit = self.run_refresh((source(self.old), evidence()), (source(self.new), evidence()),
                                       (source(self.new, tournament="efl-cup"), evidence()))
        self.assertEqual(rows[:2], old)
        self.assertEqual(self.old_rows, old)
        self.assertEqual(len(rows), 4)
        self.assertEqual(audit["counts"]["appended_finals"], 1)
        self.assertEqual(audit["counts"]["non_pl_excluded"], 1)
        self.assertEqual(audit["counts"]["missing_eligible_finals"], 0)
        self.assertEqual(rows[-1]["big_chances_for"], 0.0)  # real zero, not missing
        self.assertEqual(rows[-1]["big_chances_against"], 3.0)
        self.assertEqual(rows[-1]["source_evidence"]["league_fixture_id"], 2)
        rerun, check = self.run_refresh((source(self.new), evidence()), baseline=rows)
        self.assertEqual(rerun, rows)
        self.assertEqual(check["counts"]["missing_eligible_finals"], 0)

    def test_late_observation_or_publication_cannot_fill_gap(self):
        for stamp in (evidence("2026-12-22T00:00:00Z"),
                      evidence(published_at_utc="2026-12-22T00:00:00Z"), evidence("2026-12-18T00:00:00Z")):
            with self.subTest(stamp=stamp):
                rows, audit = self.run_refresh((source(self.new), stamp))
                self.assertEqual(rows, self.old_rows)
                self.assertEqual(audit["counts"]["missing_eligible_finals"], 1)

    def test_future_fixture_never_added_even_with_candidate_final(self):
        rows, audit = self.run_refresh((source(self.new), evidence()), (source(self.future), evidence()))
        self.assertEqual(len(rows), 4)
        self.assertIn("future_fixture_with_final_evidence", [r["reason"] for r in audit["issues"]])

    def test_duplicate_candidate_rejected(self):
        rows, audit = self.run_refresh((source(self.new), evidence()), (source(self.new), evidence()))
        self.assertEqual(rows, self.old_rows)
        self.assertIn("duplicate_candidate_fixture", [r["reason"] for r in audit["issues"]])

    def test_duplicate_official_and_retained_ids_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate_official_fixture"):
            self.run_refresh(league=[*self.league, self.league[0]])
        with self.assertRaisesRegex(ValueError, "duplicate_retained_observation"):
            self.run_refresh(baseline=[*self.old_rows, self.old_rows[0]])

    def test_postponed_excluded_and_rescheduled_time_must_match(self):
        league = deepcopy(self.league)
        league[1].update(kickoff_time=None, finished=False, finished_provisional=False)
        rows, audit = self.run_refresh(league=league)
        self.assertEqual(rows, self.old_rows)
        self.assertEqual(audit["fixtures"][1]["status"], "postponed_or_unscheduled")
        league[1].update(kickoff_time="2026-12-20T15:00:00Z", finished=True)
        rows, audit = self.run_refresh((source(self.new), evidence()), league=league)
        self.assertEqual(rows, self.old_rows)
        self.assertEqual(audit["issues"][-1]["detail"], "kickoff_mismatch")
        rows, audit = self.run_refresh((source(self.new, kickoff_time="2026-12-20T15:00:00"), evidence()), league=league)
        self.assertEqual(len(rows), 4)
        self.assertTrue(audit["fixtures"][1]["canonical_kickoff_revised"])

    def test_missing_invalid_and_wrong_team_not_silently_reused(self):
        for fields in ({"home_big_chances": ""}, {"away_expected_goals_xg": "nan"},
                       {"home_shots_on_target": "-1"}, {"away_team": "103"},
                       {"home_score": "3"}):
            with self.subTest(fields=fields):
                rows, audit = self.run_refresh((source(self.new, **fields), evidence()))
                self.assertEqual(rows, self.old_rows)
                self.assertEqual(audit["counts"]["missing_eligible_finals"], 1)
        _, audit = self.run_refresh()
        self.assertIn("missing_candidate_for_final", [r["reason"] for r in audit["issues"]])

    def test_revised_overlap_is_explicit_and_original_not_replaced(self):
        rows, audit = self.run_refresh((source(self.old, home_expected_goals_xg="4"), evidence()),
                                       (source(self.new), evidence()))
        self.assertEqual(rows[:2], self.old_rows)
        self.assertEqual(audit["counts"]["overlap_conflicts"], 1)
        self.assertEqual(audit["counts"]["blocking_issues"], 0)

    def test_provisional_final_requires_contemporaneous_corroboration(self):
        league = deepcopy(self.league)
        league[1]["finished"] = False
        rows, audit = self.run_refresh((source(self.new), evidence()), league=league)
        self.assertEqual(rows, self.old_rows)
        self.assertIn("provisional_final_not_corroborated", [r["reason"] for r in audit["issues"]])
        confirmation = {**self.new, "score": [2, 1], "observed_at_utc": "2026-12-20T18:00:00Z"}
        rows, audit = self.run_refresh((source(self.new), evidence()), league=league, corroborated={2: confirmation})
        self.assertEqual(len(rows), 4)
        self.assertEqual(audit["fixtures"][1]["status"], "appended")

    def test_capture_hash_stale_schedule_and_missing_timezone(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schedule"
            path.write_text("snapshot")
            record = {"path": str(path), "sha256": sha256(path), **evidence()}
            self.assertEqual(check_capture(record, CUTOFF, fresh=True), path)
            with self.assertRaisesRegex(ValueError, "stale_league_schedule"):
                check_capture({**record, **evidence("2026-12-19T19:00:00Z")}, CUTOFF, fresh=True)
            with self.assertRaisesRegex(ValueError, "input_observed_after_cutoff"):
                check_capture({**record, **evidence("2026-12-22T19:00:00Z")}, CUTOFF)
            with self.assertRaisesRegex(ValueError, "timezone"):
                check_capture({**record, **evidence("2026-12-21T19:00:00")}, CUTOFF)
            path.write_text("changed")
            with self.assertRaisesRegex(ValueError, "input_hash_mismatch"):
                check_capture(record, CUTOFF)

    def test_forecast_reader_requires_fresh_complete_matching_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "form.jsonl"
            path.write_text("research form")
            manifest = {"version": VERSION, "cutoff_utc": CUTOFF.isoformat(), "complete": True,
                        "research_only": True, "form_sha256": sha256(path),
                        "counts": {"blocking_issues": 0, "missing_eligible_finals": 0}}
            verify_form_manifest(path, manifest, CUTOFF, research_only=True)
            for changes, reason in (({"complete": False}, "incomplete"),
                                    ({"cutoff_utc": "2026-12-10T00:00:00Z"}, "stale"),
                                    ({"form_sha256": "different"}, "hash_mismatch")):
                with self.assertRaisesRegex(ValueError, reason):
                    verify_form_manifest(path, {**manifest, **changes}, CUTOFF, research_only=True)
            with self.assertRaisesRegex(ValueError, "research_source_not_cleared"):
                verify_form_manifest(path, manifest, CUTOFF, research_only=False)
        _, audit = self.run_refresh((source(self.new), evidence()))
        verify_forecast_fixtures([self.future], audit, CUTOFF)
        with self.assertRaisesRegex(ValueError, "fixture_not_verified"):
            verify_forecast_fixtures([{**self.future, "kickoff_utc": "2026-12-27T15:00:00Z"}], audit, CUTOFF)

    def test_refresh_job_blocks_output_on_missing_new_match_and_produces_fresh_scores_on_rollover(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def capture(name, data, *, lines=False):
                path = folder / name
                path.write_text("".join(json.dumps(row) + "\n" for row in data) if lines else json.dumps(data))
                return {"path": str(path), "sha256": sha256(path), **evidence()}

            team_rows = [{"team_id": TEAM_IDS[i], "name": f"Club {i}", "premier_league_2026_27": True}
                         for i in (1, 3, 19)]
            # A real refresh must account for all 380 ordered league fixtures.
            registry, league = list(self.registry), list(self.league)
            existing_pairs = {(r["team_h"], r["team_a"]) for r in league}
            for h in TEAM_IDS:
                for a in TEAM_IDS:
                    if h == a or (h, a) in existing_pairs:
                        continue
                    mid = len(registry) + 1
                    row = fixture(mid, h, a, "2027-01-01T15:00:00Z", 18)
                    registry.append(row)
                    league.append(official(row, league_id=mid, finished=False, finished_provisional=False,
                                           team_h_score=None, team_a_score=None))
            inputs = {"base_as_of": "2026-12-15",
                      "base_observations": capture("old", self.old_rows, lines=True),
                      "base_forms": capture("form", [{"as_of": "2026-12-15"}], lines=True),
                      "canonical_fixtures": capture("registry", registry, lines=True),
                      "league_fixtures": capture("league", league),
                      "league_teams": capture("teams", {"teams": TEAMS}),
                      "base_teams": capture("base-teams", team_rows),
                      "base_squads": capture("squads", [], lines=True),
                      "base_grades": capture("grades", [], lines=True), "candidate_matches": []}
            blocked = run(inputs, CUTOFF.isoformat(), folder / "blocked", research_only=True)
            self.assertFalse(blocked["complete"])
            self.assertTrue((folder / "blocked/refresh-manifest.json").exists())
            self.assertFalse((folder / "blocked/club_form.jsonl").exists())
            candidate = folder / "matches.csv"
            row = source(self.new)
            with candidate.open("w", newline="") as fp:
                writer = csv.DictWriter(fp, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            inputs["candidate_matches"] = [{"path": str(candidate), "sha256": sha256(candidate), **evidence()}]
            completed = run(inputs, CUTOFF.isoformat(), folder / "complete", research_only=True)
            self.assertTrue(completed["complete"], completed)
            self.assertEqual(completed["counts"]["appended_finals"], 1)
            verify_form_manifest(folder / "complete/club_form.jsonl", completed, CUTOFF, research_only=True)
            observations = [json.loads(line) for line in (folder / "complete/team_match_observations.jsonl").read_text().splitlines()]
            added = [r for r in observations if r["match_id"] == self.new["match_id"]]
            self.assertEqual(len(added), 2)
            self.assertTrue(all(r["attack_metric_coverage"] == 1 for r in added))


if __name__ == "__main__":
    unittest.main()
