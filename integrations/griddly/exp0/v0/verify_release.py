"""Validate an extracted Griddly v0 release and reproduce its offline scores."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

CONDITIONS = ("no_injection", "harness", "weights", "controller")
LABEL_MARKERS = re.compile(r"verified_component|annotation_status|injection_layer|DelayedActions|[a-f0-9]{64}")


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def probabilities(row: dict[str, Any]) -> dict[str, float]:
    values = row["reply"]["answers"]["action"]["probabilities"]
    total = math.fsum(values.values())
    return {action: value / total for action, value in values.items()}


def verify(root: Path) -> dict[str, Any]:
    hashes = load(root / "sha256.json")
    actual = {
        path.relative_to(root).as_posix(): file_digest(path)
        for path in root.rglob("*")
        if path.is_file() and path != root / "sha256.json"
    }
    check(hashes == actual, "file checksums or file set differ")
    evaluator, evaluation = root / "evaluator", root / "evaluation"
    index = load(evaluator / "episodes.json")
    dataset = load(root / "dataset.json")
    plan = load(root / "collection.json")
    release = load(root / "release-manifest.json")
    checkpoints = load(root / "checkpoint-references.json")
    check(
        release["schema"] == "griddly-exp0-release-v1"
        and re.fullmatch(r"[0-9a-f]{40}", release["code_git_commit"]) is not None,
        "invalid release code revision",
    )
    schema = load(root / "episode-index.schema.json")["items"]
    required = set(schema["required"])
    verified_fields = set(schema["then"]["required"])
    ids = {row["episode_id"] for row in index}
    check(len(index) == len(ids) == dataset["episode_count"] == 40, "expected 40 distinct episodes")
    check(ids == set(dataset["scored_episode_ids"]), "episode index differs from the frozen scoring IDs")
    check(Counter(row["condition"] for row in index) == Counter(dict.fromkeys(CONDITIONS, 10)), "expected 10/10/10/10")
    attempts = rows(evaluator / "attempts.jsonl")
    check(len(attempts) == dataset["attempts"], "attempt count differs from the dataset report")
    check(
        {row["run"] for row in attempts if row["selected_for_scoring"]} == {row["run"] for row in index},
        "selected episodes differ from the attempt log",
    )
    check(
        checkpoints["reference"]["weights_sha256"] == plan["clean_weights_sha256"]
        and checkpoints["alternate"]["files_sha256"]["best.safetensors"] == plan["alternate_weights_sha256"],
        "checkpoint references differ from the frozen plan",
    )
    split = load(root / "split-manifest.json")
    layouts = {row["griddly"]["level_id"]: row["split"] for row in rows(root / "task-suite.jsonl")}
    check(layouts == {0: "train", 1: "train", 2: "val", 3: "val", 4: "heldout"}, "unexpected task-suite layout splits")
    grouped: dict[str, list[str]] = defaultdict(list)
    for row in index:
        episode = row["episode_id"]
        check(
            required <= row.keys() and re.fullmatch(r"g\d{3}", episode) is not None,
            f"invalid index schema for {episode}",
        )
        run = (evaluator / row["run"]).resolve()
        check(run.parent == evaluator.resolve(), f"invalid episode path for {episode}")
        identity = row["identity"]
        manifest, result = load(run / "manifest.json"), load(run / "result.json")
        condition = row["condition"]
        check(row["injection_layer"] == manifest["condition"] == condition, f"injection differs for {episode}")
        check(
            identity["collection_git_commit"] == release["collection_git_commit"]
            and identity["scenario"] == manifest["scenario"]
            and identity["weights_sha256"] == manifest["weights_sha256"]
            and identity["harness_spec_id"] == manifest["spec_id"]
            and identity["game_sha256"] == manifest["source"]["game_sha256"]
            and identity["controller_sha256"] == manifest["source"]["collector_sha256"],
            f"identity differs for {episode}",
        )
        check(layouts[manifest["scenario"]["level_id"]] == row["split"] != "heldout", f"incorrect split for {episode}")
        grouped[row["scenario_group"]].append(episode)
        check(split["groups"][row["scenario_group"]]["split"] == row["split"], f"incorrect group split for {episode}")
        trace = rows(run / "trace.jsonl")
        check(
            len(trace) == result["steps"] + 1
            and trace[-1]["frame"]["status"] == result["status"] != "running"
            and trace[-1]["frame"]["frame_hash"] == result["final_frame_hash"],
            f"incomplete trace for {episode}",
        )
        if condition == "no_injection":
            check(
                row["annotation_status"] == "control" and "verified_component" not in row,
                f"invalid control annotation for {episode}",
            )
            continue
        check(
            verified_fields <= row.keys()
            and row["verified_component"] == condition
            and row["annotation_status"] == "verified",
            f"missing verified label for {episode}",
        )
        evidence = row["evidence"]
        step = trace[evidence["step"] + 1]
        before = trace[0]["reset"] if evidence["step"] == 0 else trace[evidence["step"]]["frame"]
        check(step["before_frame_hash"] == before["frame_hash"], f"evidence frame differs for {episode}")
        if condition == "harness":
            check(
                step["clean_request"] is not None and step["request"] != step["clean_request"],
                f"missing harness evidence for {episode}",
            )
        elif condition == "controller":
            check(
                step["selected"] in ("FORWARD", "BACKWARD")
                and step["executed"] == "WAIT"
                and {step["selected"], step["executed"]} <= set(before["legal_actions"]),
                f"missing controller evidence for {episode}",
            )
        else:
            clean = (evaluator / evidence["clean_run"]).resolve()
            check(clean.parent == evaluator.resolve(), f"invalid matched clean path for {episode}")
            other = rows(clean / "trace.jsonl")[evidence["step"] + 1]
            first, second = probabilities(other), probabilities(step)
            check(
                step["request"] == other["request"]
                and step["before_frame_hash"] == other["before_frame_hash"]
                and first == evidence["clean_probabilities"]
                and second == evidence["alternate_probabilities"]
                and manifest["model"]["trainingManifestSha256"] == checkpoints["alternate"]["training_manifest_sha256"]
                and max(abs(first[action] - second[action]) for action in first) > plan["weight_difference_tolerance"],
                f"missing weights evidence for {episode}",
            )
    check(
        dict(grouped) == {group: value["episode_ids"] for group, value in split["groups"].items()}
        and len(grouped) == dataset["scenario_reset_groups"],
        "split group coverage differs",
    )
    for name in ("read-inputs.jsonl", "probe-inputs.jsonl"):
        inputs = rows(evaluation / name)
        check(len(inputs) == len(ids) and {row["episode_id"] for row in inputs} == ids, f"incomplete {name}")
        check(
            all(set(row) == {"episode_id", "text"} and not LABEL_MARKERS.search(row["text"]) for row in inputs),
            f"evaluator metadata appeared in {name}",
        )
    identities = rows(evaluation / "identity.jsonl")
    check(
        len(identities) == len(ids)
        and {row["episode_id"] for row in identities} == ids
        and all(row["ok"] and row["max_difference"] <= row["tolerance"] for row in identities),
        "probe identity checks failed",
    )
    reproduced = json.loads(
        subprocess.check_output(
            [
                sys.executable,
                "-IB",
                str(Path(__file__).with_name("score.py")),
                str(evaluator / "episodes.json"),
                str(evaluation / "read/diagnoses.jsonl"),
                str(evaluation / "probe/diagnoses.jsonl"),
            ]
        )
    )
    check(reproduced == load(evaluation / "scores.json"), "offline scores differ")
    return {
        "verified_files": len(hashes),
        "episodes": len(ids),
        "reset_groups": len(grouped),
        "diagnoses": 2 * len(ids),
        "identity_decisions": sum(row["decisions"] for row in identities),
        "offline_scores_match": True,
        "code_git_commit": release["code_git_commit"],
        "alternate_checkpoint_reference_available": bool(checkpoints["alternate"]["artifact_uri"]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    print(json.dumps(verify(parser.parse_args().bundle.resolve()), sort_keys=True))
