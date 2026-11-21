"""Build or verify the local dataset portion of a Griddly v0 release."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from collections import Counter
from pathlib import Path

from honing.backends.griddly.match import write_json
from honing.backends.griddly.source import source_files
from integrations.griddly.exp0.v0.audit_set import read_json
from integrations.griddly.exp0.v0.release_metadata import add_release_metadata
from integrations.griddly.exp0.v0.score import MODES, score

FILES = ("trace.jsonl", "result.json", "error.json")
LOCAL_MODEL_FIELDS = {"path", "gpuUuid"}


def bundle(root: Path, audit: Path, out: Path) -> None:
    selected = json.loads((audit / "episodes.json").read_text(encoding="utf-8"))
    attempts = [json.loads(line) for line in (audit / "attempts.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(selected) != 40 or len({row["episode_id"] for row in selected}) != 40:
        raise ValueError("the local bundle requires 40 verified or control episodes")
    out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(root / "collection.json", out / "collection.json")
    tools = out / "collector-source"
    tools.mkdir()
    shutil.copyfile(Path(__file__).with_name("episode.py"), tools / "episode.py")
    for source_name, path in source_files().items():
        target = tools / "adapter" / source_name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    evaluator = out / "evaluator"
    evaluator.mkdir()
    shutil.copyfile(audit / "episodes.json", evaluator / "episodes.json")
    shutil.copyfile(audit / "attempts.jsonl", evaluator / "attempts.jsonl")
    for item in attempts:
        run = (root / item["run"]).resolve()
        if run.parent != root.resolve():
            raise ValueError("episode path leaves the collection root")
        target = evaluator / run.name
        target.mkdir()
        for name in FILES:
            if (run / name).is_file():
                shutil.copyfile(run / name, target / name)
        if (run / "manifest.json").is_file():
            manifest = read_json(run / "manifest.json")
            manifest["model"] = {
                key: value for key, value in manifest["model"].items() if key not in LOCAL_MODEL_FIELDS
            }
            write_json(target / "manifest.json", manifest)
        if (run / "harness").is_dir():
            shutil.copytree(run / "harness", target / "harness")
    report = {
        "schema": "griddly-exp0-dataset-v0",
        "episode_count": len(selected),
        "conditions": dict(Counter(row["condition"] for row in selected)),
        "outcomes": {
            condition: dict(Counter(row["replay"]["status"] for row in selected if row["condition"] == condition))
            for condition in dict.fromkeys(row["condition"] for row in selected)
        },
        "scenario_reset_groups": len({row["scenario_group"] for row in selected}),
        "attempts": len(attempts),
        "excluded_attempts": sum(row["annotation_status"] == "excluded" for row in attempts),
        "scored_episode_ids": [row["episode_id"] for row in selected],
    }
    write_json(out / "dataset.json", report)
    write_json(out / "sha256.json", file_hashes(out))


def file_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and path != root / "sha256.json"
    }


def evaluated_bundle(root: Path, audit: Path, out: Path) -> None:
    index = json.loads((audit / "episodes.json").read_text(encoding="utf-8"))
    runs = [root / f"codex-{mode}" for mode in MODES]
    settings = [read_json(run / "settings.json") for run in runs]
    for pin in ("model", "cli_version", "inputs_sha256", "prompt_sha256", "schema_sha256"):
        if settings[0][pin] != settings[1][pin]:
            raise ValueError(f"diagnosis modes used different {pin}")
    source = Path(__file__).parent
    for path, recorded in (
        (root / "read-inputs.jsonl", settings[0]["inputs_sha256"]),
        (root / "probes" / "probe-inputs.jsonl", settings[1]["probe_inputs_sha256"]),
        (source / "diagnosis_prompt.txt", settings[0]["prompt_sha256"]),
        (source / "diagnosis_schema.json", settings[0]["schema_sha256"]),
    ):
        if hashlib.sha256(path.read_bytes()).hexdigest() != recorded:
            raise ValueError(f"{path.name} differs from the frozen diagnosis input")
    if [run["mode"] for run in settings] != list(MODES) or settings[0]["probe_inputs_sha256"] is not None:
        raise ValueError("diagnosis settings do not match the read and probe mode boundaries")
    diagnoses = [
        json.loads(line) for run in runs for line in (run / "diagnoses.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    if any(reply.get("model") != settings[0]["model"] for reply in diagnoses):
        raise ValueError("diagnosis records differ from the frozen model ID")
    scores = score(index, diagnoses)
    bundle(root, audit, out)
    for name in ("PROTOCOL.md", "RUNBOOK.md", "RESULTS.md", "diagnosis_prompt.txt", "diagnosis_schema.json"):
        shutil.copyfile(source / name, out / name)
    shutil.copyfile(source / "DATASET.md", out / "README.md")
    evaluation = out / "evaluation"
    evaluation.mkdir()
    shutil.copyfile(root / "read-inputs.jsonl", evaluation / "read-inputs.jsonl")
    for name in ("probe-reference.jsonl", "probe-alternate.jsonl"):
        shutil.copyfile(root / name, evaluation / name)
    for name in ("identity.jsonl", "probe-inputs.jsonl"):
        shutil.copyfile(root / "probes" / name, evaluation / name)
    for mode, run in zip(MODES, runs, strict=True):
        target = evaluation / mode
        target.mkdir()
        shutil.copyfile(run / "settings.json", target / "settings.json")
        shutil.copyfile(run / "diagnoses.jsonl", target / "diagnoses.jsonl")
        recorded_attempts = []
        for attempt in sorted(run.glob("g???-attempt-*.json")):
            data = read_json(attempt)
            messages = []
            usage = None
            for line in data.get("stdout", "").splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "item.completed" and event["item"].get("type") == "agent_message":
                    messages.append(event["item"]["text"])
                if event.get("type") == "turn.completed":
                    usage = event.get("usage")
            recorded_attempts.append(
                {
                    "episode_id": attempt.name.split("-", 1)[0],
                    "returncode": data.get("returncode"),
                    "status": data.get("status", "exited"),
                    "wall_seconds": data["wall_seconds"],
                    "raw_model_replies": messages,
                    "usage": usage,
                }
            )
        write_json(target / "attempts.json", recorded_attempts)
    write_json(evaluation / "scores.json", scores)
    write_json(out / "sha256.json", file_hashes(out))


def release_bundle(
    root: Path, audit: Path, out: Path, checkpoint: Path, artifact_uri: str | None, code_revision: str
) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", code_revision):
        raise ValueError("release code revision must be a full Git commit ID")
    evaluated_bundle(root, audit, out)
    index = json.loads((audit / "episodes.json").read_text(encoding="utf-8"))
    add_release_metadata(out, index, checkpoint, artifact_uri, code_revision)
    write_json(out / "sha256.json", file_hashes(out))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "evaluated", "release"):
        build = commands.add_parser(name)
        build.add_argument("root", type=Path)
        build.add_argument("audit", type=Path)
        build.add_argument("out", type=Path)
        if name == "release":
            build.add_argument("--checkpoint-manifest", type=Path, required=True)
            build.add_argument("--alternate-artifact-uri")
            build.add_argument("--code-revision", required=True)
    commands.add_parser("verify").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        bundle(args.root, args.audit, args.out)
    if args.command == "evaluated":
        evaluated_bundle(args.root, args.audit, args.out)
    if args.command == "release":
        release_bundle(
            args.root, args.audit, args.out, args.checkpoint_manifest, args.alternate_artifact_uri, args.code_revision
        )
    expected = read_json(args.out / "sha256.json")
    if expected != file_hashes(args.out):
        raise ValueError("local release file checksums or file set differ")
    print(json.dumps({"verified_files": len(expected), **read_json(args.out / "dataset.json")}, sort_keys=True))


if __name__ == "__main__":
    main()
