"""Data-only normalized parameter declarations and static edit plans.

A declaration is explicitly operator-provided, not discovered from a plug-in.
Its exact SHA and selected-package inventory SHA bind a proposed change list.
This adapter neither authorizes nor executes any parameter, project or host
operation. It rejects unknown IDs, stale declarations, unsupported values and
read-only parameters; no implicit clamp, float rounding, automation or opaque
state transfer. VST3/AU ABI discovery and processing remain unimplemented.
"""
import argparse
import hashlib
import json
import math
import re
import sys

SCHEMA = "cut-studio.audio-parameter-declaration.v1"
PLAN = "cut-studio.audio-parameter-plan.v1"
FIXTURE = "cut-studio.app-owned-gain-state-preview.v1"
SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_PARAMETERS = 128
MAX_EDITS = 32
MAX_DISCRETE_STEPS = 1024
NORMALIZED_TICKS = 1000000
MAX_PARAMETER_ID = 0xffffffff
MAX_INPUT = 64 * 1024
ERROR = "AUDIO_PARAMETER_CONTRACT_INVALID"


def need(ok, error=ERROR):
    if not ok:
        raise ValueError(error)


def fields(value, expected):
    need(type(value) is dict and set(value) == set(expected))


def int_range(value, lo, hi):
    need(type(value) is int and lo <= value <= hi)
    return value


def digest_string(value):
    need(type(value) is str and SHA.fullmatch(value) is not None)
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _unique(pairs):
    out = {}
    for key, value in pairs:
        need(key not in out)
        out[key] = value
    return out


def read_input(raw):
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_INPUT)
    def invalid_constant(_):
        raise ValueError(ERROR)
    return json.loads(raw, object_pairs_hook=_unique, parse_constant=invalid_constant)


def validate_declaration(doc, expected_inventory_sha):
    """Canonicalize a bounded proposed declaration; never inspect package bytes."""
    expected_inventory_sha = digest_string(expected_inventory_sha)
    fields(doc, ("schema", "format", "addressScope", "inventorySHA256", "parameters"))
    need(doc["schema"] == SCHEMA and type(doc["format"]) is str and doc["format"] in ("au", "vst3")
         and doc["addressScope"] == "global-only")
    need(digest_string(doc["inventorySHA256"]) == expected_inventory_sha,
         "AUDIO_PARAMETER_INVENTORY_MISMATCH")
    rows = doc["parameters"]
    need(type(rows) is list and 1 <= len(rows) <= MAX_PARAMETERS)
    seen = set()
    result = []
    for row in rows:
        fields(row, ("id", "discreteSteps", "defaultIndex", "readOnly", "automatable"))
        pid = int_range(row["id"], 0, MAX_PARAMETER_ID)
        need(pid not in seen)
        seen.add(pid)
        steps = int_range(row["discreteSteps"], 0, MAX_DISCRETE_STEPS)
        # A zero step count is continuous but this data-only v1 admits only
        # explicit millionth-grid values. For discrete declarations, the
        # inclusive indexes 0..steps cover exactly steps+1 legal positions.
        int_range(row["defaultIndex"], 0, steps or NORMALIZED_TICKS)
        need(type(row["readOnly"]) is bool and type(row["automatable"]) is bool)
        need(not (row["readOnly"] and row["automatable"]))
        result.append(dict(row))
    return {"schema": SCHEMA, "format": doc["format"], "addressScope": "global-only", "inventorySHA256": expected_inventory_sha,
            "parameters": sorted(result, key=lambda item: item["id"])}


def prepare(doc, expected_inventory_sha):
    declaration = validate_declaration(doc, expected_inventory_sha)
    rows = declaration["parameters"]
    return {"schema": SCHEMA, "declarationSHA256": sha(declaration), "format": declaration["format"],
            "parameterCount": len(rows), "writableCount": sum(not r["readOnly"] for r in rows),
            "discreteParameterCount": sum(r["discreteSteps"] > 0 for r in rows),
            "operatorDeclarationOnly": True, "inventoryDigestRechecked": False,
            "hostDiscoveryVerified": False, "workerExecuted": False, "projectWritten": False}


def normalized_ratio(value, denominator):
    divisor = math.gcd(value, denominator)
    return (value // divisor, denominator // divisor)


def plan(doc, expected_inventory_sha, expected_declaration_sha, edits):
    declaration = validate_declaration(doc, expected_inventory_sha)
    declared_sha = sha(declaration)
    need(digest_string(expected_declaration_sha) == declared_sha, "AUDIO_PARAMETER_DECLARATION_MISMATCH")
    need(type(edits) is list and 1 <= len(edits) <= MAX_EDITS)
    selected = {p["id"]: p for p in declaration["parameters"]}
    seen = set()
    result = []
    for edit in edits:
        fields(edit, ("id", "valueIndex"))
        pid = int_range(edit["id"], 0, MAX_PARAMETER_ID)
        need(pid not in seen and pid in selected, "AUDIO_PARAMETER_ID_INVALID_OR_DUPLICATE")
        seen.add(pid)
        row = selected[pid]
        need(not row["readOnly"], "AUDIO_PARAMETER_READ_ONLY")
        base = row["discreteSteps"] or NORMALIZED_TICKS
        value = int_range(edit["valueIndex"], 0, base)
        numerator, denominator = normalized_ratio(value, base)
        result.append({"id": pid, "valueIndex": value, "normalizedNumerator": numerator,
                       "normalizedDenominator": denominator})
    content = {"schema": PLAN, "format": declaration["format"], "addressScope": "global-only", "inventorySHA256": expected_inventory_sha,
               "declarationSHA256": declared_sha, "changes": sorted(result, key=lambda item: item["id"])}
    return {**content, "planSHA256": sha(content), "operatorDeclarationOnly": True,
            "inventoryDigestRechecked": False, "grantsApproval": False, "hostDiscoveryVerified": False,
            "automationSupported": False, "workerExecuted": False, "projectWritten": False}


def fixture_gain_state_preview(step_index):
    """Only the authored test fixture's CSG1 state, not a generic VST3 parameter.

    Existing gain.c validates an eight-byte CSG1 state with ordinal 1..4 and
    applies ordinal * .25 to PCM. Existing production host always selects
    ordinal 2; only that fixed effect has an actual certified copy workflow.
    """
    index = int_range(step_index, 0, 3)
    ordinal = index + 1
    state = b"CSG1" + bytes((ordinal, 0, 0, 0))
    return {"schema": FIXTURE, "stepIndex": index, "stateHex": state.hex(),
            "linearGainNumerator": ordinal, "linearGainDenominator": 4,
            "matchesExistingFixedCopyState": ordinal == 2, "authoredFixtureOnly": True,
            "editControllerVerified": False, "automationSupported": False, "workerExecuted": False,
            "grantsApproval": False, "projectWritten": False}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    prep = modes.add_parser("prepare")
    prep.add_argument("expected_inventory_sha256")
    planner = modes.add_parser("plan")
    planner.add_argument("expected_inventory_sha256")
    planner.add_argument("expected_declaration_sha256")
    fixture = modes.add_parser("fixture-gain")
    fixture.add_argument("step_index", type=int)
    args = cli.parse_args(argv)
    try:
        if args.mode == "fixture-gain":
            result = fixture_gain_state_preview(args.step_index)
        else:
            raw = sys.stdin.buffer.read(MAX_INPUT + 1)
            data = read_input(raw)
            if args.mode == "prepare":
                result = prepare(data, args.expected_inventory_sha256)
            else:
                fields(data, ("declaration", "edits"))
                result = plan(data["declaration"], args.expected_inventory_sha256,
                              args.expected_declaration_sha256, data["edits"])
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError) as exc:
        # Return only a fixed error identifier, never operator data.
        safe = {ERROR, "AUDIO_PARAMETER_INVENTORY_MISMATCH", "AUDIO_PARAMETER_DECLARATION_MISMATCH",
                "AUDIO_PARAMETER_ID_INVALID_OR_DUPLICATE", "AUDIO_PARAMETER_READ_ONLY"}
        print(json.dumps({"state": "refused", "error": str(exc) if str(exc) in safe else ERROR,
                          "workerExecuted": False, "projectWritten": False}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
