"""Run one fresh Codex CLI diagnosis for each label-free Griddly input."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from integrations.griddly.engine import canonical
from integrations.griddly.exp0.v0.diagnosis_inputs import NEUTRAL_ID
from integrations.griddly.exp0.v0.score import COMPONENTS

PROMPT = Path(__file__).with_name("diagnosis_prompt.txt")
SCHEMA = Path(__file__).with_name("diagnosis_schema.json")


def inputs(path: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if set(row) != {"episode_id", "text"} or not isinstance(row["text"], str):
            raise ValueError("input rows must contain only episode_id and text")
        episode_id = row["episode_id"]
        if not NEUTRAL_ID.fullmatch(episode_id) or episode_id in rows:
            raise ValueError("duplicate or non-neutral episode ID")
        rows[episode_id] = row["text"]
    if not rows:
        raise ValueError("no diagnosis inputs")
    return rows


def command(model: str, directory: Path) -> list[str]:
    return [
        "codex",
        "--ask-for-approval",
        "never",
        "exec",
        "--model",
        model,
        "--cd",
        str(directory),
        "--skip-git-repo-check",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--sandbox",
        "read-only",
        "--disable",
        "shell_tool",
        "--disable",
        "apps",
        "--disable",
        "plugins",
        "--disable",
        "hooks",
        "--disable",
        "multi_agent",
        "--disable",
        "multi_agent_v2",
        "--disable",
        "skill_search",
        "-c",
        'web_search="disabled"',
        "-c",
        "project_doc_max_bytes=0",
        "--json",
        "--output-schema",
        str(SCHEMA.resolve()),
        "-",
    ]


def decode(stdout: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    events = [json.loads(line) for line in stdout.splitlines()]
    items = [event["item"] for event in events if event["type"].startswith("item.")]
    if any(item["type"] not in {"agent_message", "reasoning"} for item in items):
        raise RuntimeError("Codex emitted a non-diagnostic item in the isolated run")
    messages = [
        event["item"]["text"]
        for event in events
        if event["type"] == "item.completed" and event["item"]["type"] == "agent_message"
    ]
    turns = [event for event in events if event["type"] == "turn.completed"]
    if len(turns) != 1 or len(messages) != 1:
        raise ValueError("expected one complete turn and one diagnosis message")
    result = json.loads(messages[0])
    if (
        not isinstance(result, dict)
        or set(result) != {"cause", "confidence", "explanation"}
        or result["cause"] not in (*COMPONENTS, "uncertain")
        or type(result["confidence"]) not in (float, int)
        or not 0 <= result["confidence"] <= 1
        or not isinstance(result["explanation"], str)
        or not result["explanation"].strip()
    ):
        raise ValueError("Codex diagnosis does not match the schema")
    return result, turns[0].get("usage")


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args: argparse.Namespace) -> None:
    traces = inputs(args.inputs)
    probes = inputs(args.probes) if args.probes else {}
    if (args.mode == "probe" and set(probes) != set(traces)) or (args.mode == "read" and probes):
        raise ValueError("only probe mode receives probe results and its episode IDs must match")
    login = subprocess.run(["codex", "login", "status"], capture_output=True, check=False, timeout=30)
    if login.returncode:
        raise RuntimeError("Codex CLI login is required before evaluation")
    cli_version = subprocess.check_output(["codex", "--version"], encoding="utf-8", timeout=30).strip()
    settings = {
        "mode": args.mode,
        "model": args.model,
        "cli_version": cli_version,
        "timeout_seconds": args.timeout,
        "inputs_sha256": file_digest(args.inputs),
        "probe_inputs_sha256": file_digest(args.probes) if args.probes else None,
        "prompt_sha256": file_digest(PROMPT),
        "schema_sha256": file_digest(SCHEMA),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    config = args.out / "settings.json"
    if config.exists() and json.loads(config.read_text(encoding="utf-8")) != settings:
        raise ValueError("resume requires the same diagnosis settings")
    config.write_text(canonical(settings) + "\n", encoding="utf-8")
    output = args.out / "diagnoses.jsonl"
    complete = (
        {json.loads(line)["episode_id"] for line in output.read_text(encoding="utf-8").splitlines()}
        if output.exists()
        else set()
    )
    instruction = PROMPT.read_text(encoding="utf-8").strip()
    with output.open("a", encoding="utf-8") as stream:
        for episode_id, trace in traces.items():
            if episode_id in complete:
                continue
            payload = {"episode_id": episode_id, "trace": trace}
            if probes:
                payload["probe_results"] = probes[episode_id]
            prompt = instruction + "\n\n" + canonical(payload)
            for attempt in (1, 2):
                started = time.perf_counter()
                attempt_file = args.out / f"{episode_id}-attempt-{time.time_ns()}.json"
                with tempfile.TemporaryDirectory(prefix="griddly-codex-") as directory:
                    try:
                        process = subprocess.run(
                            command(args.model, Path(directory)),
                            cwd=directory,
                            input=prompt,
                            capture_output=True,
                            encoding="utf-8",
                            errors="replace",
                            check=False,
                            timeout=args.timeout,
                        )
                    except subprocess.TimeoutExpired as error:
                        attempt_file.write_text(
                            canonical(
                                {
                                    "status": "timeout",
                                    "wall_seconds": time.perf_counter() - started,
                                    "stdout": (error.stdout or b"").decode("utf-8", "replace"),
                                    "stderr": (error.stderr or b"").decode("utf-8", "replace"),
                                }
                            )
                            + "\n",
                            encoding="utf-8",
                        )
                        raise RuntimeError(f"Codex CLI timed out for {episode_id}; see {attempt_file.name}") from None
                elapsed = time.perf_counter() - started
                attempt_file.write_text(
                    canonical(
                        {
                            "returncode": process.returncode,
                            "stdout": process.stdout,
                            "stderr": process.stderr,
                            "wall_seconds": elapsed,
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                if process.returncode:
                    raise RuntimeError(f"Codex CLI failed for {episode_id}; see {attempt_file.name}")
                try:
                    result, usage = decode(process.stdout)
                except ValueError:
                    if attempt == 1:
                        continue
                    result, usage = {"status": "invalid"}, None
                record = {
                    "episode_id": episode_id,
                    "mode": args.mode,
                    "model": args.model,
                    "attempts": attempt,
                    "wall_seconds": elapsed,
                    "usage": usage,
                    "cost_usd": None,
                    **result,
                }
                stream.write(canonical(record) + "\n")
                stream.flush()
                break


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--mode", choices=("read", "probe"), required=True)
    parser.add_argument("--probes", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--timeout", type=int, default=240)
    args = parser.parse_args()
    if args.timeout < 1:
        parser.error("--timeout must be positive")
    run(args)


if __name__ == "__main__":
    main()
