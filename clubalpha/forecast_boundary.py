"""Research restriction propagates through transforms and blocks operational use.

Ordinary historical shadow forecasts are not restricted; only explicit
research-only status/flags are. No inference, threshold, or sizing changes.
"""
from pathlib import Path
import json


RESEARCH_MARKER = "research_only_form_refresh"
LEGACY_DIAGNOSTIC_STATUS = "research_only_not_in_pl_or_ucl_ledger"


def is_research_only(value):
    if isinstance(value, list):
        return any(is_research_only(item) for item in value)
    if not isinstance(value, dict):
        return False
    status = value.get("status")
    # Existing UCL review reports include an explicitly non-forecast PL
    # workload diagnostic. It is not a research forecast or an entry.
    legacy_diagnostic = status == LEGACY_DIAGNOSTIC_STATUS and not any(
        key in value for key in ("probabilities", "predicted_xg", "predictions", "calibrated_probabilities")
    )
    if (value.get("research_only") is True
            or isinstance(status, str) and not legacy_diagnostic and (status.startswith("research_only") or status.startswith("research_sensitivity_only"))
            or any(isinstance(flag, str) and flag.startswith("research_only")
                   for flag in (value.get("quality_flags") or []))):
        return True
    return any(is_research_only(item) for item in value.values())


def inherit_restriction(output, *inputs):
    """Mark transformed research outputs without changing legacy output bytes."""
    if any(is_research_only(value) for value in inputs):
        output["research_only"] = True
        output["status"] = RESEARCH_MARKER
        output["quality_flags"] = sorted(set((output.get("quality_flags") or []) + [RESEARCH_MARKER]))
    return output


def require_operational(value, *, boundary):
    if is_research_only(value):
        raise ValueError(f"research_only_forecast_rejected: {boundary}")
    return value


def artifact_has_restriction(path, payload):
    """Read adjacent provenance too: rows may have been compacted by a tool."""
    if is_research_only(payload):
        return True
    path = Path(path)
    if path.name in {"predictions.jsonl", "decisions.json"}:
        for name in ("manifest.json", "report.json", "refresh-manifest.json"):
            sidecar = path.with_name(name)
            if sidecar.is_file() and is_research_only(json.loads(sidecar.read_text(encoding="utf-8"))):
                return True
    # Check the saved decision-to-forecast link when a published decision
    # packet is read later. Historical external/unavailable paths are not
    # invented. Scope this read to the repository's forecast archive.
    if path.name == "decisions.json" and isinstance(payload, dict):
        root = next((p.parent for p in path.resolve().parents if p.name == "artifacts"), None)
        if root is not None:
            for key in payload.get("provenance", {}):
                relative = Path(key)
                if relative.is_absolute() or ".." in relative.parts or relative.name != "predictions.jsonl":
                    continue
                if relative.parts[:2] not in (("artifacts", "current_matchweek"), ("artifacts", "contextual_interaction")):
                    continue
                source = root / relative
                if source.is_file():
                    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
                    if artifact_has_restriction(source, rows):
                        return True
    return False


def require_operational_artifact(path, payload, *, boundary):
    if artifact_has_restriction(path, payload):
        raise ValueError(f"research_only_forecast_rejected: {boundary}: {path}")
    return payload
