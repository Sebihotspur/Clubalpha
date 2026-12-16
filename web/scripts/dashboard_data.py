"""Small display payload assembled from the newest existing artifacts."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from clubalpha.research_cycle import load_registered_cycle
from web.scripts.fixture_audit_data import load_public_audit

LEDGER_MARKETS = ("one_x_two", "over_under_2_5")
SIDES = ("home_win", "draw", "away_win")
PNL_AVERAGE_DAYS = 5
MATCH_DAY_ZONE = ZoneInfo("America/New_York")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def scoreline(result):
    return f"{result['final_home_goals']}–{result['final_away_goals']}"


def append_website_scores(artifacts, slates, results):
    """Reconcile league score-only evidence for display, not training or paper."""
    league_hosts = {"premierleague.com", "www.premierleague.com", "fantasy.premierleague.com"}
    official = {}
    for path in sorted((artifacts / "pl_website_scores").glob("*.json")):
        packet = read_json(path)
        source = urlparse(packet["source_url"])
        if (packet["version"] != "clubalpha_pl_website_scores_v1"
                or packet["competition"] != "Premier League"
                or source.scheme != "https" or source.hostname not in league_hosts):
            raise ValueError(f"unverified Premier League score source: {path}")
        observed = timestamp(packet["observed_at_utc"])
        scheduled = slates.get(int(packet["round"]), {})
        ids = [row["match_id"] for row in packet["fixtures"]]
        if len(ids) != len(set(ids)) or set(ids) != set(scheduled):
            raise ValueError(f"duplicate or unmatched Premier League fixture IDs: {path}")
        for row in packet["fixtures"]:
            match_id = row["match_id"]
            frozen_at, forecast, _ = scheduled[match_id]
            kickoff = timestamp(row["kickoff_utc"])
            if (any(row[key] != forecast[key] for key in ("home_team", "away_team", "kickoff_utc"))
                    or frozen_at >= kickoff):
                raise ValueError(f"score evidence does not join the frozen fixture {match_id}")
            if row["status"] in {"scheduled", "pending"} and row["score"] is None:
                continue
            score = row["score"]
            if (row["status"] != "final" or observed <= kickoff or not isinstance(score, list)
                    or len(score) != 2 or not all(type(goals) is int and goals >= 0 for goals in score)):
                raise ValueError(f"unverified final for Premier League fixture {match_id}")
            home, away = score
            result = {
                "final_home_goals": home, "final_away_goals": away,
                "outcome": "home_win" if home > away else "away_win" if home < away else "draw",
            }
            old = results.setdefault(match_id, result)
            if scoreline(old) != scoreline(result):
                raise ValueError(f"conflicting official scores for fixture {match_id}")
            official.setdefault(match_id, {
                "final_home_goals": home, "final_away_goals": away,
                "source_url": packet["source_url"], "observed_at_utc": packet["observed_at_utc"],
            })
    return official


def fixture_slates(artifacts, audit=None):
    """Use the newest saved pre-kickoff decision per fixture and append results."""
    slates = {}
    results = {}
    result_streams = set()
    for path in sorted((artifacts / "matchweek_research").glob("*/decisions.json")):
        doc = read_json(path)
        if doc.get("summary", {}).get("capital_deployment_ready"):
            raise ValueError(f"dashboard is paper only: {path}")
        freeze = timestamp(doc["generated_at_utc"])
        fixtures = slates.setdefault(int(doc["round"]), {})
        result_streams.update(
            artifacts.parent / Path(source).with_name("results.jsonl")
            for source in doc.get("provenance", {})
            if source.startswith("artifacts/contextual_interaction/")
            and source.endswith("/predictions.jsonl")
        )
        for row in doc["fixtures"]:
            match_id = int(row["match_id"])
            if freeze >= timestamp(row["kickoff_utc"]):
                continue
            old = fixtures.get(match_id)
            if old is None or freeze > old[0]:
                fixtures[match_id] = (
                    freeze, row, bool(row["final_call_eligible"]),
                )
    for path in sorted(result_streams):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            result = json.loads(line)
            match_id = int(result["match_id"])
            old = results.setdefault(match_id, result)
            if scoreline(old) != scoreline(result):
                raise ValueError(f"conflicting settled score for {match_id}")
    website_finals = append_website_scores(artifacts, slates, results)
    output = []
    audit = audit or {}
    for round_number, fixtures in sorted(slates.items(), reverse=True):
        if not fixtures:
            continue
        rows = []
        for match_id, (freeze, row, final) in fixtures.items():
            side, total = row["side_decision"], row["total_decision"]
            result = results.get(match_id)
            proof = audit.get(match_id)
            # Keep the replay's point-in-time evidence intact. Later league
            # scores can complete the display, not the pre-kickoff audit.
            if (proof and proof.get("replay") and not proof.get("official_result")
                    and match_id in website_finals):
                proof = {**proof, "official_result": website_finals[match_id],
                         "result_status": "official_final"}
            if proof and proof.get("official_result"):
                official = proof["official_result"]
                if result and scoreline(result) != scoreline(official) and proof.get("replay"):
                    raise ValueError(f"official reconciliation conflicts with archived score for {match_id}")
                home, away = official["final_home_goals"], official["final_away_goals"]
                result = {**official, "outcome": "home_win" if home > away else "away_win" if home < away else "draw"}
            rows.append({
                **{key: row[key] for key in ("home_team", "away_team", "kickoff_utc")},
                "match_id": match_id,
                "frozen_at": freeze.isoformat(),
                "final_forecast": final,
                "probabilities": {key: row["calibrated_probabilities"][key]
                                  for key in ("home_win", "draw", "away_win")},
                "predicted_xg": row["calibrated_predicted_xg"],
                "side_call": side["call"],
                "side_leader": side["leader"],
                "over_probability": total["over_probability"],
                "total_call": total["call"],
                "score": scoreline(result) if result else None,
                "actual_side": result["outcome"] if result else None,
                "actual_over": (result["final_home_goals"] + result["final_away_goals"] > 2)
                if result else None,
                **({"audit": proof} if proof else {}),
            })
        rows.sort(key=lambda row: (row["kickoff_utc"], row["home_team"]))
        settled = [row for row in rows if row["score"] is not None]
        output.append({
            "round": round_number,
            "fixtures": rows,
            "settled": len(settled),
            "updated_at": max(timestamp(row["frozen_at"]) for row in rows).isoformat(),
            "provisional": any(not row["final_forecast"] for row in rows if not row["score"]),
            "leader_hits": sum(row["side_leader"] == row["actual_side"] for row in settled),
            "total_direction_hits": sum((row["over_probability"] >= 0.5) == row["actual_over"]
                                        for row in settled),
        })
    return output


def archived_forecast(fixture, probabilities, freeze, result=None, *, side=None, total=None, kind):
    if freeze >= timestamp(fixture["kickoff_utc"]):
        return None
    sides = {key: probabilities[key] for key in SIDES}
    return {
        **{key: fixture[key] for key in ("match_id", "home_team", "away_team", "kickoff_utc")},
        "frozen_at": freeze.isoformat(),
        "forecast_kind": kind,
        "probabilities": sides,
        "side_leader": max(sides, key=sides.get),
        "side_call": side,
        "total_call": total,
        "over_probability": probabilities["over"]["2.5"],
        "score": scoreline(result) if result else None,
        "actual_side": result["outcome"] if result else None,
        "actual_over": (result["final_home_goals"] + result["final_away_goals"] > 2)
        if result else None,
    }


def forecast_rounds(fixtures):
    rounds = []
    for number, rows in sorted(fixtures.items(), reverse=True):
        items = sorted(rows.values(), key=lambda row: (row["kickoff_utc"], row["home_team"]))
        forecast = [row for row in items if row.get("frozen_at")]
        scored = [row for row in forecast if row["score"] is not None]
        rounds.append({
            "round": number,
            "fixtures": items,
            "forecast_count": len(forecast),
            "final_count": sum(row["score"] is not None for row in items),
            "settled": len(scored),
            "markets": {
                "one_x_two": accuracy(sum(row["side_leader"] == row["actual_side"] for row in scored), len(scored)),
                "over_under_2_5": accuracy(
                    sum((row["over_probability"] >= 0.5) == row["actual_over"] for row in scored), len(scored)
                ),
            },
        })
    return rounds


def premier_forecast_archive(root, slates):
    fixtures = defaultdict(dict)
    registry = read_json(root / "config/research-loop-2026-27.json")
    for cycle in registry["cycles"]:
        data = load_registered_cycle(root, cycle)
        manifest = read_json(data["archive"] / "manifest.json")
        saved = (manifest.get("frozen_at_utc") or manifest.get("published_at_utc")
                 or manifest.get("as_of_utc") or manifest.get("generated_at_utc")
                 or read_json(data["archive"] / "report.json").get("generated_at_utc"))
        if not saved:
            continue
        results = {int(row["match_id"]): row for row in data["results"]}
        for row in data["predictions"]:
            fixture = row["fixture"]
            match_id = int(fixture["match_id"])
            archived = archived_forecast(
                fixture, row["contextual"]["probabilities"], timestamp(saved),
                results.get(match_id), kind="Archived model",
            )
            if archived:
                archive = fixtures[int(fixture["round"])]
                if match_id not in archive or timestamp(archive[match_id]["frozen_at"]) < timestamp(saved):
                    archive[match_id] = archived

    # The saved decision packet is the published forecast for recent slates.
    for slate in slates:
        archive = fixtures[slate["round"]]
        for row in slate["fixtures"]:
            earlier = archive.get(row["match_id"])
            result = {key: earlier[key] for key in ("score", "actual_side", "actual_over")} if earlier else {}
            newer = {**row, "forecast_kind": "Calibrated model"}
            if earlier and not row["score"]:
                newer.update(result)
            archive[row["match_id"]] = newer
    return forecast_rounds(fixtures)


def ucl_cycles(root):
    return sorted(
        (doc for path in (root / "reports").glob("ucl-alpha-cycle-*.json")
         if (doc := read_json(path)).get("competition") == "Champions League"),
        key=lambda row: timestamp(row["generated_at_utc"]),
    )


def ucl_forecast_archive(root, reviews, captures):
    fixtures = defaultdict(dict)
    for slate in sorted([*reviews, *captures], key=lambda row: timestamp(
        row.get("captured_at_utc") or row["generated_at_utc"]
    )):
        matchday = int(slate["matchday"])
        for row in slate.get("fixtures", slate.get("matches", [])):
            score = row.get("score")
            if isinstance(score, str):
                match = re.fullmatch(r"\s*(\d+)\s*[-–]\s*(\d+)\s*", score)
                score = dict(zip(("home", "away"), map(int, match.groups()))) if match and row["status"] == "final" else None
            elif not isinstance(score, dict) or row["status"] != "completed":
                score = None
            match_id = int(row["match_id"])
            old = fixtures[matchday].get(match_id)
            if not score and old and old["score"] is not None:
                continue
            home, away = (score["home"], score["away"]) if score else (None, None)
            fixtures[matchday][match_id] = {
                **{key: row[key] for key in ("match_id", "home_team", "away_team", "kickoff_utc")},
                "score": f"{home}–{away}" if score else None,
                "actual_side": ("home_win" if home > away else "away_win" if away > home else "draw") if score else None,
                "actual_over": home + away > 2 if score else None,
            }

    for cycle in ucl_cycles(root):
        freeze = timestamp(cycle["generated_at_utc"])
        archive = fixtures[int(cycle["upcoming"]["matchday"])]
        for row in cycle["upcoming"]["predictions"]:
            archived = archived_forecast(
                row, row["probabilities"], freeze, side=row["side_research_candidate"]["call"],
                total=row["total_research_candidate"]["call"], kind="UCL research model",
            )
            if archived is None:
                continue
            old = archive.get(int(row["match_id"]))
            if old:
                if timestamp(old["kickoff_utc"]) != timestamp(row["kickoff_utc"]):
                    continue
                archived.update({key: old[key] for key in ("score", "actual_side", "actual_over")})
            archive[int(row["match_id"])] = archived
    return forecast_rounds(fixtures)


def paper_entry_decision(position, decisions):
    """Match the entry to the exact forecast that existed at the quoted price."""
    capture = position.get("price_captured_at_utc")
    if not capture or position.get("model_probability") is None:
        return None, None
    cutoff, kickoff = timestamp(capture), timestamp(position["kickoff_utc"])
    for doc in decisions:
        if not timestamp(doc["generated_at_utc"]) <= cutoff < kickoff:
            continue
        for row in doc["fixtures"]:
            if row["match_id"] != position["match_id"] or timestamp(row["kickoff_utc"]) != kickoff:
                continue
            market = row["total_decision"] if position["market"] == "over_under_2_5" else row["side_decision"]
            probability = market.get("call_probability", market.get("leader_probability"))
            if market["call"] == position["outcome"] and probability is not None and abs(probability - position["model_probability"]) <= 1e-6:
                return doc, row
    return None, None


def paper_entry_reason(position, decisions):
    chance = position.get("model_probability")
    ask = position.get("captured_best_ask")
    if chance is None or ask is None:
        return None
    reasons = []
    market = position.get("market")
    doc, fixture = paper_entry_decision(position, decisions)
    if fixture and market == "over_under_2_5":
        xg = fixture["calibrated_predicted_xg"]["total"]
        others = [row["calibrated_predicted_xg"]["total"] for row in doc["fixtures"] if row is not fixture]
        if others and position["outcome"] == "over_2_5" and xg > max(others):
            reasons.append("We expected more goals here than in any other match that week.")
        elif others and position["outcome"] == "under_2_5" and xg < min(others):
            reasons.append("We expected fewer goals here than in any other match that week.")
    if not reasons and chance > 0.5 and market == "over_under_2_5":
        goals = "three goals or more" if position["outcome"] == "over_2_5" else "two goals or fewer"
        reasons.append(f"We thought {goals} were more likely than not.")
    edge = chance - ask
    reduced = position.get("position_size_multiplier", 1) < 1
    if 0 < edge < 0.05:
        reasons.append(
            "The price only gave us a small advantage, so we kept the paper bet small."
            if reduced else "The price gave us a small advantage."
        )
    elif edge > 0:
        reasons.append("We thought the outcome was more likely than the price suggested.")
        if reduced:
            reasons.append("We kept the paper bet small.")
    else:
        reasons.append("The saved price didn't give us an advantage.")
    return " ".join(reasons)


def paper_entry_facts(root, position, decisions):
    if position["competition"] == "ucl":
        capture = position.get("price_captured_at_utc")
        chance = position.get("model_probability")
        if not capture or chance is None:
            return {}
        kickoff = timestamp(position["kickoff_utc"])
        for cycle in reversed(ucl_cycles(root)):
            if not timestamp(cycle["generated_at_utc"]) <= timestamp(capture) < kickoff:
                continue
            for row in cycle["upcoming"]["predictions"]:
                if row["match_id"] != position["match_id"] or timestamp(row["kickoff_utc"]) != kickoff:
                    continue
                probabilities = row["probabilities"]
                outcome = position["outcome"]
                if outcome in ("over_2_5", "under_2_5"):
                    over = probabilities["over"]["2.5"]
                    probability = over if outcome == "over_2_5" else 1 - over
                else:
                    probability = probabilities.get(outcome)
                if probability is not None and abs(probability - chance) <= 1e-6:
                    return {"projected_xg": row["predicted_xg"], "players": []}
        return {}
    doc, fixture = paper_entry_decision(position, decisions)
    if not fixture:
        return {}
    facts = {"projected_xg": fixture["calibrated_predicted_xg"], "players": []}
    baseline = next((source for source in doc.get("provenance", {}) if
                     source.startswith("artifacts/current_") and source.endswith("/predictions.jsonl")), None)
    if not baseline:
        return facts
    manifest = (root / baseline).with_name("manifest.json")
    if not manifest.is_file():
        return facts
    source = read_json(manifest).get("inputs", {}).get("projected_xi_alpha") or {}
    path = root / source.get("path", "")
    if not path.is_file() or sha256(path.read_bytes()).hexdigest() != source.get("sha256"):
        return facts
    snapshot = read_json(path)
    if not snapshot.get("generated_at_utc") or timestamp(snapshot["generated_at_utc"]) > timestamp(doc["generated_at_utc"]):
        return facts
    metric, label = ("defensive_prevention_z", "defensive rating") if position["outcome"] == "under_2_5" else (
        "scoring_threat_z", "scoring-threat rating"
    )
    for club in snapshot["clubs"]:
        if club.get("next_fixture", {}).get("match_id") != position["match_id"]:
            continue
        players = [row for row in club["expected_xi"] if row.get(metric) is not None and row.get("player")]
        if players:
            best = max(players, key=lambda row: row[metric])
            facts["players"].append({"name": best["player"], "team": club["team"], "rating": label})
    return facts


def paper_book(artifacts, legacy, fixture_competitions):
    saved = {}
    for path in sorted((artifacts / "paper_performance").glob("*/ledger.json")):
        doc = read_json(path)
        for position in doc["books"]["official_paper"]:
            if position.get("official_position") is not True or not position.get("official_stake_units"):
                continue
            key = position["selection_id"]
            if key not in saved:
                raw_competition = position.get("competition") or doc.get("competition")
                league = {"Premier League": "premier_league", "Champions League": "ucl"}.get(
                    raw_competition, raw_competition
                )
                saved[key] = {**position, "competition": fixture_competitions.get(int(position["match_id"]), league)}
            elif position["settled"] and not saved[key]["settled"]:
                original = saved[key]
                entry_fields = ("captured_best_ask", "captured_source", "official_stake_units")
                if all(original[field] == position[field] for field in entry_fields):
                    original.update({field: position[field] for field in (
                        "settled", "won", "score", "official_gross_pnl_units",
                    )})
    reference = {
        position["selection_id"]: position["paper_risk_units"]
        for position in legacy.get("positions", [])
    }
    fields = ("match_id", "competition", "fixture", "kickoff_utc", "market", "outcome",
              "captured_best_ask", "captured_source", "model_vs_executable_ask",
              "model_probability", "official_stake_units", "settled", "won",
              "official_gross_pnl_units", "score")
    decisions = sorted(
        (read_json(path) for path in (artifacts / "matchweek_research").glob("*/decisions.json")),
        key=lambda doc: timestamp(doc["generated_at_utc"]),
        reverse=True,
    )
    return sorted(
        [
            {
                **{key: row.get(key) for key in fields},
                "risk_reference": reference.get(key),
                "entry_reason": paper_entry_reason(row, decisions),
                "entry_facts": paper_entry_facts(artifacts.parent, row, decisions),
            }
            for key, row in saved.items()
        ],
        key=lambda row: row["kickoff_utc"],
        reverse=True,
    )


def accuracy(hits, settled):
    if not 0 <= hits <= settled:
        raise ValueError("invalid matchweek accuracy counts")
    return {
        "hits": hits,
        "misses": settled - hits,
        "settled": settled,
        "hit_rate": round(hits / settled, 6) if settled else None,
    }


def overall_forecast_record(forecasts):
    """Pool the displayed frozen directions, not selective calls or paper positions."""
    def summarize(rounds):
        return {
            "forecast_count": sum(round_["forecast_count"] for round_ in rounds),
            "settled": sum(round_["settled"] for round_ in rounds),
            "markets": {
                key: accuracy(
                    sum(round_["markets"][key]["hits"] for round_ in rounds),
                    sum(round_["markets"][key]["settled"] for round_ in rounds),
                )
                for key in LEDGER_MARKETS
            },
        }

    return {
        "overall": summarize([round_ for rounds in forecasts.values() for round_ in rounds]),
        "competitions": {
            key: {**summarize(rounds),
                  "rounds": sorted(round_["round"] for round_ in rounds if round_["forecast_count"])}
            for key, rounds in forecasts.items()
        },
    }


def pnl_history(positions, pnl_key):
    """Group settled P&L by fixture day, without mixing paper and benchmark."""
    by_day = defaultdict(lambda: [Decimal(0), 0])
    pending = 0
    for row in positions:
        if not row["settled"]:
            pending += 1
            continue
        day = timestamp(row["kickoff_utc"]).astimezone(MATCH_DAY_ZONE).date().isoformat()
        by_day[day][0] += Decimal(str(row[pnl_key]))
        by_day[day][1] += 1

    running = Decimal(0)
    window = []
    points = []
    for day, (daily_pnl, count) in sorted(by_day.items()):
        running += daily_pnl
        window.append(running)
        if len(window) > PNL_AVERAGE_DAYS:
            window.pop(0)
        points.append({
            "date": day,
            "settled_positions": count,
            "day_pnl": float(daily_pnl),
            "running_pnl": float(running),
            "moving_average": float(round(sum(window) / PNL_AVERAGE_DAYS, 6))
            if len(window) == PNL_AVERAGE_DAYS else None,
        })
    return {
        "points": points,
        "settled_positions": sum(point["settled_positions"] for point in points),
        "pending_positions": pending,
        "current_pnl": float(running),
    }


def matchweek_record(weeks, official):
    history = []
    for _, row in sorted(weeks.items(), reverse=True):
        basis = row.get("basis")
        if basis is None:
            if row["markets"]["one_x_two"]["label"] == "1X2 promoted calls":
                basis = "selective_calls"
            elif row.get("counts_toward_promotion_gate"):
                basis = "official_archive"
            else:
                basis = "full_slate"
        history.append({
            "matchweek": row["matchweek"],
            "fixtures": row["fixtures"],
            "settled": row["settled"],
            "markets": {
                key: {
                    "label": row["markets"][key]["label"],
                    **accuracy(row["markets"][key]["hits"], row["markets"][key]["settled"]),
                }
                for key in LEDGER_MARKETS
            },
            "basis": basis,
            "model_directions": row.get("model_directions"),
        })
    selective = [week for week in history if week["basis"] == "selective_calls"]
    return history, {
        "from_matchweek": min((week["matchweek"] for week in selective), default=None),
        "markets": {
            key: accuracy(
                sum(week["markets"][key]["hits"] for week in selective),
                sum(week["markets"][key]["settled"] for week in selective),
            )
            for key in LEDGER_MARKETS
        },
        "official_archive_1x2": accuracy(official["hits"], official["matches_logged"]),
    }


def build_dashboard(root, legacy):
    artifacts = root / "artifacts"
    audit, audit_metrics = load_public_audit(root)
    slates = fixture_slates(artifacts, audit)
    displayed_replay_finals = {
        slate["round"]: sum(1 for row in slate["fixtures"]
                            if row.get("audit", {}).get("replay")
                            and row["audit"].get("official_result"))
        for slate in slates
    }
    audit_metrics["replays"] = [
        {**week, "displayed_official_finals": displayed_replay_finals.get(week["round"], 0)}
        for week in audit_metrics["replays"]
    ]
    # Keep all earlier published hit-rate records, including their original denominators.
    weeks = {row["matchweek"]: row for row in legacy["ledger"]["matchweeks"]}
    for slate in slates:
        settled = [row for row in slate["fixtures"] if row["score"] is not None]
        sides = [row for row in settled if row["side_call"] != "pass"]
        totals = [row for row in settled if row["total_call"] != "pass"]
        week = weeks.setdefault(slate["round"], {
            "matchweek": slate["round"],
            "settled": slate["settled"],
            "fixtures": len(slate["fixtures"]),
            "basis": "selective_calls",
            "markets": {
                "one_x_two": {"label": "1X2 calls", "settled": len(sides),
                              "hits": sum(row["side_call"] == row["actual_side"] for row in sides)},
                "over_under_2_5": {"label": "O/U 2.5 calls", "settled": len(totals),
                                   "hits": sum((row["total_call"] == "over_2_5") == row["actual_over"]
                                               for row in totals)},
            },
        })
        weeks[slate["round"]] = {
            **week,
            "model_directions": {
                "side": slate["leader_hits"], "total": slate["total_direction_hits"],
            } if slate["settled"] else None,
        }
    matchweeks, record = matchweek_record(weeks, legacy["ledger"])
    captures = [
        read_json(path) for path in (artifacts / "ucl_research").glob("*/scoreboard.json")
    ]
    reviews = [
        read_json(path) for path in (root / "reports").glob("ucl-matchday-*-review.json")
    ]
    review = max(reviews, key=lambda row: (int(row["matchday"]), row["as_of"]))
    scored = max(
        (row for row in reviews if row.get("forecast_settlement")),
        key=lambda row: int(row["matchday"]),
        default=review,
    )
    captures.append({
        "matchday": review["matchday"],
        "captured_at_utc": review["generated_at_utc"],
        "source_url": "https://www.fotmob.com/leagues/42/matches/champions-league",
        "fixtures": [
            {
                **{key: row[key] for key in ("match_id", "home_team", "away_team", "kickoff_utc")},
                "score": f"{row['score']['home']}–{row['score']['away']}"
                if row["status"] == "completed" else None,
                "status": "final" if row["status"] == "completed" else "scheduled",
            }
            for row in review["matches"]
        ],
    })
    scoreboard = max(captures, key=lambda row: (
        int(row["matchday"]), sum(item["status"] == "final" for item in row["fixtures"]),
        timestamp(row["captured_at_utc"]),
    ))
    forecasts = {
        "premier_league": premier_forecast_archive(root, slates),
        "ucl": ucl_forecast_archive(root, reviews, captures),
    }
    fixture_competitions = {
        int(row["match_id"]): competition
        for competition, rounds in forecasts.items() for slate in rounds for row in slate["fixtures"]
    }
    rollup = max((artifacts / "paper_performance").glob("*/bankroll.json"), default=None)
    simulation = read_json(rollup)["simulation"] if rollup else None
    positions = paper_book(artifacts, legacy["paper_portfolio"], fixture_competitions)
    return {
        "premier_league": slates[:2],
        "matchweeks": matchweeks,
        "forecast_record": record,
        "overall_forecast_record": overall_forecast_record(forecasts),
        "forecasts": forecasts,
        "premier_league_audit": audit_metrics,
        "paper": {
            "positions": positions,
            "standardized_bankroll": simulation["ending_bankroll"] if simulation else None,
            "pnl": {
                "moving_average_days": PNL_AVERAGE_DAYS,
                "official": pnl_history(positions, "official_gross_pnl_units"),
                "simulation": {
                    **pnl_history(
                        simulation["positions"] + simulation.get("pending", []),
                        "gross_pnl_units",
                    ),
                    "starting_bankroll": simulation["starting_bankroll"],
                    "ending_bankroll": simulation["ending_bankroll"],
                } if simulation else None,
            },
        },
        "ucl": {
            **scoreboard,
            "last_forecast_review": {
                "matchday": scored["matchday"],
                "settlement": scored.get("forecast_settlement"),
            },
        },
    }
