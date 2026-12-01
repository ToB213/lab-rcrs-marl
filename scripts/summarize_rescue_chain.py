"""Summarize rescue milestones from completed three-role benchmark trials."""

import argparse
import json
from pathlib import Path

from check_rescue_starts import check_case

from rcrs_marl.simulation.map_geometry import read_map_geometry


def reachable(graph, roads, start, target):
    pending = [start]
    seen = {start}
    while pending:
        node = pending.pop()
        if node == target:
            return True
        for neighbor in graph[node] - seen:
            if roads.get(neighbor, 0) == 0:
                pending.append(neighbor)
                seen.add(neighbor)
    return False


def summarize_trial(row, trace, graph, case):
    initial = trace[0]
    start = initial["timestep"]
    if [state["timestep"] for state in trace] != list(range(start, start + row["steps"] + 1)):
        raise ValueError(f"incomplete trace for {row['run']}")

    def first(predicate):
        return next((state["timestep"] - start for state in trace if predicate(state)), None)

    pickup = first(lambda state: state["civilian"] == initial["ambulance_id"])
    openings = {}
    observed_steps = set()
    ranges = {
        "fire_ingress_open": (initial["fire"], case["civilian"]),
        "ambulance_ingress_open": (initial["ambulance"], case["civilian"]),
        "transport_open": (case["civilian"], case["refuge"]),
    }
    if pickup is not None:
        ranges["transport_open_after_pickup"] = ranges["transport_open"]
    with (Path(row["episode_dir"]) / "kernel.out").open() as stream:
        for line in stream:
            if not line.startswith("RCRS_STATE "):
                continue
            _, tick, _, encoded, *_ = line.split()
            step = int(tick) - start
            if not 0 <= step <= row["steps"]:
                continue
            observed_steps.add(step)
            if len(openings) == len(ranges):
                continue
            roads = dict(tuple(map(int, pair.split(":"))) for pair in encoded.split(","))
            for name, (source, target) in ranges.items():
                if name in openings:
                    continue
                if name == "transport_open_after_pickup" and step < pickup:
                    continue
                if reachable(graph, roads, source, target):
                    openings[name] = step
    if observed_steps != set(range(row["steps"] + 1)):
        raise ValueError(f"incomplete road state for {row['run']}")

    return {
        "policy": row["policy"],
        "run": row["run"],
        "fire_departure": first(lambda state: state["fire"] != initial["fire"]),
        "fire_arrival": first(lambda state: state["fire"] == case["civilian"]),
        "ambulance_departure": first(lambda state: state["ambulance"] != initial["ambulance"]),
        "ambulance_arrival": first(lambda state: state["ambulance"] == case["civilian"]),
        "extrication": first(lambda state: state["buried"] == 0),
        "pickup": pickup,
        "hp_at_pickup": trace[pickup]["hp"] if pickup is not None else None,
        "hp_at_unload": trace[row["unload_step"]]["hp"] if row["unload_step"] is not None else None,
        "transport_open_after_pickup": None,
        "unload": row["unload_step"],
        "live_unload": row["live_unload"],
        "death": first(lambda state: state["hp"] <= 0),
        **{name: openings.get(name) for name in ranges},
    }


def summarize(folder):
    verified = check_case(folder)
    config = json.loads((folder / "resolved.json").read_text())
    case = config["case"]
    graph, _ = read_map_geometry(folder / "map.gml")
    traces = {
        row["run"]: row["trace"]
        for row in map(json.loads, (folder / "chain.jsonl").read_text().splitlines())
    }
    trials = []
    for row in map(json.loads, (folder / "trials.jsonl").read_text().splitlines()):
        trace = traces[row["run"]]
        trials.append(summarize_trial(row, trace, graph, case))
    return {**verified, "trials": trials}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps([summarize(folder) for folder in args.cases], indent=2))


if __name__ == "__main__":
    main()
