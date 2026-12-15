"""Bridge the actual PL decision builder and execution gate to the audit journal."""

from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess

from clubalpha.fixture_audit import (
    MARKETS, append, digest, file_hash, index_journals, iso, official_url, read_events,
    require, review_binding, unique, utc, validate_forecast,
)
from clubalpha.paper_entry_audit import audit_flags


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        out.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def verify_path(root, reference, expected):
    path = (root / reference).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file(), f"missing artifact: {reference}")
    require(file_hash(path) == expected, f"checksum mismatch: {reference}")
    return path


def git(root, *arguments):
    return subprocess.check_output(["git", *arguments], cwd=root, text=True).strip()


def model_pin(root, calibration, settings):
    # Code commit can stay pinned across later data-only commits.
    tracked = git(root, "ls-files", "clubalpha", "research", "scripts").splitlines()
    paths = [p for p in tracked if p.endswith(".py") and
             not any(token in p for token in ("audit", "paper_performance", "bankroll"))]
    require(paths and not git(root, "status", "--porcelain", "--", *paths),
            "inference code has uncommitted changes")
    settings = sorted(set(settings))
    require(settings and all((root / path).resolve().is_relative_to(root.resolve()) and
                             (root / path).is_file() for path in settings), "missing model settings")
    return {
        "commit": git(root, "log", "-1", "--format=%H", "--", *paths),
        "code_sha256": digest({path: file_hash(root / path) for path in paths}),
        "settings_sha256": digest({path: file_hash(root / path) for path in settings}),
        "calibration_sha256": file_hash(calibration),
        "settings": settings,
        "runtime": {"python": platform.python_version()},
    }


def schedule_index(schedule):
    require(official_url(schedule["source_url"]), "schedule is not from the Premier League")
    fixtures = unique(schedule["fixtures"], lambda row: row["match_id"])
    require(len(fixtures) == 10 and len({row[side] for row in fixtures.values()
                                       for side in ("home_team", "away_team")}) == 20,
            "official fixture denominator must contain ten distinct matches")
    return fixtures


def register_schedule(journal, schedule):
    fixtures = schedule_index(schedule)
    existing = index_journals(journal)
    registration = {
        match_id: {**fixture, "round": schedule["round"], "season": schedule["season"],
                   "source_url": schedule["source_url"], "competition": "Premier League"}
        for match_id, fixture in fixtures.items()
    }
    for match_id, fixture in registration.items():
        if match_id in existing:
            require(existing[match_id][0]["data"] == fixture, "fixture identity changed")
        else:
            append(journal, match_id, "fixture", fixture)
    return registration


def freeze_from_builder(root, journal, schedule, evidence, packet, calibration, argv=None):
    scheduled = schedule_index(schedule)
    fixture_rows = unique(packet["fixtures"], lambda row: row["match_id"])
    require(set(scheduled) == set(fixture_rows) and schedule["round"] == packet["round"],
            "frozen forecast differs from official slate")
    as_of = utc(packet["generated_at_utc"])
    require(utc(schedule["observed_at_utc"]) <= as_of, "schedule was observed after the forecast")
    sources = unique(evidence["sources"], lambda row: row["path"])
    refs = dict(packet["provenance"])
    forecast_hashes = {checksum for path, checksum in refs.items() if path.endswith("/predictions.jsonl")}
    verified_outputs = set()
    # Expand source closure to the exact baseline state files, not just its derived forecast.
    for entry in evidence["manifests"]:
        manifest = read_json(verify_path(root, entry["path"], entry["sha256"]))
        prediction_hash = manifest["outputs"]["predictions"]
        require(prediction_hash in forecast_hashes and prediction_hash not in verified_outputs,
                "manifest does not uniquely bind to a decision input")
        verified_outputs.add(prediction_hash)
        refs[entry["path"]] = entry["sha256"]
        for item in manifest["inputs"].values():
            refs[item["path"]] = item["sha256"]
    require(len(forecast_hashes) == 2 and verified_outputs == forecast_hashes,
            "both baseline and contextual manifests must be verified")
    require(set(refs) <= set(sources), "unrecorded source or pull time in inference closure")
    for path, source in sources.items():
        verify_path(root, path, refs.get(path, source["sha256"]))
        require(source["sha256"] == refs.get(path, source["sha256"]), "source pin disagrees with inference")
        require(utc(source["source_at_utc"]) <= as_of, "input arrived after the forecast")
    settings = [path for path in sources if path.startswith("config/")]
    settings.extend(evidence.get("additional_settings", []))
    require({"config/contextual-interaction-v1.json", "config/squad-selection-v2.json",
             "config/player-quality-clubalpha-v2.json"} <= set(settings) <= set(sources),
            "inference settings closure is incomplete or isn't verified")
    model = model_pin(root, calibration, settings)
    model["argv"] = list(argv or [])
    projection_ref = evidence["projection_audit"]
    require(projection_ref in sources, "missing projection audit as a timestamped source")
    projection = read_json(verify_path(root, projection_ref, sources[projection_ref]["sha256"]))
    require(projection["projection_sha256"] in refs.values()
            and projection["grading_input_sha256"] in {s["sha256"] for s in sources.values()}
            and utc(projection["generated_at_utc"]) <= as_of, "projection or grades do not match inference")
    teams_by_fixture = unique(projection["lineups"], lambda row: row["match_id"])
    require(set(teams_by_fixture) == set(scheduled), "missing projected team evidence")
    existing = index_journals(journal)
    registered = register_schedule(journal, schedule)
    records = []
    for match_id, row in fixture_rows.items():
        fixture = registered[match_id]
        require(all(row[k] == fixture[k] for k in ("home_team", "away_team", "kickoff_utc")),
                "forecast fixture identity mismatch")
        teams = teams_by_fixture[match_id]["teams"]
        probabilities = row["calibrated_probabilities"]
        record = {
            "stage": packet["refresh_gate"]["stage"], "packet_sha256": digest(packet),
            "decision_generated_at_utc": packet["generated_at_utc"],
            "model": model, "sources": list(sources.values()), "teams": teams,
            "grade_version": projection["grade_version"],
            "probabilities": {**{k: probabilities[k] for k in ("home_win", "draw", "away_win")},
                              "over_2_5": probabilities["over"]["2.5"]},
            "calls": dict(zip(MARKETS, (row["side_decision"]["call"], row["total_decision"]["call"]))),
        }
        require(not any(event["kind"] == "forecast" for event in existing.get(match_id, [])),
                "original forecast already exists; final checks are appended separately")
        validate_forecast(record, datetime.now(timezone.utc), utc(row["kickoff_utc"]))
        records.append((match_id, record))
    for match_id, record in records:
        append(journal, match_id, "forecast", record)


def gate_report(packet, gate, observed):
    snapshot = {
        "round": packet["round"], "captured_at_utc": packet["generated_at_utc"],
        "fixtures": [
            {**row, "frozen_at": packet["generated_at_utc"],
             "probabilities": row["calibrated_probabilities"],
             "side_call": row["side_decision"]["call"], "total_call": row["total_decision"]["call"],
             "over_probability": row["total_decision"]["over_probability"]}
            for row in packet["fixtures"]
        ],
    }
    return audit_flags(snapshot, gate, observed_at=iso(observed), football_first=True)


def record_gate(journal, packet, gate, now=None):
    """Record a football-led approval request without changing price diagnostics."""
    now = now or datetime.now(timezone.utc)
    report = gate_report(packet, gate, now)
    capture = (gate or {}).get("audit_capture")
    streams = index_journals(journal)
    for row in report["rows"]:
        events = streams.get(row["match_id"], [])
        original = next((event for event in events if event["kind"] == "forecast"), None)
        if not original or now >= utc(row["kickoff_utc"]):
            row.update(status="unverified", reason="original_forecast_journal_missing" if not original
                       else "gate_not_observed_before_kickoff")
            continue  # Report the blocker without manufacturing a late decision.
        lineup = next((event for event in reversed(events) if event["kind"] == "lineup"), None)
        price = next((event for event in reversed(events) if event["kind"] == "price"
                      and event["data"]["market"] == row["market"]), None)
        market, flag = row["market"], row["flag"]
        saved = original["data"]
        if saved["calls"][market] != flag:
            row.update(status="unverified", reason="gate_forecast_mismatch")
            continue  # A changed call cannot overwrite the original flag.
        p = saved["probabilities"].get(flag, 1 - saved["probabilities"]["over_2_5"])
        status, reason = row["status"], row["reason"]
        binding = None
        if gate is None:
            status, reason = "unverified", "gate_report_missing"
        elif not capture:
            status, reason = "unverified", "gate_run_timestamp_missing"
        elif (capture["decision_sha256"] != digest(packet) or
              not utc(packet["generated_at_utc"]) <= utc(capture["at_utc"]) <= now):
            status, reason = "unverified", "gate_run_version_or_timestamp_mismatch"
        elif abs(row["model_probability"] - p) > 1e-6:
            status, reason = "unverified", "gate_forecast_mismatch"
        elif status == "unverified":
            pass
        elif not lineup or lineup["data"]["status"] != "confirmed":
            status, reason = "unverified", "missing_lineups"
        elif not price or row["best_ask"] is None:
            status, reason = "unverified", "missing_market_price"
        elif (price["data"]["outcome"] != flag or price["data"]["ask"] != row["best_ask"]
              or price["data"]["venue"] != row["price_source"]
              or price["data"]["bid"] != row["quote_bid"]
              or price["data"]["ask_notional"] != row["quote_ask_notional"]
              or utc(price["data"]["source_at_utc"]) != utc(row["price_captured_at_utc"])):
            status, reason = "unverified", "market_price_mismatch"
        elif (now - utc(price["data"]["source_at_utc"])).total_seconds() > 900:
            status, reason = "unverified", "stale_market_price"
        elif gate and status == "paper_eligible":
            if (packet["refresh_gate"]["final_call_eligible"] and gate["stage"] == "final"
                and utc(lineup["data"]["source_at_utc"]) <= utc(price["data"]["source_at_utc"])
                and (now - utc(lineup["data"]["source_at_utc"])).total_seconds() <= 5400):
                binding = review_binding(original, lineup, price, market, flag)
                status = "eligible"
            else:
                status, reason = "unverified", "final_refresh_unverified"
        elif status == "pass" and reason in {"final_refresh_incomplete", "no_executable_price"}:
            status = "unverified"
        previous = next((e for e in reversed(events) if e["kind"] == "decision"
                         and e["data"]["market"] == market), None)
        decision = (previous if status == "eligible" and previous
                    and previous["data"]["status"] == status and previous["data"]["binding"] == binding
                    else append(journal, row["match_id"], "decision",
                                {"market": market, "outcome": flag, "status": status, "reason": reason,
                                 "binding": binding, "gate_sha256": digest(gate) if gate else None}, now=now))
        row.update(status=status, reason=reason, decision_id=decision["event_id"],
                   decision_gate_sha256=decision["data"]["gate_sha256"])
    report["summary"] = {status: sum(r["status"] == status for r in report["rows"])
                         for status in ("eligible", "pass", "unverified")}
    return report


def approved_gate(journal, gate):
    """Accounting may record only the separately approved paper entries."""
    if gate["round"] <= 15:  # preserve the untouched historical ledger semantics
        return gate
    journals = index_journals(journal)
    gate_hash = digest(gate)
    for fixture in gate["fixtures"]:
        approved = {
            (event["data"]["market"], event["data"]["outcome"])
            for event in journals.get(fixture["match_id"], [])
            if event["kind"] == "entry" and event["data"]["gate_sha256"] == gate_hash
        }
        for field in ("side", "total"):
            row = fixture[field]
            entered = (row["market"], row["football_call"]) in approved
            if entered and not row["paper_eligible"]:
                # The human-approved model track uses the configured standard paper unit
                # when the separate value gate did not suggest a stake.
                row["position_size_multiplier"] = 1.0
                row["paper_tier"] = "model_approved"
            row["paper_eligible"] = entered
    return gate
