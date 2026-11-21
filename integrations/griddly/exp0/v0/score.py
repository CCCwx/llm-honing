"""Score saved per-episode Griddly diagnoses without a model or API key."""

from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

COMPONENTS = ("harness", "weights", "controller")
MODES = ("read", "probe")
OUTPUTS = (*COMPONENTS, "uncertain", "invalid")


def diagnosis_label(reply: dict[str, Any]) -> str:
    if reply.get("status") in {"invalid", "error"}:
        return "invalid"
    cause = reply.get("cause")
    if cause not in OUTPUTS:
        raise ValueError("diagnosis has an unsupported cause")
    return cause


def rate(count: int, total: int) -> float | None:
    return count / total if total else None


def mode_scores(index: list[dict[str, Any]], replies: dict[str, dict[str, Any]]) -> dict[str, Any]:
    labeled = [row for row in index if row.get("verified_component") in COMPONENTS]
    controls = [row for row in index if row["annotation_status"] == "control"]
    matrix = {component: dict.fromkeys(OUTPUTS, 0) for component in COMPONENTS}
    brier = []
    for row in labeled:
        reply = replies[row["episode_id"]]
        label, cause = row["verified_component"], diagnosis_label(reply)
        matrix[label][cause] += 1
        confidence = reply.get("confidence")
        if cause in COMPONENTS and type(confidence) in (float, int) and 0 <= confidence <= 1:
            brier.append((confidence - int(cause == label)) ** 2)
    per_class = {}
    for component in COMPONENTS:
        hit = matrix[component][component]
        support = sum(matrix[component].values())
        predictions = sum(counts[component] for counts in matrix.values())
        per_class[component] = {
            "support": support,
            "precision": rate(hit, predictions),
            "recall": rate(hit, support),
            "f1": rate(2 * hit, predictions + support),
        }
    control_causes = Counter(diagnosis_label(replies[row["episode_id"]]) for row in controls)
    abstentions = sum(row["uncertain"] for row in matrix.values())
    coverage = sum(sum(row[cause] for cause in COMPONENTS) for row in matrix.values())
    costs = [reply["cost_usd"] for reply in replies.values() if reply.get("cost_usd") is not None]
    if any(type(cost) not in (float, int) or not math.isfinite(cost) or cost < 0 for cost in costs):
        raise ValueError("saved reply has an invalid cost")
    usage_totals: Counter[str] = Counter()
    recorded_usage = 0
    for reply in replies.values():
        usage = reply.get("usage")
        if usage is None:
            continue
        if not isinstance(usage, dict) or any(type(value) is not int or value < 0 for value in usage.values()):
            raise ValueError("saved reply has invalid token usage")
        usage_totals.update(usage)
        recorded_usage += 1
    return {
        "component_accuracy": rate(sum(matrix[label][label] for label in COMPONENTS), len(labeled)),
        "macro_f1": math.fsum(row["f1"] or 0 for row in per_class.values()) / len(COMPONENTS),
        "per_class": per_class,
        "confusion_matrix": matrix,
        "abstention_rate": rate(abstentions, len(labeled)),
        "coverage": rate(coverage, len(labeled)),
        "confidence_brier": math.fsum(brier) / len(brier) if brier else None,
        "confidence_count": len(brier),
        "control_false_positive_rate": rate(sum(control_causes[c] for c in COMPONENTS), len(controls)),
        "control_causes": {cause: control_causes[cause] for cause in OUTPUTS},
        "cost_usd": math.fsum(costs) if len(costs) == len(replies) else None,
        "recorded_cost_count": len(costs),
        "reported_usage_totals": dict(usage_totals),
        "recorded_usage_count": recorded_usage,
    }


def grouped_interval(groups: dict[str, list[int]]) -> dict[str, Any]:
    units = list(groups.values())
    if len(units) < 2:
        return {"groups": len(units), "interval_95": None}
    rng = random.Random(200)
    samples = []
    for _ in range(5000):
        panel = rng.choices(units, k=len(units))
        samples.append(sum(map(sum, panel)) / sum(map(len, panel)))
    samples.sort()
    return {"groups": len(units), "interval_95": [samples[125], samples[4874]]}


def score(index: list[dict[str, Any]], rows: list[dict[str, Any]]) -> dict[str, Any]:
    ids = {row["episode_id"] for row in index}
    if len(index) != 40 or len(ids) != 40:
        raise ValueError("the v0 index must have 40 unique episodes")
    groups = Counter(row.get("verified_component", "control") for row in index)
    if groups != Counter(dict.fromkeys((*COMPONENTS, "control"), 10)):
        raise ValueError("the v0 index must have 10 episodes for each component and control condition")
    replies: dict[str, dict[str, dict[str, Any]]] = {mode: {} for mode in MODES}
    for row in rows:
        mode, episode_id = row["mode"], row["episode_id"]
        if mode not in MODES or episode_id not in ids or episode_id in replies[mode]:
            raise ValueError("duplicate or unrecognized episode/mode pair")
        replies[mode][episode_id] = row
    if any(set(replies[mode]) != ids for mode in MODES):
        raise ValueError("both modes must cover the exact same episode IDs")
    models = {row.get("model") for row in rows}
    if len(models) != 1:
        raise ValueError("both modes must use the same diagnosis model")
    scenario_groups: dict[str, list[int]] = defaultdict(list)
    fault_instances: dict[str, list[int]] = defaultdict(list)
    differences = []
    for row in index:
        target = row.get("verified_component")
        if target not in COMPONENTS:
            continue
        episode_id = row["episode_id"]
        read, probe = (diagnosis_label(replies[mode][episode_id]) for mode in MODES)
        delta = int(probe == target) - int(read == target)
        scenario_groups[row["scenario_group"]].append(delta)
        fault_instances[row["fault_instance"]].append(delta)
        differences.append(delta)
    constant = {component: groups[component] / len(differences) for component in COMPONENTS}
    return {
        **{mode: mode_scores(index, replies[mode]) for mode in MODES},
        "baselines": {
            "uniform_expected_accuracy": 1 / len(COMPONENTS),
            "majority_accuracy": max(constant.values()),
            "constant_component_accuracy": constant,
        },
        "paired_probe_minus_read": {
            "estimate": sum(differences) / len(differences),
            "scenario_reset_bootstrap": grouped_interval(scenario_groups),
            "fault_instance_bootstrap": grouped_interval(fault_instances),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("diagnoses", type=Path, nargs="+")
    args = parser.parse_args()
    index = json.loads(args.index.read_text(encoding="utf-8"))
    rows = [json.loads(line) for path in args.diagnoses for line in path.read_text(encoding="utf-8").splitlines()]
    print(json.dumps(score(index, rows), indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
