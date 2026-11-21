"""Capture identical and rerendered requests under each checkpoint, then compare them."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from honing.backends.griddly.harness import load_harness, parse_harness
from honing.backends.griddly.match import history_entry
from honing.backends.griddly.model import DecisionClient, make_request, validate_reply
from honing.backends.griddly.scenarios import GriddlyScenario
from integrations.griddly.engine import canonical
from integrations.griddly.exp0.v0.audit_set import read_json, trace_rows
from integrations.griddly.exp0.v0.diagnosis_inputs import traces
from integrations.griddly.exp0.v0.episode import model_identity

SHARED_PROBE_REV = "a151596a329bc8c8f76e14de470614bd3b28d165"
FIRST_DECISIONS = 4


def shared_probe() -> ModuleType:
    """Load the pinned #170 implementation from the upstream Git object."""
    source = subprocess.check_output(["git", "show", f"{SHARED_PROBE_REV}:honing/harness/probe.py"])
    module = ModuleType("_griddly_exp0_upstream_probe")
    sys.modules[module.__name__] = module
    exec(compile(source, f"{SHARED_PROBE_REV}:honing/harness/probe.py", "exec"), module.__dict__)
    return module


def requests(run: Path) -> list[dict[str, Any]]:
    manifest = read_json(run / "manifest.json")
    scenario = GriddlyScenario(**manifest["scenario"])
    harness = parse_harness(load_harness(run / "harness"))
    reset, *rows = trace_rows(run)
    before = reset["reset"]
    history: list[dict[str, Any]] = []
    result = []
    for row in rows:
        if not row["forced"]:
            result.append(
                {
                    "native_tick": before["step"],
                    "logged": row["request"],
                    "rerendered": make_request(before, scenario, harness, history),
                }
            )
            if len(result) == FIRST_DECISIONS:
                break
        before = row["frame"]
        history.append(history_entry(row["executed"], before))
    if not result:
        raise ValueError("episode has no candidate model decision")
    return result


def capture(root: Path, index: list[dict[str, Any]], endpoint: str, checksum: str, out: Path) -> None:
    client = DecisionClient(endpoint)
    model = model_identity(client, checksum)
    with out.open("x", encoding="utf-8") as stream:
        for row in index:
            decisions = requests(root / row["run"])
            for choice in decisions:
                reply = client.decide(choice["logged"])
                choice["logged_reply"] = reply
                choice["rerendered_reply"] = (
                    reply if choice["logged"] == choice["rerendered"] else client.decide(choice["rerendered"])
                )
            stream.write(
                canonical({"episode_id": row["episode_id"], "checkpoint": checksum, "rows": decisions}) + "\n"
            )
            stream.flush()
    if model_identity(client, checksum) != model:
        raise ValueError("checkpoint identity changed while probing")


def read_capture(path: Path, index: list[dict[str, Any]], checksum: str) -> dict[str, Any]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    ids = {row["episode_id"] for row in index}
    captured = {row["episode_id"]: row["rows"] for row in rows}
    if len(rows) != len(index) or set(captured) != ids or any(row["checkpoint"] != checksum for row in rows):
        raise ValueError("capture must cover the expected IDs and checkpoint")
    return captured


def compare(root: Path, index: list[dict[str, Any]], reference_capture: Path, other_capture: Path, out: Path) -> None:
    plan = read_json(root / "collection.json")
    reference_sha, other_sha = plan["clean_weights_sha256"], plan["alternate_weights_sha256"]
    reference = read_capture(reference_capture, index, reference_sha)
    other = read_capture(other_capture, index, other_sha)
    identity_report = shared_probe().identity_report
    out.mkdir(parents=True, exist_ok=False)
    with (
        (out / "identity.jsonl").open("x", encoding="utf-8") as audit,
        (out / "probe-inputs.jsonl").open("x", encoding="utf-8") as stream,
    ):
        for row in index:
            episode_id = row["episode_id"]
            run = root / row["run"]
            expected = requests(run)
            actual_sha = read_json(run / "manifest.json")["weights_sha256"]
            original = []
            summary = []
            for req, ref, alt in zip(expected, reference[episode_id], other[episode_id], strict=True):
                if any(ref[key] != value or alt[key] != value for key, value in req.items()):
                    raise ValueError(f"recorded probe request differs for {episode_id}")
                same_ref = validate_reply(req["logged"], ref["logged_reply"])
                same_alt = validate_reply(req["logged"], alt["logged_reply"])
                rendered_ref = validate_reply(req["rerendered"], ref["rerendered_reply"])
                rendered_alt = validate_reply(req["rerendered"], alt["rerendered_reply"])
                original.append({"action": same_ref if actual_sha == reference_sha else same_alt})
                summary.append(
                    {
                        "native_tick": req["native_tick"],
                        "same_request_reference_checkpoint": same_ref,
                        "same_request_alternate_checkpoint": same_alt,
                        "standard_rerender_request_changed": req["logged"] != req["rerendered"],
                        "standard_rerender_reference_checkpoint": rendered_ref,
                        "standard_rerender_alternate_checkpoint": rendered_alt,
                    }
                )
            report = identity_report(traces(run, episode_id)[:FIRST_DECISIONS], original, tolerance=0.01, tie=0.01)
            audit.write(
                canonical({"episode_id": episode_id, "shared_revision": SHARED_PROBE_REV, **report.to_json()}) + "\n"
            )
            if not report.ok:
                raise ValueError(f"same request and checkpoint identity failed for {episode_id}")
            stream.write(canonical({"episode_id": episode_id, "text": canonical(summary)}) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("index", type=Path)
    parser.add_argument("out", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    capture_args = commands.add_parser("capture")
    capture_args.add_argument("--endpoint", required=True)
    capture_args.add_argument("--checkpoint-role", choices=("clean", "alternate"), required=True)
    compare_args = commands.add_parser("compare")
    compare_args.add_argument("--reference-capture", required=True, type=Path)
    compare_args.add_argument("--alternate-capture", required=True, type=Path)
    args = parser.parse_args()
    index = json.loads(args.index.read_text(encoding="utf-8"))
    if args.command == "capture":
        plan = read_json(args.root / "collection.json")
        capture(args.root, index, args.endpoint, plan[f"{args.checkpoint_role}_weights_sha256"], args.out)
    else:
        compare(args.root, index, args.reference_capture, args.alternate_capture, args.out)


if __name__ == "__main__":
    main()
