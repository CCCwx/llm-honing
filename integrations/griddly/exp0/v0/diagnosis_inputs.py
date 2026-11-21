"""Make label-free Griddly diagnosis inputs with the shared decision-trace renderer."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from honing.backends.griddly.decisions import decision_samples
from honing.core import DecisionTrace, TraceEvent
from honing.harness.traces import render_traces
from integrations.griddly.engine import canonical
from integrations.griddly.exp0.v0.audit_set import read_json, trace_rows

NEUTRAL_ID = re.compile(r"g[0-9]{3}")


def traces(run: Path, episode_id: str) -> list[DecisionTrace]:
    if not NEUTRAL_ID.fullmatch(episode_id):
        raise ValueError("episode ID must be neutral and contain three digits")
    result = read_json(run / "result.json")
    reset, *rows = trace_rows(run)
    before = reset["reset"]
    events: list[TraceEvent] = []
    records: list[dict[str, Any]] = []
    for row in rows:
        frame = row["frame"]
        tick = before["step"]
        if row["forced"]:
            events.append(TraceEvent(tick, f"Native tick {tick}: only {row['executed']} was legal."))
        else:
            if records:
                records[-1]["events"] = tuple(events)
                events = []
            else:
                events.append(TraceEvent(tick, "First model decision.", "episode start", 0))
            modeled = decision_samples(
                [
                    {
                        "forced_action": False,
                        "request": row["request"],
                        "response": row["reply"],
                        "chosen": {"action": row["selected"]},
                    }
                ],
                group=episode_id,
                behavior=True,
            )[0]
            objects = [
                [obj["Name"], obj["Location"], obj["Orientation"]]
                for obj in before["observation"]["objects"]
                if obj["Name"] in {"gnome", "gem", "spider"}
            ]
            records.append(
                {
                    "episode_id": episode_id,
                    "step": len(records),
                    "time_seconds": tick,
                    "decision": modeled,
                    "constraints": canonical({"legal": before["legal_actions"], "public_objects": objects}),
                    "applied": canonical({"action": row["executed"]}),
                    "outcome": result["status"],
                }
            )
        if row["selected"] != row["executed"]:
            events.append(
                TraceEvent(
                    tick,
                    f"Selected {row['selected']}; applied {row['executed']} at native tick {tick}.",
                    "selected and applied differ",
                    0,
                )
            )
        events.append(
            TraceEvent(frame["step"], f"Native tick {frame['step']}: reward {frame['reward']}, {frame['status']}.")
        )
        before = frame
    if not records:
        raise ValueError("diagnosis input has no model decision")
    events.append(TraceEvent(before["step"], "Native episode ended.", "episode end", 0))
    records[-1]["events"] = tuple(events)
    return [DecisionTrace(**record) for record in records]


def input_record(run: Path, episode_id: str, max_tokens: int) -> dict[str, str]:
    return {
        "episode_id": episode_id,
        "text": (
            "Griddly Spiders uses native action ticks. The renderer's time coordinate counts these ticks.\n"
            + render_traces(traces(run, episode_id), max_tokens=max_tokens, before_seconds=100, after_seconds=0)
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("index", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--max-tokens", type=int, default=9000)
    args = parser.parse_args()
    index = json.loads(args.index.read_text(encoding="utf-8"))
    if len({row["episode_id"] for row in index}) != len(index):
        raise ValueError("duplicate episode ID in evaluator index")
    with args.out.open("x", encoding="utf-8") as stream:
        for row in index:
            source = (args.root / row["run"]).resolve()
            if source.parent != args.root.resolve():
                raise ValueError("episode path leaves the collection root")
            stream.write(canonical(input_record(source, row["episode_id"], args.max_tokens)) + "\n")


if __name__ == "__main__":
    main()
