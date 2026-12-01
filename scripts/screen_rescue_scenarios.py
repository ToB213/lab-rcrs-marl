"""Screen ordered rescue candidates at warmup without running policy actions."""

import argparse
import hashlib
import json
from pathlib import Path

from audit_rescue_access import describe

from rcrs_marl.environment import EpisodeFailure, RCRSEnv
from rcrs_marl.simulation.map_geometry import read_map_geometry
from rcrs_marl.simulation.scenario import write_rescue_chain_scenario


def screen(workspace, output, case, action_timeout, steps):
    map_file = workspace / "server/maps" / case["map"] / "map/map.gml"
    graph, centers = read_map_geometry(map_file)
    write_rescue_chain_scenario(map_file, output, case)
    env = RCRSEnv(
        workspace,
        steps=steps,
        learning=True,
        map_dir=output,
        action_timeout=action_timeout,
        ambulance_target=case["civilian"],
        transport_refuge=case["refuge"],
        shared_road_state=True,
    )
    record = {
        "case": case,
        "sha256": {
            name: hashlib.sha256((output / name).read_bytes()).hexdigest()
            for name in ("map.gml", "scenario.xml")
        },
    }
    try:
        env.reset(seed=case["seed"])
        state = describe(env.stdout, graph, centers, case["refuge"], env.warmup)
    except (EpisodeFailure, OSError, ValueError) as error:
        record.update(status="execution_error", reason=type(error).__name__, error=str(error))
    else:
        record["initial"] = state
        if state["stages"]["transport"] is None:
            reason = "no_transport_path"
        elif state["stages"]["transport"]["source"] != case["civilian"]:
            reason = "civilian_position_changed"
        elif not all(state["stages"].values()):
            reason = "no_ingress_path"
        elif state["hp"] <= 0:
            reason = "civilian_not_alive"
        elif state["buriedness"] <= 0:
            reason = "civilian_not_buried"
        else:
            reason = None
        record.update(status="eligible" if reason is None else "ineligible", reason=reason)
    finally:
        env.close()
    if env.episode is not None:
        record.update(run=env.episode.name, episode_dir=str(env.episode))
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("workspace", "manifest", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--action-timeout", type=int, default=20)
    parser.add_argument("--steps", type=int, default=300)
    args = parser.parse_args()
    cases = json.loads(args.manifest.read_text())
    ids = [case["id"] for case in cases]
    if not ids or len(ids) != len(set(ids)):
        parser.error("manifest must contain cases with distinct IDs")
    if args.steps < 1 or args.action_timeout < 1:
        parser.error("steps and action timeout must be positive")
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "resolved.json").write_text(
        json.dumps(
            {"cases": cases, "steps": args.steps, "action_timeout": args.action_timeout}, indent=2
        )
        + "\n"
    )
    with (args.output / "screen.jsonl").open("w") as log:
        for index, case in enumerate(cases, start=1):
            folder = args.output / f"case-{index:04}"
            folder.mkdir()
            row = screen(args.workspace, folder, case, args.action_timeout, args.steps)
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(case["id"], row["status"], row["reason"], flush=True)


if __name__ == "__main__":
    main()
