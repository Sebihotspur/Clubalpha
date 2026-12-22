"""Research restriction propagates through transforms and blocks operational use.

Ordinary historical shadow forecasts are not restricted; only explicit
research-only status/flags are. No inference, threshold, or sizing changes.
"""
from pathlib import Path
import hashlib
import json
import re


RESEARCH_MARKER = "research_only_form_refresh"
LEGACY_DIAGNOSTIC_STATUS = "research_only_not_in_pl_or_ucl_ledger"
DECISION_VERSION = "clubalpha_matchweek_decisions_v1"
DECISION_PROVENANCE_VERSION = "clubalpha_decision_provenance_v2"
PRIMARY_ROLES = {"baseline", "contextual", "prematch_load", "calibration", "calibration_config", "decision_config"}
BASELINE_INPUTS = {"fixtures", "club_form", "projected_xi_alpha", "historical_fixtures", "scored_history",
                   "component_scales", "goal_model", "prediction_config", "fixture_config", "historical_config"}
CONTEXT_INPUTS = {"baseline_predictions", "style_matchup", "contextual_config"}
# Byte-pinned compatibility for the eight published historical controls at
# review head b615caa. None is grandfathered by date, version or path alone.
FROZEN_LEGACY_DECISIONS = {
    "2026-10-26-mw9-provisional": "9525ce217119a99746f68f276a9c0d1b8f40fabcbda2fde6def29ddb818c3297",
    "2026-11-02-mw10-provisional": "0e30d8c529780c069b8fab7d99171d5d6ea961efac07cd51d1a058d32876683b",
    "2026-11-09-mw11-provisional": "ec29c8347d48df242d2dac6462046ad78be7ff0008704607a58413c501858d6f",
    "2026-11-23-mw12-provisional": "a889ff34b42f5a79a0bbc51338e182044b77b2ebb1589a54128f34bbf2eee850",
    "2026-11-29-mw13-prekickoff": "b3190aa00a0b4b86dbaf9d1572f7aaf9eb6f3175411a260b446acc73e30b9d48",
    "2026-12-04-mw14-prekickoff": "9cf0e74d83bab5ba5d766c3c04830a5b0d23f3b7d8e3afb0c770a253ff089546",
    "2026-12-10-mw15-prekickoff": "05932b540e3e195c40ba3a3738871263f7d232bfa57a311f316c324cf53bb807",
    "2026-12-16-mw16-provisional": "d40285b287e0de4d9bec39223a0b90fa2bf2544cccbd898de45f37ee75c2a2f2",
}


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
    # packet is read later. Missing or malformed receipts are separately
    # rejected by the operational check below.
    if path.name == "decisions.json" and isinstance(payload, dict):
        root = next((p.parent for p in path.resolve().parents if p.name == "artifacts"), None)
        if root is not None:
            provenance = payload.get("provenance")
            for key in provenance if isinstance(provenance, dict) else {}:
                relative = Path(key)
                if relative.is_absolute() or ".." in relative.parts or relative.name != "predictions.jsonl":
                    continue
                if relative.parts[:2] not in (("artifacts", "current_matchweek"), ("artifacts", "contextual_interaction")):
                    continue
                source = root / relative
                if source.resolve() == source and source.is_file():
                    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
                    if artifact_has_restriction(source, rows):
                        return True
    return False


def require_operational_artifact(path, payload, *, boundary):
    try:
        restricted = artifact_has_restriction(path, payload)
    except (OSError, UnicodeError, json.JSONDecodeError):
        _fail(boundary, f"unreadable_or_invalid_adjacent_or_linked_receipt:{path}")
    if restricted:
        raise ValueError(f"research_only_forecast_rejected: {boundary}: {path}")
    if Path(path).name == "decisions.json" or isinstance(payload, dict) and payload.get("version") == DECISION_VERSION:
        verify_decision_packet(Path(path), payload, boundary=boundary)
    return payload


def _fail(boundary, reason):
    raise ValueError(f"forecast_provenance_rejected: {boundary}: {reason}")


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _valid_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _path(root, name, boundary):
    if not isinstance(name, str) or not name:
        _fail(boundary, "malformed_source_path")
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or relative.as_posix() != name:
        _fail(boundary, f"noncanonical_source_path:{name}")
    path = root / relative
    if path.resolve() != path:
        _fail(boundary, f"symlink_or_escaped_source:{name}")
    return path


def _role(name):
    parts = Path(name).parts
    if len(parts) == 4 and parts[0] == "artifacts" and parts[-1] == "predictions.jsonl":
        return {"current_matchweek": "baseline", "contextual_interaction": "contextual"}.get(parts[1])
    if len(parts) in (3, 4) and parts[:2] == ("artifacts", "prematch_load") and name.endswith(".json"):
        return "prematch_load"
    if len(parts) == 4 and parts[:2] == ("artifacts", "fixture_calibration") and parts[-1] == "calibration.json":
        return "calibration"
    return {"config/fixture-calibration-v1.json": "calibration_config", "config/decision-policy-v1.json": "decision_config"}.get(name)


def _read(root, name, boundary, expected=None):
    path = _path(root, name, boundary)
    if not path.is_file():
        _fail(boundary, f"source_missing:{name}")
    raw = path.read_bytes()
    digest = _digest(raw)
    if expected is not None and (not _valid_sha(expected) or expected != digest):
        _fail(boundary, f"source_sha256_mismatch_or_malformed:{name}")
    try:
        if path.suffix == ".jsonl":
            data = [json.loads(line) for line in raw.decode().splitlines() if line.strip()]
            if not data or any(not isinstance(row, dict) for row in data):
                _fail(boundary, f"invalid_forecast_rows:{name}")
        else:
            data = json.loads(raw)
            if not isinstance(data, dict):
                _fail(boundary, f"invalid_source_document:{name}")
    except (UnicodeError, json.JSONDecodeError):
        _fail(boundary, f"invalid_source_json:{name}")
    require_operational(data, boundary=f"{boundary}: {name}")
    if path.name == "predictions.jsonl":
        try:
            restricted = artifact_has_restriction(path, data)
        except (OSError, UnicodeError, json.JSONDecodeError):
            _fail(boundary, f"unreadable_or_invalid_adjacent_receipt:{name}")
        if restricted:
            raise ValueError(f"research_only_forecast_rejected: {boundary}: {name}")
    return data, digest


def _validate_primary_roles(root, roles, hashes, boundary):
    if not isinstance(roles, dict) or set(roles) != PRIMARY_ROLES:
        _fail(boundary, "missing_or_duplicate_required_primary_roles")
    if not isinstance(hashes, dict) or any(not _valid_sha(v) for v in hashes.values()):
        _fail(boundary, "missing_or_malformed_sha256_receipt")
    for role, name in roles.items():
        if not isinstance(name, str) or _role(name) != role or name not in hashes:
            _fail(boundary, f"wrong_or_missing_source_role:{role}")
    if set(hashes) != set(roles.values()):
        _fail(boundary, "unexpected_or_duplicate_primary_receipts")
    return {role: _read(root, name, boundary, hashes[name])[0] for role, name in roles.items()}


def _forecast_receipts(root, roles, hashes, boundary, *, new_format):
    """Bind each forecast's bytes, report, manifest and linked form receipt."""
    result = {}
    manifests = {}
    for role in ("baseline", "contextual"):
        name = roles[role]
        parent = Path(name).parent
        mname, rname = (str(parent / x) for x in ("manifest.json", "report.json"))
        manifest, mdigest = _read(root, mname, boundary)
        report, rdigest = _read(root, rname, boundary)
        outputs = manifest.get("outputs")
        if not isinstance(outputs, dict) or outputs.get("predictions") != hashes[name] or outputs.get("report") != rdigest:
            _fail(boundary, f"forecast_manifest_output_mismatch:{role}")
        result[role + "_manifest"] = {"path": mname, "sha256": mdigest}
        result[role + "_report"] = {"path": rname, "sha256": rdigest}
        manifests[role] = manifest
        if new_format:
            expected_inputs = BASELINE_INPUTS if role == "baseline" else CONTEXT_INPUTS
            expected_version = "clubalpha_current_matchweek_manifest_v1" if role == "baseline" else "clubalpha_contextual_source_manifest_v2"
            links = manifest.get("inputs")
            if manifest.get("version") != expected_version or not isinstance(links, dict) or set(links) != expected_inputs:
                _fail(boundary, f"missing_or_malformed_forecast_input_receipts:{role}")
            for input_role, item in links.items():
                if not isinstance(item, dict) or not _valid_sha(item.get("sha256")):
                    _fail(boundary, f"malformed_forecast_input_receipt:{role}/{input_role}")
                # Verify the raw bytes locally without reading/cache-pulling
                # anything remotely or redistributing private source data.
                source = _path(root, item.get("path"), boundary)
                if not source.is_file() or _digest(source.read_bytes()) != item["sha256"]:
                    _fail(boundary, f"forecast_input_source_missing_or_hash_mismatch:{role}/{input_role}")
        if role == "contextual":
            linked = (manifest.get("inputs") or {}).get("baseline_predictions")
            report_link = (report.get("source_provenance") or {}).get("baseline")
            if (not isinstance(linked, dict) or linked.get("path") != roles["baseline"]
                    or linked.get("sha256") != hashes[roles["baseline"]]
                    or not isinstance(report_link, dict) or report_link.get("sha256") != linked["sha256"]):
                _fail(boundary, "contextual_baseline_receipt_mismatch")
            if new_format:
                for manifest_key, report_key in (("style_matchup", "style_snapshot"), ("contextual_config", "config")):
                    link = (report.get("source_provenance") or {}).get(report_key)
                    if not isinstance(link, dict) or link.get("sha256") != manifest["inputs"][manifest_key]["sha256"]:
                        _fail(boundary, f"contextual_report_input_receipt_mismatch:{manifest_key}")
    form = manifests["baseline"].get("form_refresh")
    if form is not None:
        if not isinstance(form, dict) or not _valid_sha(form.get("sha256")) or form.get("research_only") is not False:
            _fail(boundary, "missing_or_unverified_form_refresh_receipt")
        receipt, digest = _read(root, form.get("path"), boundary, form["sha256"])
        form_input = (manifests["baseline"].get("inputs") or {}).get("club_form") or {}
        if (receipt.get("research_only") is not False or receipt.get("complete") is not True
                or receipt.get("cutoff_utc") != form.get("cutoff_utc")
                or not _valid_sha(receipt.get("form_sha256")) or receipt["form_sha256"] != form_input.get("sha256")
                or (receipt.get("counts") or {}).get("blocking_issues") != 0
                or (receipt.get("counts") or {}).get("missing_eligible_finals") != 0):
            _fail(boundary, "incomplete_or_mismatched_form_refresh_receipt")
        # Reuse the existing clearance verifier; a hash is integrity, not
        # permission. Today it rejects the FPL Core version and unknown new
        # versions. A future lawful adapter needs its own reviewed verifier.
        from clubalpha.club_form_refresh import verify_form_manifest, utc
        form_file = _path(root, form_input.get("path"), boundary)
        if not form_file.is_file() or _digest(form_file.read_bytes()) != receipt["form_sha256"]:
            _fail(boundary, "club_form_source_missing_or_hash_mismatch")
        try:
            verify_form_manifest(form_file, receipt, utc(form["cutoff_utc"]), research_only=False)
        except (ValueError, KeyError, TypeError) as exc:
            _fail(boundary, f"form_source_clearance_or_receipt_rejected:{exc}")
        result["form_refresh_manifest"] = {"path": form["path"], "sha256": digest}
    return result, manifests


def build_decision_provenance(root, primary_paths, *, boundary="decision writer"):
    """Generate new-format receipts from the exact primary bytes read for inference."""
    root = Path(root).resolve()
    roles = {}
    hashes = {}
    for role, source in primary_paths.items():
        path = Path(source).absolute()
        if path.resolve() != path or not path.is_relative_to(root):
            _fail(boundary, f"source_outside_canonical_archive:{role}")
        name = str(path.relative_to(root))
        _path(root, name, boundary)
        if not path.is_file():
            _fail(boundary, f"source_missing:{name}")
        roles[role] = name
        hashes[name] = _digest(path.read_bytes())
    inputs = _validate_primary_roles(root, roles, hashes, boundary)
    receipts, _ = _forecast_receipts(root, roles, hashes, boundary, new_format=True)
    if "form_refresh_manifest" not in receipts:
        _fail(boundary, "missing_required_form_refresh_receipt")
    return {"decision_provenance_version": DECISION_PROVENANCE_VERSION, "provenance_roles": roles,
            "provenance": hashes, "forecast_receipts": receipts}, inputs


def verify_decision_packet(path, payload, *, boundary):
    """Verify persisted decision provenance before publication or market use."""
    path = Path(path).absolute()
    root = next((p.parent for p in path.parents if p.name == "artifacts"), None)
    if root is None or path.resolve() != path or not path.is_file():
        _fail(boundary, "decision_packet_outside_verified_archive")
    relative = path.relative_to(root)
    if len(relative.parts) != 4 or relative.parts[:2] != ("artifacts", "matchweek_research") or relative.name != "decisions.json":
        _fail(boundary, "decision_packet_outside_verified_archive")
    raw = path.read_bytes()
    if not isinstance(payload, dict) or json.loads(raw) != payload or payload.get("version") != DECISION_VERSION:
        _fail(boundary, "decision_packet_schema_or_bytes_mismatch")
    hashes = payload.get("provenance")
    version = payload.get("decision_provenance_version")
    legacy = version is None and FROZEN_LEGACY_DECISIONS.get(relative.parts[2]) == _digest(raw)
    if legacy:
        if not isinstance(hashes, dict):
            _fail(boundary, "missing_legacy_provenance")
        roles = {}
        for name in hashes:
            role = _role(name)
            if not role or role in roles:
                _fail(boundary, "legacy_source_role_mismatch")
            roles[role] = name
    elif version == DECISION_PROVENANCE_VERSION:
        roles = payload.get("provenance_roles")
    else:
        _fail(boundary, "unapproved_legacy_or_missing_provenance_schema")
    inputs = _validate_primary_roles(root, roles, hashes, boundary)
    receipts, manifests = _forecast_receipts(root, roles, hashes, boundary, new_format=not legacy)
    if not legacy and "form_refresh_manifest" not in receipts:
        _fail(boundary, "missing_required_form_refresh_receipt")
    if not legacy and payload.get("forecast_receipts") != receipts:
        _fail(boundary, "missing_or_mismatched_forecast_receipts")
    historical_decision = manifests["contextual"]["outputs"].get("decision_packet")
    if historical_decision is not None and historical_decision != {"path": str(relative), "sha256": _digest(raw)}:
        _fail(boundary, "contextual_decision_packet_mismatch")
    # The linked bytes must describe the actual packet's fixtures, not
    # unrelated predictions whose digest happens to verify.
    try:
        def identity(row):
            return (int(row["match_id"]), row["home_team"], row["away_team"], row["kickoff_utc"])

        fixtures = [identity(r) for r in payload["fixtures"]]
        baseline = [identity(r["fixture"]) for r in inputs["baseline"]]
        contextual = [identity(r["fixture"]) for r in inputs["contextual"]]
        if len(fixtures) != 10 or len({row[0] for row in fixtures}) != 10 or sorted(fixtures) != sorted(baseline) or sorted(fixtures) != sorted(contextual):
            _fail(boundary, "decision_forecast_fixture_identity_mismatch")
    except (KeyError, TypeError, ValueError) as exc:
        if str(exc).startswith("forecast_provenance_rejected:"):
            raise
        _fail(boundary, "decision_forecast_fixture_schema_mismatch")
