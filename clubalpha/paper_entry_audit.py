"""Read-only paper audit. Never creates a position or changes model decisions."""
from datetime import datetime
from math import isclose


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")
    return parsed


def football_first_reason(gate, item):
    """Only football and executability decide what can be offered for approval."""
    checks = item["gates"]
    if not checks.get("football_call"):
        return "football_layer_pass"
    if gate["stage"] != "final" or not checks.get("final_refresh"):
        return "final_refresh_incomplete"
    if not checks.get("price_available") or not item.get("best_execution"):
        return "no_executable_price"
    if not checks.get("spread"):
        return "spread_above_gate"
    if not checks.get("top_ask_depth"):
        return "top_ask_depth_below_gate"
    return "model_cleared_for_approval"


def audit_flags(snapshot, gate=None, *, observed_at, football_first=False):
    """Compare a saved forecast snapshot with a contemporaneously observed gate."""
    captured = timestamp(snapshot["captured_at_utc"])
    observed = timestamp(observed_at)
    if captured > observed:
        raise ValueError("forecast capture is later than audit observation")
    gate_rows = {}
    if gate and str(gate.get("round")) == str(snapshot["round"]):
        for row in gate["fixtures"]:
            key = int(row["match_id"])
            if key in gate_rows:
                raise ValueError("duplicate fixture in gate")
            gate_rows[key] = row
    rows = []
    seen = set()
    for f in snapshot["fixtures"]:
        match_id = int(f["match_id"])
        if match_id in seen:
            raise ValueError("duplicate fixture in snapshot")
        seen.add(match_id)
        kickoff = timestamp(f["kickoff_utc"])
        frozen = timestamp(f["frozen_at"])
        for field, kind in (("side_call", "side"), ("total_call", "total")):
            outcome = f[field]
            if outcome == "pass":
                continue
            p = f["probabilities"][outcome] if kind == "side" else (
                f["over_probability"] if outcome == "over_2_5" else 1 - f["over_probability"]
            )
            g = gate_rows.get(match_id)
            result = {
                "match_id": match_id, "fixture": f"{f['home_team']} vs {f['away_team']}",
                "kickoff_utc": f["kickoff_utc"], "forecast_at_utc": f["frozen_at"],
                "market": "one_x_two" if kind == "side" else "over_under_2_5",
                "flag": outcome, "model_probability": p, "status": "unverified",
                "best_ask": None, "price_source": None, "price_captured_at_utc": None,
                "failed_checks": [], "reason": "gate_report_missing",
            }
            if not frozen <= captured < kickoff:
                result["reason"] = "forecast_not_verified_before_kickoff"
            elif gate is None:
                result["reason"] = "gate_report_missing"
            elif observed >= kickoff:
                result["reason"] = "gate_not_observed_before_kickoff"
            elif str(gate.get("round")) != str(snapshot["round"]):
                result["reason"] = "gate_round_mismatch"
            elif g:
                item = g.get(kind) or {}
                if (not g.get("decision_frozen_at_utc")
                        or timestamp(g["decision_frozen_at_utc"]) != frozen
                        or timestamp(g["kickoff_utc"]) != kickoff
                        or item.get("football_call") != outcome
                        or item.get("evaluated_outcome") != outcome
                        or not isclose(item.get("model_probability", -1), p, abs_tol=0.000001)):
                    result["reason"] = "gate_forecast_mismatch"
                else:
                    price = item.get("best_execution") or {}
                    price_time = item.get("price_captured_at_utc")
                    if price and (not price_time or not frozen <= timestamp(price_time) <= observed
                                  or not timestamp(price_time) < kickoff):
                        result["reason"] = "price_timestamp_unverified"
                    else:
                        reason = football_first_reason(gate, item) if football_first else item["reason"]
                        eligible = (
                            reason == "model_cleared_for_approval" if football_first else item["paper_eligible"]
                        )
                        result.update(
                            status="paper_eligible" if eligible else "pass",
                            reason=reason, best_ask=price.get("best_ask"),
                            price_source=price.get("source"), price_captured_at_utc=price_time,
                            quote_bid=price.get("best_bid"), quote_ask_notional=price.get("top_ask_notional"),
                            failed_checks=[key for key, ok in item["gates"].items() if not ok],
                        )
            rows.append(result)
    return {
        "schema_version": 1, "round": snapshot["round"],
        "forecast_captured_at_utc": snapshot["captured_at_utc"],
        "observed_at_utc": observed_at, "audit_only": True, "rows": rows,
        "summary": {key: sum(row["status"] == key for row in rows)
                    for key in ("paper_eligible", "pass", "unverified")},
    }
