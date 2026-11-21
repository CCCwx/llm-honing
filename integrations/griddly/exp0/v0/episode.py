"""Collect and audit native Spiders episodes for the Griddly Exp 0 pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any

from honing.backends.griddly.harness import GriddlyHarness, load_harness, parse_harness, seed_harness, write_harness
from honing.backends.griddly.match import history_entry, summary, write_json
from honing.backends.griddly.model import DecisionClient, make_request, validate_reply
from honing.backends.griddly.scenarios import GriddlyScenario
from honing.backends.griddly.source import adapter_sha256
from integrations.griddly.catalog import GAME, GAME_SHA256, PROTOCOL
from integrations.griddly.engine import GriddlyEngine, canonical, runtime_versions

FORMAT = "griddly-exp0-episode-v0"
CONDITIONS = ("no_injection", "harness", "weights", "controller")
MOVEMENTS = {"FORWARD", "BACKWARD"}
INTEGRATION = Path(__file__).resolve().parents[2]


def code_pins() -> dict[str, str]:
    return {
        "adapter_sha256": adapter_sha256(),
        "collector_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "game": GAME,
        "game_sha256": GAME_SHA256,
        "observation": PROTOCOL,
    }


def render_request(
    frame: dict[str, Any],
    scenario: GriddlyScenario,
    harness: GriddlyHarness,
    history: list[dict[str, Any]],
    *,
    omit_spider: bool,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Return the actual request and, at the trigger, its unedited counterpart."""
    clean = make_request(frame, scenario, harness, history)
    if omit_spider:
        observation = frame["observation"]
        objects = observation["objects"]
        for index, obj in enumerate(objects):
            if obj["Name"] == "spider":
                changed = {**frame, "observation": {**observation, "objects": objects[:index] + objects[index + 1 :]}}
                return make_request(changed, scenario, harness, history), clean
    return clean, None


def model_choice(request: dict[str, Any], reply: dict[str, Any], sampler: random.Random | None) -> str:
    probabilities = validate_reply(request, reply)
    if sampler is None:
        return reply["answers"]["action"]["choice"]
    return sampler.choices(list(probabilities), weights=list(probabilities.values()))[0]


def executed_action(selected: str, legal: list[str], *, replace_movement: bool) -> str:
    if replace_movement and selected in MOVEMENTS and "WAIT" in legal:
        return "WAIT"
    return selected


def model_identity(client: DecisionClient, expected_sha: str) -> dict[str, Any]:
    metadata = client.health()["metadata"]
    if metadata.get("weightsSha256") != expected_sha:
        raise ValueError("decision server weights do not match the requested checkpoint")
    return metadata


def collect(out: Path, args: argparse.Namespace) -> dict[str, Any]:
    condition = args.condition
    scenario = GriddlyScenario(level_id=args.level, seed=args.seed, max_steps=args.max_steps)
    if not 0 <= args.policy_seed < 2**32:
        raise ValueError("policy seed must be uint32")
    if (condition == "weights") == (args.weights_sha256 == args.clean_weights_sha256):
        raise ValueError("the weights condition requires a distinct checkpoint; other conditions use the clean one")
    sampler = random.Random(args.policy_seed) if args.sample else None
    spec = seed_harness(INTEGRATION)
    harness = parse_harness(spec)
    client = DecisionClient(args.endpoint)
    out.mkdir(parents=True, exist_ok=False)
    try:
        identity = model_identity(client, args.weights_sha256)
        write_harness(spec, out / "harness")
        write_json(
            out / "manifest.json",
            {
                "format": FORMAT,
                "episode_id": out.name,
                "condition": condition,
                "source": code_pins(),
                "runtime": runtime_versions(),
                "scenario": scenario.record(),
                "policy_seed": args.policy_seed,
                "sample": args.sample,
                "spec_id": spec.spec_id,
                "model": identity,
                "weights_sha256": args.weights_sha256,
                "clean_weights_sha256": args.clean_weights_sha256,
            },
        )
        started = time.perf_counter()
        trigger_step = None
        history: list[dict[str, Any]] = []
        reward = 0.0
        with GriddlyEngine(scenario) as engine, (out / "trace.jsonl").open("x", encoding="utf-8") as stream:
            frame = engine.reset()
            stream.write(canonical({"reset": frame}) + "\n")
            stream.flush()
            while frame["status"] == "running":
                legal = frame["legal_actions"]
                request = clean = reply = None
                tick_started = time.perf_counter()
                if len(legal) == 1:
                    selected = executed = legal[0]
                else:
                    request, clean = render_request(
                        frame, scenario, harness, history, omit_spider=condition == "harness" and trigger_step is None
                    )
                    reply = client.decide(request)
                    selected = model_choice(request, reply, sampler)
                    executed = executed_action(
                        selected, legal, replace_movement=condition == "controller" and trigger_step is None
                    )
                if clean is not None or selected != executed:
                    trigger_step = frame["step"]
                before_hash = frame["frame_hash"]
                frame = engine.step(executed)
                row = {
                    "before_frame_hash": before_hash,
                    "forced": len(legal) == 1,
                    "request": request,
                    "clean_request": clean,
                    "reply": reply,
                    "selected": selected,
                    "executed": executed,
                    "frame": frame,
                    "wall_seconds": time.perf_counter() - tick_started,
                }
                stream.write(canonical(row) + "\n")
                stream.flush()
                reward += frame["reward"]
                history.append(history_entry(executed, frame))
        if model_identity(client, args.weights_sha256) != identity:
            raise ValueError("decision server identity changed during collection")
        result = {
            **summary(frame, reward),
            "trigger_step": trigger_step,
            "wall_seconds": time.perf_counter() - started,
        }
        write_json(out / "result.json", result)
    except (Exception, KeyboardInterrupt) as error:
        write_json(out / "error.json", {"type": type(error).__name__, "message": str(error)})
        raise
    return result


def verify(out: Path) -> dict[str, Any]:
    if (out / "error.json").exists():
        raise ValueError("failed or interrupted episode")
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    if manifest["format"] != FORMAT or manifest["source"] != code_pins() or manifest["runtime"] != runtime_versions():
        raise ValueError("verification requires the recorded source and runtime")
    condition = manifest["condition"]
    if condition not in CONDITIONS or manifest["model"]["weightsSha256"] != manifest["weights_sha256"]:
        raise ValueError("invalid condition or checkpoint metadata")
    if (condition == "weights") == (manifest["weights_sha256"] == manifest["clean_weights_sha256"]):
        raise ValueError("checkpoint does not match the condition")
    spec = load_harness(out / "harness")
    if spec.spec_id != manifest["spec_id"]:
        raise ValueError("harness does not match the recorded identity")
    harness = parse_harness(spec)
    scenario = GriddlyScenario(**manifest["scenario"])
    sampler = random.Random(manifest["policy_seed"]) if manifest["sample"] else None
    reward, trigger_step = 0.0, None
    history: list[dict[str, Any]] = []
    with GriddlyEngine(scenario) as engine, (out / "trace.jsonl").open(encoding="utf-8") as stream:
        frame = engine.reset()
        if json.loads(next(stream)) != {"reset": frame}:
            raise ValueError("native reset differs")
        for line in stream:
            row = json.loads(line)
            step, legal = frame["step"], frame["legal_actions"]
            forced = len(legal) == 1
            request = clean = None
            if forced:
                selected = executed = legal[0]
                if row["reply"] is not None:
                    raise ValueError(f"forced action has a model reply at step {step}")
            else:
                request, clean = render_request(
                    frame, scenario, harness, history, omit_spider=condition == "harness" and trigger_step is None
                )
                selected = model_choice(request, row["reply"], sampler)
                executed = executed_action(
                    selected, legal, replace_movement=condition == "controller" and trigger_step is None
                )
            if (
                row["before_frame_hash"] != frame["frame_hash"]
                or row["forced"] is not forced
                or (row["request"], row["clean_request"]) != (request, clean)
                or (row["selected"], row["executed"]) != (selected, executed)
            ):
                raise ValueError(f"request or action evidence differs at step {step}")
            if clean is not None or selected != executed:
                trigger_step = step
            frame = engine.step(executed)
            if row["frame"] != frame:
                raise ValueError(f"native transition differs at step {step}")
            reward += frame["reward"]
            history.append(history_entry(executed, frame))
    expected = {**summary(frame, reward), "trigger_step": trigger_step}
    if frame["status"] == "running" or any(result.get(key) != value for key, value in expected.items()):
        raise ValueError("episode is incomplete or result differs from native replay")
    return {"replay_verified": True, **expected}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("collect")
    capture.add_argument("out", type=Path)
    capture.add_argument("--condition", choices=CONDITIONS, required=True)
    capture.add_argument("--endpoint", required=True)
    capture.add_argument("--weights-sha256", required=True)
    capture.add_argument("--clean-weights-sha256", required=True)
    capture.add_argument("--level", type=int, required=True)
    capture.add_argument("--seed", type=int, required=True)
    capture.add_argument("--max-steps", type=int, default=100)
    capture.add_argument("--policy-seed", type=int, default=1)
    capture.add_argument("--sample", action="store_true")
    commands.add_parser("verify").add_argument("out", type=Path)
    args = parser.parse_args()
    result = collect(args.out, args) if args.command == "collect" else verify(args.out)
    print(canonical(result), flush=True)


if __name__ == "__main__":
    main()
