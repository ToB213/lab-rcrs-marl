"""Check that compared rescue trials begin in the same recorded world state."""

import argparse
import json
from pathlib import Path

from audit_rescue_access import describe, initial_state

from rcrs_marl.simulation.map_geometry import read_map_geometry


def check_case(folder):
    config = json.loads((folder / "resolved.json").read_text())
    trials = [json.loads(line) for line in (folder / "trials.jsonl").read_text().splitlines()]
    if [row["policy"] for row in trials] != config["policies"]:
        raise ValueError(f"incomplete trial records in {folder}")
    graph, centers = read_map_geometry(folder / "map.gml")
    refuge = config["case"]["refuge"]
    snapshots = []
    for row in trials:
        if row["status"] != "completed" or row["steps"] != config["steps"]:
            raise ValueError(f"incomplete trial {row}")
        if row["seed"] != config["case"]["seed"]:
            raise ValueError(f"unexpected seed in {folder}")
        log = Path(row["episode_dir"]) / "kernel.out"
        snapshots.append(initial_state(log, 3))
    if not snapshots or any(snapshot != snapshots[0] for snapshot in snapshots[1:]):
        raise ValueError(f"starting snapshots differ in {folder}")
    first_log = Path(trials[0]["episode_dir"]) / "kernel.out"
    initial = describe(first_log, graph, centers, refuge)
    if initial["hp"] <= 0 or initial["buriedness"] <= 0 or not all(initial["stages"].values()):
        raise ValueError(f"invalid rescue start in {folder}")
    if initial["stages"]["transport"]["source"] != config["case"]["civilian"]:
        raise ValueError(f"unexpected civilian position in {folder}")
    return {
        "case": config["case_id"],
        "map": config["map"],
        "seed": config["case"]["seed"],
        "sha256": config["sha256"],
        "initial": initial,
        "trials": [{key: row[key] for key in ("policy", "run", "steps")} for row in trials],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps([check_case(folder) for folder in args.cases], indent=2))


if __name__ == "__main__":
    main()
