"""Collect the preregistered initial or reserve Spiders episodes, one checkpoint at a time."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from integrations.griddly.engine import canonical
from integrations.griddly.exp0.v0.episode import CONDITIONS, collect, verify

PLAN = Path(__file__).with_name("collection.json")


def run_name(level: int, seed: int, condition: str) -> str:
    return f"l{level}-s{seed}-{condition}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--condition", choices=CONDITIONS, nargs="+", required=True)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--reserve", action="store_true")
    args = parser.parse_args()
    if "weights" in args.condition and len(args.condition) != 1:
        parser.error("collect the alternate checkpoint in a separate invocation")
    if len(args.condition) != len(set(args.condition)):
        parser.error("each condition can appear once")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    plan_copy = args.out / "collection.json"
    try:
        with plan_copy.open("xb") as stream:
            stream.write(PLAN.read_bytes())
    except FileExistsError:
        if plan_copy.read_bytes() != PLAN.read_bytes():
            raise ValueError("existing dataset has a different collection plan") from None
    groups = plan["groups"]
    groups = groups[plan["initial_groups"] :] if args.reserve else groups[: plan["initial_groups"]]
    for group in groups:
        for condition in args.condition:
            out = args.out / run_name(group["level"], group["seed"], condition)
            if not out.exists():
                collect(
                    out,
                    argparse.Namespace(
                        condition=condition,
                        endpoint=args.endpoint,
                        weights_sha256=(
                            plan["alternate_weights_sha256"]
                            if condition == "weights"
                            else plan["clean_weights_sha256"]
                        ),
                        clean_weights_sha256=plan["clean_weights_sha256"],
                        max_steps=plan["max_steps"],
                        policy_seed=plan["policy_seed"],
                        sample=plan["sample"],
                        level=group["level"],
                        seed=group["seed"],
                    ),
                )
            if (out / "error.json").exists():
                print(canonical({"episode": out.name, "status": "failed_attempt"}), flush=True)
                continue
            print(canonical({"episode": out.name, **verify(out)}), flush=True)


if __name__ == "__main__":
    main()
