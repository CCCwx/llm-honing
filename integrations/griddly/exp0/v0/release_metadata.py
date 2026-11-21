"""Add publication metadata without changing the frozen diagnosis inputs or labels."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from pathlib import Path
from typing import Any

from honing.backends.griddly.match import write_json
from integrations.griddly.exp0.v0.audit_set import read_json

COLLECTION_REVISION = "d3ddd55bff944c81d3f0fa44eeb01b76ef9aafe3"
CHECKPOINT_FILES = {
    "best.safetensors",
    "config.json",
    "backbone_config/config.json",
    "tokenizer/tokenizer.json",
    "tokenizer/tokenizer_config.json",
}
FAULT_METADATA = {
    "harness": ("observation_omission", "rendered public observation in the model request"),
    "weights": ("alternate_checkpoint", "NanoJev checkpoint weights"),
    "controller": ("post_selection_action_override", "action submitted to Griddly"),
}


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checkpoint_metadata(plan: dict[str, Any], manifest_path: Path, artifact_uri: str | None) -> dict[str, Any]:
    manifest = read_json(manifest_path)
    checkpoint = manifest_path.parent / "checkpoint"
    if not checkpoint.is_dir():
        raise ValueError("expected the alternate checkpoint directory beside its training manifest")
    files = {
        path.relative_to(checkpoint).as_posix(): sha256_file(path)
        for path in sorted(checkpoint.rglob("*"))
        if path.is_file()
    }
    missing = CHECKPOINT_FILES - files.keys()
    if missing:
        raise ValueError(f"alternate checkpoint is missing required files: {sorted(missing)}")
    if (
        files["best.safetensors"] != plan["alternate_weights_sha256"]
        or manifest["weightsSha256"] != files["best.safetensors"]
    ):
        raise ValueError("alternate checkpoint does not match the frozen collection")
    portable = {
        key: manifest[key] for key in ("kind", "repo", "revision", "weightsSha256", "parent", "sourceRevision")
    }
    return {
        "schema": "griddly-exp0-checkpoint-reference-v1",
        "reference": {**manifest["parent"], "weights_sha256": plan["clean_weights_sha256"]},
        "alternate": {
            "artifact_uri": artifact_uri,
            "weights_sha256": files["best.safetensors"],
            "training_manifest_sha256": sha256_file(manifest_path),
            "training_batch_id": manifest["batchId"],
            "loader_manifest_fields": portable,
            "files_sha256": files,
        },
    }


def weight_probe_summary(evaluation: Path, index: list[dict[str, Any]], tolerance: float) -> dict[str, Any]:
    def capture_by_id(path: Path) -> dict[str, list[dict[str, Any]]]:
        with path.open(encoding="utf-8") as stream:
            records = [json.loads(line) for line in stream]
        return {row["episode_id"]: row["rows"] for row in records}

    reference = capture_by_id(evaluation / "probe-reference.jsonl")
    alternate = capture_by_id(evaluation / "probe-alternate.jsonl")
    effects: dict[str, list[float]] = {condition: [] for condition in (*FAULT_METADATA, "no_injection")}
    for row in index:
        for clean, changed in zip(reference[row["episode_id"]], alternate[row["episode_id"]], strict=True):
            if clean["logged"] != changed["logged"]:
                raise ValueError("weight probes must compare the same request")
            left = clean["logged_reply"]["answers"]["action"]["probabilities"]
            right = changed["logged_reply"]["answers"]["action"]["probabilities"]
            effects[row["condition"]].append(max(abs(left[action] - right[action]) for action in left))
    return {
        "tolerance": tolerance,
        "by_collection_condition": {
            condition: {
                "decisions": len(values),
                "differences_above_tolerance": sum(value > tolerance for value in values),
                "mean_max_option_difference": math.fsum(values) / len(values),
            }
            for condition, values in effects.items()
        },
    }


def add_release_metadata(
    out: Path, index: list[dict[str, Any]], checkpoint: Path, artifact_uri: str | None, code_revision: str
) -> None:
    source = Path(__file__).parent
    evaluator = out / "evaluator"
    plan = read_json(out / "collection.json")
    pins = checkpoint_metadata(plan, checkpoint, artifact_uri)
    groups: dict[str, dict[str, Any]] = {}
    for row in index:
        manifest = read_json(evaluator / row["run"] / "manifest.json")
        condition = row["condition"]
        family, artifact = FAULT_METADATA.get(condition, (None, None))
        row.update(
            identity={
                "collection_git_commit": COLLECTION_REVISION,
                "game": manifest["source"]["game"],
                "game_sha256": manifest["source"]["game_sha256"],
                "scenario": manifest["scenario"],
                "runtime": manifest["runtime"],
                "policy_seed": manifest["policy_seed"],
                "weights_sha256": manifest["weights_sha256"],
                "harness_spec_id": manifest["spec_id"],
                "controller_sha256": manifest["source"]["collector_sha256"],
            },
            injection_layer=condition,
            fault_family=family,
            changed_artifact=artifact,
            annotation_provenance={
                "verifier": "Griddly native replay and condition-specific audit_set.py verifier",
                "revisions": [],
                "disagreements": [],
            },
            reference_actions={"status": "unavailable"},
        )
        row.setdefault("outcome_effect", "not_applicable")
        group = groups.setdefault(row["scenario_group"], {"split": row["split"], "episode_ids": []})
        if group["split"] != row["split"]:
            raise ValueError("scenario group spans more than one split")
        group["episode_ids"].append(row["episode_id"])
    write_json(evaluator / "episodes.json", index)
    write_json(
        out / "split-manifest.json",
        {"train_layouts": [0, 1], "validation_layouts": [2, 3], "heldout_layouts": [4], "groups": groups},
    )
    write_json(out / "checkpoint-references.json", pins)
    write_json(
        out / "evaluation/weight-probes.json",
        weight_probe_summary(out / "evaluation", index, plan["weight_difference_tolerance"]),
    )
    write_json(
        out / "release-manifest.json",
        {
            "schema": "griddly-exp0-release-v1",
            "code_git_commit": code_revision,
            "collection_git_commit": COLLECTION_REVISION,
            "hf_dataset": "honinglab/exp0-data",
            "hf_directory": "griddly-spiders/v0/",
        },
    )
    for name in ("episode-index.schema.json", "LABELS.md", "RELEASE_RECEIPT.md"):
        shutil.copyfile(source / name, out / name)
    shutil.copyfile(source.parents[1] / "tasks/suite.jsonl", out / "task-suite.jsonl")
    shutil.copyfile(source.parents[1] / "requirements.txt", out / "griddly-requirements.txt")
    tools = out / "tools"
    tools.mkdir()
    for name in ("verify_release.py", "score.py"):
        shutil.copyfile(source / name, tools / name)
