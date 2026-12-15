"""Premier League evidence journal. No model fitting, notification or order transport."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import fcntl
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import urlparse


MARKETS = ("one_x_two", "over_under_2_5")
STEPS = ("team_news", "lineup", "price", "decision", "approval", "entry",
         "final", "correction", "closing", "notification", "job")
SHA = re.compile(r"[0-9a-f]{64}")
LOCKED_CALIBRATION = "3f0582bb038db6936ba17ce4dd2a0db7f05fde0bf2bc9b3f67c41eec614a8c5c"
LEAGUE_HOSTS = {"www.premierleague.com", "premierleague.com", "fantasy.premierleague.com"}


def utc(value):
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.tzinfo is None:
        raise ValueError("timestamp requires an offset")
    return time.astimezone(timezone.utc)


def iso(value):
    return value.astimezone(timezone.utc).isoformat()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def fixture_id(value):
    require(type(value) is int and value > 0, "invalid stable fixture ID")
    return value


def unique(rows, key):
    indexed = {}
    for row in rows:
        item = key(row)
        require(item not in indexed, f"duplicate ID: {item}")
        indexed[item] = row
    return indexed


def official_url(url):
    source = urlparse(url)
    return (source.scheme == "https" and source.hostname in LEAGUE_HOSTS
            and bool(source.path.strip("/")))


def source_reference(row):
    source = urlparse(row["source_url"])
    require(source.scheme == "https" and source.hostname, "missing public source")
    utc(row["source_at_utc"])


def validate_lock(lock, now):
    require(lock.get("calibration_sha256") == LOCKED_CALIBRATION,
            "only the Dec 7 calibration can enroll the prospective test")
    require(re.fullmatch("[0-9a-f]{40}", lock["commit"]) and SHA.fullmatch(lock["code_sha256"])
            and SHA.fullmatch(lock["settings_sha256"]), "incomplete inference lock")
    require(lock.get("verified_by") and lock.get("review_ref"), "lock is not reviewed")
    require(lock.get("closing_venue") in {"polymarket", "kalshi"}, "choose one closing benchmark prospectively")
    require(utc(lock["locked_at_utc"]) <= now <= utc(lock["starts_at_utc"]),
            "a new test must be locked before its future start")


def check_lock(lock, model, recorded, kickoff):
    if not lock:
        return "not_locked"
    if recorded < utc(lock["locked_at_utc"]) or kickoff < utc(lock["starts_at_utc"]):
        return "outside_test"
    fields = ("commit", "code_sha256", "settings_sha256", "calibration_sha256")
    return "eligible" if all(lock[k] == model.get(k) for k in fields) else "version_mismatch"


def review_binding(forecast, lineup, price, market, outcome):
    return digest({"forecast": forecast["event_id"], "lineup": lineup["event_id"],
                   "price": price["event_id"], "market": market, "outcome": outcome})


def validate_forecast(data, recorded, kickoff):
    probabilities = data["probabilities"]
    require(recorded < kickoff, "forecast is not pre-kickoff")
    require(all(type(probabilities[k]) in (float, int)
                and math.isfinite(probabilities[k]) and 0 <= probabilities[k] <= 1
                for k in ("home_win", "draw", "away_win", "over_2_5")), "invalid probabilities")
    require(abs(sum(probabilities[k] for k in ("home_win", "draw", "away_win")) - 1) < 1e-5,
            "1X2 probabilities do not sum to one")
    require(data.get("stage") in {"provisional", "final"}, "unknown forecast stage")
    for field in ("commit", "code_sha256", "settings_sha256", "calibration_sha256"):
        require(re.fullmatch("[0-9a-f]{40}" if field == "commit" else "[0-9a-f]{64}",
                             data["model"][field]), f"invalid inference pin: {field}")
    require(data.get("grade_version") and data.get("sources"), "missing source evidence")
    unique(data["sources"], lambda row: row["name"])
    for source in data["sources"]:
        source_reference(source)
        require(utc(source["source_at_utc"]) <= recorded and SHA.fullmatch(source["sha256"]),
                "late or unhashed forecast source")
    require(set(data["teams"]) == {"home", "away"}, "need both projected squads")
    for team in data["teams"].values():
        require("availability" in team and team["lineup_kind"] == "projected"
                and 0 <= team["alpha_minutes_coverage"] <= 1,
                "projections must be labeled and include availability")
        players = unique(team["players"], lambda row: fixture_id(row["player_id"]))
        require(players and all(type(p["projected_minutes"]) in (int, float)
                                and 0 <= p["projected_minutes"] <= 90
                                and ("populated_metrics" in p)
                                and (p["populated_metrics"] is None or
                                     (isinstance(p["populated_metrics"], list) and
                                      all(isinstance(m, str) for m in p["populated_metrics"]) and
                                      len(set(p["populated_metrics"])) == len(p["populated_metrics"])))
                                for p in players.values()), "invalid projected player or metric coverage")
        require(abs(sum(p["projected_minutes"] for p in players.values()) - 990) < .15,
                "team projected minutes do not reconcile")
    require(set(data["calls"]) == set(MARKETS), "missing model call")
    for market, call in data["calls"].items():
        outcomes = {"home_win", "draw", "away_win"} if market == MARKETS[0] else {"over_2_5", "under_2_5"}
        require(call in outcomes | {"pass"}, "unknown call")


def validate(events):
    require(events and events[0]["kind"] == "fixture", "journal must begin with fixture")
    unique(events, lambda row: row["event_id"])
    fixture = events[0]["data"]
    ident = fixture_id(fixture["match_id"])
    kickoff = utc(fixture["kickoff_utc"])
    require(fixture["competition"] == "Premier League" and official_url(fixture["source_url"])
            and fixture["home_team"] != fixture["away_team"] and 1 <= fixture["round"] <= 38,
            "unverified Premier League fixture identity")
    previous = utc(events[0]["recorded_at_utc"])
    last_id = None
    for event in events:
        require(event.get("previous_event_id") == last_id, "broken append-only event chain")
        last_id = event["event_id"]
    forecast, lineup, result = None, None, None
    prices, decisions, approvals, entries = {}, {}, {}, set()
    for event in events[1:]:
        now = utc(event["recorded_at_utc"])
        data, kind = event["data"], event["kind"]
        require(now >= previous, "events must be appended in recording order")
        previous = now
        require(event["match_id"] == ident and kind in (*STEPS, "forecast"), "wrong fixture or event")
        market = data.get("market")
        if kind == "forecast":
            require(forecast is None, "duplicate original forecast")
            validate_forecast(data, now, kickoff)
            forecast = event
        elif kind == "team_news":
            source_reference(data)
            require(utc(data["source_at_utc"]) <= now and data.get("lineup_kind") == "projected",
                    "team news is future-dated or not labeled projected")
        elif kind == "lineup":
            require(data["status"] in {"confirmed", "missing_lineups", "failed", "stale_inputs"},
                    "unknown lineup status")
            if data["status"] == "confirmed":
                source_reference(data)
                require(utc(data["source_at_utc"]) <= now and data.get("kind") == "official"
                        and all(len(set(data[k])) == len(data[k]) == 11 and
                                all(type(p) is int and p > 0 for p in data[k])
                                for k in ("home_starters", "away_starters")), "invalid confirmed XI")
            lineup = event
        elif kind == "price":
            source_reference(data)
            require(market in MARKETS and data["settlement_scope"] == "regulation"
                    and data["venue"] in {"kalshi", "polymarket"} and data.get("market_id")
                    and utc(data["source_at_utc"]) <= now
                    and 0 < data["bid"] <= data["ask"] < 1 and data["ask_notional"] > 0,
                    "invalid executable price")
            prices[market] = event
        elif kind == "decision":
            require(forecast and market in MARKETS and
                    forecast["data"]["calls"][market] == data["outcome"] != "pass",
                    "decision is not bound to a flagged call")
            require(now < kickoff and data["status"] in {"eligible", "pass", "unverified"}
                    and bool(data["reason"]), "late or missing decision")
            if data["status"] == "eligible":
                price = prices.get(market)
                require(lineup and lineup["data"]["status"] == "confirmed" and price
                        and price["data"]["outcome"] == data["outcome"]
                        and utc(lineup["data"]["source_at_utc"]) <= utc(price["data"]["source_at_utc"])
                        and now - utc(price["data"]["source_at_utc"]) <= timedelta(minutes=15)
                        and now - utc(lineup["data"]["source_at_utc"]) <= timedelta(minutes=90)
                        and SHA.fullmatch(data.get("gate_sha256", ""))
                        and data["binding"] == review_binding(forecast, lineup, price, market, data["outcome"]),
                        "eligibility requires fresh confirmed lineups and the exact price")
            decisions[market] = event
        elif kind == "approval":
            decision = decisions.get(market)
            require(now < kickoff and decision and decision["data"]["status"] == "eligible"
                    and data.get("decision_id") == decision["event_id"]
                    and data.get("binding") == decision["data"]["binding"]
                    and data.get("channel") == "private_dot"
                    and SHA.fullmatch(data.get("approval_reference", ""))
                    and utc(decision["recorded_at_utc"]) <= utc(data["approved_at_utc"]) <= now,
                    "entry requires explicit, fresh approval of this call")
            approvals[market] = event
        elif kind == "entry":
            decision, approval, price = decisions.get(market), approvals.get(market), prices.get(market)
            require(now < kickoff and market not in entries and forecast and decision and approval
                    and price and lineup and lineup["data"]["status"] == "confirmed"
                    and decision["data"]["status"] == "eligible"
                    and data.get("decision_id") == decision["event_id"] == approval["data"]["decision_id"]
                    and data.get("approval_id") == approval["event_id"]
                    and data.get("binding") == review_binding(forecast, lineup, price, market, data["outcome"])
                    == approval["data"]["binding"] and data.get("paper_only") is True
                    and now - utc(price["data"]["source_at_utc"]) <= timedelta(minutes=15)
                    and data.get("final_gate_passed") is True
                    and data.get("gate_sha256") == decision["data"]["gate_sha256"],
                    "no valid paper approval, verified gate, or current evidence")
            entries.add(market)
        elif kind in {"final", "correction"}:
            require(official_url(data["source_url"]) and data["status"] == "final"
                    and all(data.get(k) == fixture[k] for k in ("home_team", "away_team", "kickoff_utc"))
                    and all(type(data[k]) is int and data[k] >= 0
                            for k in ("final_home_goals", "final_away_goals"))
                    and kickoff < utc(data["final_observed_at_utc"]) <= now,
                    "unverified result or chronology")
            if data.get("official_final_at_utc"):
                require(kickoff < utc(data["official_final_at_utc"]) <= utc(data["final_observed_at_utc"]),
                        "invalid official full-time timestamp")
            require((kind == "final" and result is None) or
                    (kind == "correction" and result and data.get("supersedes") == result["event_id"]
                     and data.get("reason")), "duplicate result or correction missing parent")
            result = event
        elif kind == "closing":
            source_reference(data)
            require(data.get("market") == MARKETS[1] and data.get("line") == 2.5
                    and data.get("settlement_scope") == "regulation" and data.get("verified_closing") is True
                    and data.get("market_id") and data.get("venue") in {"polymarket", "kalshi"}
                    and all(data.get(k) == fixture[k] for k in ("home_team", "away_team", "kickoff_utc")) and
                    kickoff - timedelta(minutes=15) <= utc(data["source_at_utc"]) < kickoff
                    and utc(data["source_at_utc"]) <= now
                    and all(0 < data[k] < 1 for k in ("over_implied", "under_implied")),
                    "closing quote must be verified, complete and pre-kickoff")
        elif kind == "notification":
            due = kickoff - timedelta(minutes=75)
            require(data["status"] in {"delivered", "failed"} and data["channel"] == "private_dot"
                    and utc(data["scheduled_for_utc"]) == due and data.get("batch_id")
                    and (data["status"] != "delivered" or
                         (SHA.fullmatch(data.get("delivery_reference", "")) and
                          due <= utc(data["delivered_at_utc"]) <= now)),
                    "missing Dot delivery evidence")
        elif kind == "job":
            require(data["step"] in {"team_news", "lineup", "price", "decision", "notification", "result"}
                    and data["status"] in {"ran", "failed", "not_run", "late", "stale_inputs", "version_mismatch"},
                    "unknown job status")
    return fixture


def append(root, ident, kind, data, *, now=None):
    """Append one event under a per-fixture lock; the service clock owns recording time."""
    ident = fixture_id(ident)
    now = now or datetime.now(timezone.utc)
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{ident}.jsonl"
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        events = read_events(path) if path.exists() else []
        event = {
            "match_id": ident, "kind": kind, "recorded_at_utc": iso(now), "data": data,
            "previous_event_id": events[-1]["event_id"] if events else None,
        }
        event["event_id"] = digest(event)
        validate([*events, event])
        require(event["match_id"] == (events[0]["data"]["match_id"] if events else data["match_id"]),
                "fixture ID differs from journal")
        with path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(event, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
            output.flush()
            os.fsync(output.fileno())
        return event


def read_events(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    for row in rows:
        require(row["event_id"] == digest({k: v for k, v in row.items() if k != "event_id"}),
                "event checksum mismatch")
    return rows


def index_journals(root):
    streams = []
    for path in sorted(root.glob("*.jsonl")):
        events = read_events(path)
        fixture = validate(events)
        require(path.stem == str(fixture["match_id"]), "fixture ID differs from filename")
        streams.append(events)
    return unique(streams, lambda events: events[0]["data"]["match_id"])


def summary(events, now, lock=None):
    fixture = events[0]["data"]
    kickoff = utc(fixture["kickoff_utc"])
    by_kind = {}
    closes = {}
    market_events = {}
    for event in events[1:]:
        if utc(event["recorded_at_utc"]) > now:
            continue
        by_kind[event["kind"]] = event
        data = event["data"]
        if "market" in data:
            market_events[(event["kind"], data["market"])] = event
        if event["kind"] == "job":
            by_kind["job:" + data["step"]] = event
        if event["kind"] == "closing":
            latest = closes.get(data["venue"])
            if latest is None or utc(latest["data"]["source_at_utc"]) < utc(data["source_at_utc"]):
                closes[data["venue"]] = event
    original = by_kind.get("forecast")
    forecast = original["data"] if original else None
    lock_status = check_lock(lock, forecast["model"], utc(original["recorded_at_utc"]), kickoff) if original else None
    lineup = by_kind.get("lineup")
    lineup_status = lineup["data"]["status"] if lineup else "missing_lineups"
    if lineup and utc(lineup["recorded_at_utc"]) >= kickoff:
        lineup_status = "late_lineup_check"
    news = by_kind.get("team_news")
    if news:
        observed = utc(news["data"]["source_at_utc"])
        checked = utc(news["recorded_at_utc"])
        news_status = "checked" if (kickoff - timedelta(hours=24) <= checked <= kickoff - timedelta(hours=12)
                                    and observed >= kickoff - timedelta(hours=24)) else (
                                        "stale_inputs" if observed < kickoff - timedelta(hours=24)
                                        else "outside_12_to_24_hour_window")
    else:
        news_status = "job_not_observed" if now >= kickoff - timedelta(hours=12) else "pending"
    if not news and by_kind.get("job:team_news"):
        news_status = by_kind["job:team_news"]["data"]["status"]
    result = by_kind.get("correction", by_kind.get("final"))
    closing = closes.get(lock["closing_venue"]) if lock and "closing_venue" in lock else by_kind.get("closing")
    notified = by_kind.get("notification")
    notification = "pending" if now < kickoff - timedelta(minutes=75) else "no_delivery_record"
    if notified:
        data = notified["data"]
        notification = data["status"]
        if notification == "delivered" and utc(data["delivered_at_utc"]) >= kickoff:
            notification = "delivered_late"
        elif notification == "delivered" and utc(data["delivered_at_utc"]) > kickoff - timedelta(minutes=74):
            notification = "delivered_after_target"
    calls = {}
    approval_requests = []
    for market, outcome in (forecast["calls"].items() if forecast else []):
        if outcome == "pass":
            continue
        price = market_events.get(("price", market))
        decision = market_events.get(("decision", market))
        entry = market_events.get(("entry", market))
        blockers = []
        if lock_status == "version_mismatch":
            blockers.append("model_version_mismatch")
        if not lineup or lineup_status != "confirmed":
            blockers.append(lineup_status)
        if not price:
            blockers.append("missing_market_price")
        elif utc(price["data"]["source_at_utc"]) >= kickoff:
            blockers.append("late_market_price")
        elif min(now, kickoff) - utc(price["data"]["source_at_utc"]) > timedelta(minutes=15):
            blockers.append("stale_market_price")
        if not decision:
            job = by_kind.get("job:decision")
            blockers.append("decision_" + job["data"]["status"] if job else
                            ("decision_job_not_observed" if now >= kickoff else "decision_not_recorded"))
        elif decision["data"]["status"] == "eligible" and not entry:
            current = price and lineup and review_binding(original, lineup, price, market, outcome)
            if current != decision["data"]["binding"]:
                blockers.append("changed_lineup_or_price_requires_new_approval")
        calls[market] = {
            "outcome": outcome, "model_probability": (1 - forecast["probabilities"]["over_2_5"]
                                         if outcome == "under_2_5" else forecast["probabilities"][outcome]),
            "status": ("unverified" if not decision or
                ("changed_lineup_or_price_requires_new_approval" in blockers) else decision["data"]["status"]),
            "reason": decision["data"]["reason"] if decision else None,
            "decision_at_utc": decision["recorded_at_utc"] if decision else None,
            "blockers": blockers, "paper_entry": bool(entry),
        }
        approval = market_events.get(("approval", market))
        if (now < kickoff and decision and not blockers and not entry
                and decision["data"]["status"] == "eligible"
                and (not approval or approval["data"]["decision_id"] != decision["event_id"])):
            approval_requests.append({
                "market": market, "outcome": outcome, "model_probability": calls[market]["model_probability"],
                "decision_id": decision["event_id"], "binding": decision["data"]["binding"],
                "price": {key: price["data"][key] for key in ("venue", "ask", "source_at_utc")},
            })
    return {
        **fixture, "forecast_at_utc": original["recorded_at_utc"] if original else None,
        "forecast_stage": forecast["stage"] if forecast else None,
        "model": forecast["model"] if forecast else None,
        "probabilities": forecast["probabilities"] if forecast else None,
        "test_status": lock_status, "calls": calls, "approval_requests": approval_requests,
        "team_news": news_status,
        "lineup": lineup_status, "notification": notification,
        "official_result": result["data"] if result else None,
        "settlement_lag_seconds": (utc(result["recorded_at_utc"]) -
            utc(result["data"]["official_final_at_utc"])).total_seconds()
            if result and result["data"].get("official_final_at_utc") else None,
        "result_recording_lag_seconds": (utc(result["recorded_at_utc"]) -
            utc(result["data"]["final_observed_at_utc"])).total_seconds() if result else None,
        "closing_over_probability": (closing["data"]["over_implied"] /
            (closing["data"]["over_implied"] + closing["data"]["under_implied"])) if closing else None,
        "job_statuses": {k[4:]: v["data"]["status"] for k, v in by_kind.items() if k.startswith("job:")},
    }


def alert_batches(rows, now):
    """Read-only payload for the already scheduled Dot delivery job."""
    groups = {}
    for row in rows:
        kickoff = utc(row["kickoff_utc"])
        due = kickoff - timedelta(minutes=75)
        if due <= now < kickoff and row["notification"] not in {"delivered", "delivered_after_target"}:
            groups.setdefault(iso(due), []).append({key: row[key] for key in (
                "match_id", "home_team", "away_team", "team_news", "lineup", "calls",
                "approval_requests", "job_statuses")})
    return [{"batch_id": "PL:" + due, "scheduled_for_utc": due,
             "fixtures": sorted(fixtures, key=lambda row: row["match_id"])}
            for due, fixtures in sorted(groups.items())]


def publication_metrics(rows, dashboard):
    """Compare with independently fetched public bytes, never the build directory."""
    public = unique(
        [row for slate in dashboard["forecasts"]["premier_league"] for row in slate["fixtures"]],
        lambda row: row["match_id"],
    )
    official = [row for row in rows if row["official_result"]]
    missing, conflicts = [], []
    for row in official:
        match = public.get(row["match_id"])
        result = row["official_result"]
        expected = f"{result['final_home_goals']}–{result['final_away_goals']}"
        if not match or match["score"] is None:
            missing.append(row["match_id"])
        elif match["score"] != expected or any(match[k] != row[k] for k in ("home_team", "away_team", "kickoff_utc")):
            conflicts.append(row["match_id"])
    return {"verified_finals": len(official), "posted_matching_finals": len(official) - len(missing) - len(conflicts),
            "unposted_match_ids": missing, "conflicting_match_ids": conflicts}


def metrics(rows):
    rows = sorted(rows, key=lambda row: (utc(row["kickoff_utc"]), row["match_id"]))
    flags = [call for row in rows for call in row["calls"].values()]
    eligible = [row for row in rows if row["test_status"] == "eligible"][:100]
    paired = [row for row in eligible if row["official_result"] and row["probabilities"]
              and row["closing_over_probability"] is not None]
    def outcome(row):
        result = row["official_result"]
        return int(result["final_home_goals"] + result["final_away_goals"] > 2)
    def measure(window):
        def model(row):
            return row["probabilities"]["over_2_5"]
        def market(row):
            return row["closing_over_probability"]
        return {
            "n": len(window),
            "model_brier": sum((model(row) - outcome(row)) ** 2 for row in window) / len(window),
            "market_brier": sum((market(row) - outcome(row)) ** 2 for row in window) / len(window),
            "model_hit_rate": sum((model(row) >= .5) == outcome(row) for row in window) / len(window),
            "market_hit_rate": sum((market(row) >= .5) == outcome(row) for row in window) / len(window),
        }
    return {
        "workflow": {
            "fixtures": len(rows), "pre_kickoff_forecasts": sum(bool(r["forecast_at_utc"]) for r in rows),
            "flagged_calls": len(flags), "timestamped_decisions": sum(bool(c["decision_at_utc"]) for c in flags),
            "flags_with_named_blocker": sum(bool(c["blockers"]) for c in flags if not c["decision_at_utc"]),
            "lineup_notification_statuses": dict(Counter(r["notification"] for r in rows)),
            "official_finals": sum(bool(r["official_result"]) for r in rows),
            "missing_official_finals": sum(not r["official_result"] for r in rows),
            "missing_closing_quotes": sum(r["closing_over_probability"] is None for r in rows),
        },
        "historical_baseline": {"fixtures": 130, "rounds": "MW2–14", "prospective": False},
        "prospective": {
            "target": 100, "enrolled": len(eligible), "paired": len(paired), "unpaired": len(eligible) - len(paired),
            "missing_finals": sum(not r["official_result"] for r in eligible),
            "missing_closes": sum(r["closing_over_probability"] is None for r in eligible),
            "rolling_30_game_brier": [{"through_match_id": paired[i]["match_id"],
                                        **measure(paired[i-29:i+1])} for i in range(29, len(paired))],
            "paired_summary": measure(paired) if paired else None,
        },
    }
