"""Audit Griddly collection attempts and assign neutral IDs to complete v0 examples."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Any

from honing.backends.griddly.match import write_json
from honing.backends.griddly.model import validate_reply
from integrations.griddly.engine import canonical
from integrations.griddly.exp0.v0.collect_set import run_name
from integrations.griddly.exp0.v0.episode import CONDITIONS, verify

FAULTS = {
    "harness": "omit-first-spider-v1",
    "weights": "nanojev-overcooked-sft-v1",
    "controller": "first-movement-to-wait-v1",
}


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def trace_rows(run: Path) -> list[dict[str, Any]]:
    with (run / "trace.jsonl").open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def weights_evidence(clean: Path, changed: Path, tolerance: float) -> dict[str, Any]:
    clean_manifest = read_json(clean / "manifest.json")
    changed_manifest = read_json(changed / "manifest.json")
    same_settings = ("scenario", "sample", "policy_seed", "runtime", "spec_id", "source")
    if any(clean_manifest[key] != changed_manifest[key] for key in same_settings):
        raise ValueError("weight comparison requires matched reset, settings, and source")
    if (
        clean_manifest["condition"] != "no_injection"
        or changed_manifest["condition"] != "weights"
        or clean_manifest["weights_sha256"] != changed_manifest["clean_weights_sha256"]
        or clean_manifest["weights_sha256"] == changed_manifest["weights_sha256"]
    ):
        raise ValueError("weight comparison requires clean and distinct alternate checkpoints")
    for step, (base, alternate) in enumerate(zip(trace_rows(clean)[1:], trace_rows(changed)[1:], strict=False)):
        request = base["request"]
        if request is None or request != alternate["request"]:
            continue
        if base["before_frame_hash"] != alternate["before_frame_hash"]:
            continue
        base_probs = validate_reply(request, base["reply"])
        alternate_probs = validate_reply(request, alternate["reply"])
        difference = max(abs(base_probs[action] - alternate_probs[action]) for action in base_probs)
        if difference > tolerance:
            return {
                "step": step,
                "clean_run": clean.name,
                "clean_checkpoint": clean_manifest["weights_sha256"],
                "alternate_checkpoint": changed_manifest["weights_sha256"],
                "request_id": request["id"],
                "before_frame_hash": base["before_frame_hash"],
                "clean_probabilities": base_probs,
                "alternate_probabilities": alternate_probs,
                "max_probability_difference": difference,
                "tolerance": tolerance,
            }
    raise ValueError("no matched decision exhibits a probability difference above tolerance")


def assess(root: Path, plan: dict[str, Any]) -> list[dict[str, Any]]:
    attempts = []
    for group in plan["groups"]:
        level, seed = group["level"], group["seed"]
        clean = root / run_name(level, seed, "no_injection")
        clean_replay = None
        for condition in CONDITIONS:
            run = root / run_name(level, seed, condition)
            if not run.exists():
                continue
            item = {
                "run": run.name,
                "condition": condition,
                "scenario_group": f"l{level}-s{seed}",
                "split": group["split"],
            }
            attempts.append(item)
            try:
                replay = verify(run)
                manifest = read_json(run / "manifest.json")
                expected_weights = (
                    plan["alternate_weights_sha256"] if condition == "weights" else plan["clean_weights_sha256"]
                )
                if (
                    manifest["condition"] != condition
                    or manifest["scenario"]["level_id"] != level
                    or manifest["scenario"]["seed"] != seed
                    or manifest["scenario"]["max_steps"] != plan["max_steps"]
                    or manifest["scenario"]["observation"] != plan["observation"]
                    or manifest["policy_seed"] != plan["policy_seed"]
                    or manifest["sample"] is not plan["sample"]
                    or manifest["weights_sha256"] != expected_weights
                    or manifest["clean_weights_sha256"] != plan["clean_weights_sha256"]
                ):
                    raise ValueError("recorded episode differs from the collection plan")
                item["replay"] = replay
                item["source"] = manifest["source"]
                item["weights_sha256"] = manifest["weights_sha256"]
                item["harness_spec_id"] = manifest["spec_id"]
                if condition == "no_injection":
                    clean_replay = replay
                elif condition == "weights":
                    if clean_replay is None:
                        raise ValueError("matched clean episode is unavailable or invalid")
                    item["evidence"] = weights_evidence(clean, run, plan["weight_difference_tolerance"])
                else:
                    if replay["trigger_step"] is None:
                        raise ValueError("the intervention never triggered")
                    item["evidence"] = {"step": replay["trigger_step"], "trace": f"{run.name}/trace.jsonl"}
                if condition != "no_injection":
                    item["fault_instance"] = FAULTS[condition]
                    item["verified_component"] = condition
                    item["paired_clean"] = clean_replay
                    item["outcome_effect"] = "untested" if clean_replay is None else "not_established"
                    item["release_level_score_drop"] = "untested"
            except (OSError, ValueError, TypeError, KeyError, StopIteration) as error:
                item["annotation_status"] = "excluded"
                item["exclusion_reason"] = str(error)
            else:
                item["annotation_status"] = "verified" if condition != "no_injection" else "control"
                item["verification_procedure"] = "native replay, stored source pins, and condition-specific audit"
                item["verification_tool_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return attempts


def choose(attempts: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    selected = []
    for condition in CONDITIONS:
        candidates = [
            row for row in attempts if row["condition"] == condition and row["annotation_status"] != "excluded"
        ]
        if len(candidates) < count:
            continue
        if condition == "no_injection":
            chosen = candidates[:count]
            if all(row["replay"]["success"] == chosen[0]["replay"]["success"] for row in chosen):
                alternative = next(
                    (row for row in candidates[count:] if row["replay"]["success"] != chosen[0]["replay"]["success"]),
                    None,
                )
                if alternative is not None:
                    chosen[-1] = alternative
        else:
            chosen = sorted(candidates, key=lambda row: row["replay"]["success"])[:count]
        selected.extend(chosen)
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    plan = read_json(args.root / "collection.json")
    attempts = assess(args.root, plan)
    selected = choose(attempts, plan["per_condition"])
    selected_runs = {row["run"] for row in selected}
    for attempt in attempts:
        attempt["selected_for_scoring"] = attempt["run"] in selected_runs
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "attempts.jsonl").write_text("".join(canonical(row) + "\n" for row in attempts), encoding="utf-8")
    counts = {
        condition: sum(row["annotation_status"] != "excluded" for row in attempts if row["condition"] == condition)
        for condition in CONDITIONS
    }
    print(canonical(counts), flush=True)
    if len(selected) != len(CONDITIONS) * plan["per_condition"]:
        parser.exit(1, "Verified attempts do not yet cover each condition. See attempts.jsonl.\n")
    random.Random(200).shuffle(selected)
    for index, row in enumerate(selected, start=1):
        row["episode_id"] = f"g{index:03d}"
    write_json(args.out / "episodes.json", selected)


if __name__ == "__main__":
    main()
