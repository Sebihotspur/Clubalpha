"""Public, redacted projection of verified PL evidence; no private Dot receipts."""

from datetime import datetime, timezone
from pathlib import Path

from clubalpha.audit_workflow import read_json, schedule_index, verify_path
from clubalpha.fixture_audit import index_journals, metrics, official_url, require, summary, unique, utc


def load_public_audit(root):
    root = Path(root)
    audit_paths = root / "artifacts/fixture_audit"
    lock_path = root / "config/pl-prospective-test-lock.json"
    lock = read_json(lock_path) if lock_path.is_file() else None
    journals = index_journals(audit_paths / "premier-league")
    now = datetime.now(timezone.utc)
    live = {key: summary(events, now, lock) for key, events in journals.items()}
    replay_rows = {}
    replay_weeks = []
    for path in sorted((root / "artifacts/fixture_audit_replays").glob("*/fixture-reconciliation.json")):
        packet = read_json(path)
        require(packet["kind"] == "retrospective_replay" and packet["schema"]
                == "clubalpha_pl_fixture_reconciliation_v1", "unknown PL reconciliation format")
        require(official_url(packet["source_url"]), "the official score source is not the Premier League")
        expected = schedule_index({**packet, "source_url": packet["schedule_source_url"]})
        decisions = read_json(verify_path(root, packet["decision_path"], packet["decision_sha256"]))
        archived = unique(decisions["fixtures"], lambda row: row["match_id"])
        require(set(archived) == set(expected) and decisions["round"] == packet["round"],
                "replay denominator does not match the saved decision packet")
        flagged = 0
        finals = 0
        for key, row in expected.items():
            saved = archived[key]
            require(key not in replay_rows and key not in live, "duplicate audit fixture ID")
            require(all(saved[k] == row[k] for k in ("kickoff_utc", "home_team", "away_team"))
                    and utc(decisions["generated_at_utc"]) < utc(row["kickoff_utc"]),
                    "replay identity or chronology mismatch")
            result = None
            if row["status"] == "final":
                require(len(row["score"]) == 2 and all(type(n) is int and n >= 0 for n in row["score"])
                        and utc(packet["observed_at_utc"]) > utc(row["kickoff_utc"]), "invalid official final")
                home, away = row["score"]
                result = {"final_home_goals": home, "final_away_goals": away,
                          "source_url": packet["source_url"]}
                finals += 1
            else:
                require(row["status"] == "scheduled" and row["score"] is None, "invalid scheduled row")
            calls = {}
            for market, field in (("one_x_two", "side_decision"), ("over_under_2_5", "total_decision")):
                if saved[field]["call"] != "pass":
                    flagged += 1
                    calls[market] = {"status": "unverified", "reason": "pre_kickoff_gate_report_not_found",
                                     "blockers": ["pre_kickoff_final_lineup_check_not_found"],
                                     "decision_at_utc": None, "paper_entry": False}
            replay_rows[key] = {**row, "calls": calls, "official_result": result,
                                "result_status": "official_final" if result else "awaiting_official_final",
                                "closing_status": "missing", "replay": True}
        replay_weeks.append({
            "round": packet["round"], "label": "Retrospective replay, not a pre-kickoff audit",
            "official_fixtures": len(expected), "pre_kickoff_forecasts": len(archived),
            "official_finals": finals, "missing_finals": len(expected) - finals,
            "missing_closing_quotes": len(expected), "flagged_calls": flagged,
            "timestamped_decisions": 0, "flags_with_named_blocker": flagged,
            "verified_dot_deliveries": None,
        })
    public = {
        key: {**{field: row[field] for field in ("match_id", "round", "kickoff_utc",
                "home_team", "away_team", "calls", "team_news", "lineup",
                "notification", "settlement_lag_seconds", "result_recording_lag_seconds",
                "job_statuses", "forecast_stage", "test_status")},
              "closing_status": "verified" if row["closing_over_probability"] is not None else "missing",
              "official_result": {field: row["official_result"][field] for field in (
                  "final_home_goals", "final_away_goals", "source_url")} if row["official_result"] else None,
              "result_status": "official_final" if row["official_result"] else "awaiting_official_final"}
        for key, row in live.items()
    }
    return {**replay_rows, **public}, {
        **metrics(list(live.values())), "replays": replay_weeks, "prospective_locked": lock is not None,
    }
