"""Verify road clearing, extrication and refuge transport on a prepared RCRS map."""

import argparse
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path

from cross_map import centroids
from rescue_coordination import adjacency, police_activity
from rescue_route import assign_route, route_blockers

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.simulation.scenario import write_scenario


def states(env):
    return {
        int(fields[1]): list(map(int, fields[2:]))
        for line in env.stdout.read_text().splitlines()
        if line.startswith("RCRS_CHAIN ")
        for fields in [line.split()]
    }


def episode(env, case, graph, centers, policy):
    env.reset(seed=case["seed"])
    indices = {road: index for index, road in enumerate(env.road_ids)}
    trace = []
    tick = env.warmup
    if states(env)[tick][4] <= 0:
        raise RuntimeError("the rescue chain requires a buried civilian after warmup")
    while env.agents:
        fire, ambulance_id, ambulance, civilian, buried, hp = states(env)[tick]
        costs, _ = police_activity(env, tick)
        observations = env.state()
        roads = dict(zip(env.road_ids, observations[2:].tolist(), strict=True))
        if civilian == case["refuge"] or policy == "wait":
            priorities = []
        else:
            source, target = (
                (ambulance, case["refuge"])
                if civilian == ambulance_id
                else (fire if buried else ambulance, case["civilian"])
            )
            priorities = route_blockers(graph, centers, roads, costs, source, target)
            if policy == "lookahead" and civilian != ambulance_id and len(priorities) < 2:
                transport = route_blockers(
                    graph, centers, roads, costs, case["civilian"], case["refuge"]
                )
                priorities = list(dict.fromkeys([*priorities, *transport]))
        targets = assign_route(env.agents, observations[:2], priorities, centers, coordinated=True)
        if policy == "nearest" and civilian != case["refuge"]:
            targets = {
                agent: min(
                    (road for road in roads if roads[road] > 0),
                    key=lambda road: (math.dist(centers[road], centers[observations[i]]), road),
                    default=None,
                )
                for i, agent in enumerate(env.agents)
            }
        trace.append(
            {
                "timestep": tick,
                "fire": fire,
                "ambulance": ambulance,
                "ambulance_id": ambulance_id,
                "civilian": civilian,
                "buried": buried,
                "hp": hp,
                "targets": targets,
                "priorities": priorities,
                "origin_cost": costs[case["fire"]],
            }
        )
        _, _, _, _, info = env.step(
            {
                agent: indices[road] if road is not None else len(indices)
                for agent, road in targets.items()
            }
        )
        tick = info["police_0"]["timestep"]
    fire, ambulance_id, ambulance, civilian, buried, hp = states(env)[tick]
    trace.append(
        {
            "timestep": tick,
            "fire": fire,
            "ambulance": ambulance,
            "ambulance_id": ambulance_id,
            "civilian": civilian,
            "buried": buried,
            "hp": hp,
        }
    )
    return {"policy": policy, "run": env.episode.name, "trace": trace}


def write_json_line(stream, record):
    stream.write(json.dumps(record) + "\n")
    stream.flush()


def file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def summarize(result, refuge, warmup):
    trace = result["trace"]
    first_unload = next((state for state in trace if state["civilian"] == refuge), None)
    return {
        "steps": trace[-1]["timestep"] - warmup,
        "unload_step": None if first_unload is None else first_unload["timestep"] - warmup,
        "live_unload": first_unload is not None and first_unload["hp"] > 0,
        "final_hp": trace[-1]["hp"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("workspace", "manifest", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--steps", type=int, default=160)
    parser.add_argument("--map", default="test")
    parser.add_argument("--action-timeout", type=int, default=3)
    parser.add_argument(
        "--policies",
        nargs="+",
        choices=("wait", "route", "nearest", "lookahead"),
        default=("wait", "route", "nearest"),
    )
    parser.add_argument("--shared-road-state", action="store_true")
    parser.add_argument("--split", choices=("development", "train", "evaluation"))
    args = parser.parse_args()
    case = json.loads(args.manifest.read_text())
    args.output.mkdir(parents=True, exist_ok=False)
    map_file = args.workspace / "server/maps" / args.map / "map/map.gml"
    write_scenario(
        map_file,
        args.output,
        {
            "civilian": [case["civilian"]],
            "ambulanceteam": [case["ambulance"]],
            "firebrigade": [case["fire"]],
            "policeforce": case["police"],
            "refuge": [case["refuge"]],
        },
    )
    graph, centers = adjacency(map_file), centroids(map_file)
    source = Path(__file__).resolve().parents[1]
    version = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=source,
        capture_output=True,
        text=True,
        check=False,
    )
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=source,
        capture_output=True,
        text=True,
        check=False,
    )
    config = {
        "format_version": 1,
        "map": args.map,
        "case_id": case.get("id", args.manifest.stem),
        "split": args.split or case.get("split", "unspecified"),
        "case": case,
        "manifest": str(args.manifest.resolve()),
        "runtime": str(args.workspace.resolve()),
        "steps": args.steps,
        "action_timeout": args.action_timeout,
        "policies": args.policies,
        "shared_road_state": args.shared_road_state,
        "trace_routes": os.environ.get("RCRS_TRACE_AMBULANCE") == "1",
        "git_commit": version.stdout.strip() or None,
        "git_dirty": bool(status.stdout.strip()) if status.returncode == 0 else None,
        "sha256": {name: file_sha256(args.output / name) for name in ("map.gml", "scenario.xml")},
    }
    (args.output / "resolved.json").write_text(json.dumps(config, indent=2) + "\n")
    with (
        (args.output / "chain.jsonl").open("w") as log,
        (args.output / "trials.jsonl").open("w") as trials,
    ):
        for policy in args.policies:
            env = RCRSEnv(
                args.workspace,
                steps=args.steps,
                learning=True,
                map_dir=args.output,
                action_timeout=args.action_timeout,
                ambulance_target=case["civilian"],
                transport_refuge=case["refuge"],
                shared_road_state=args.shared_road_state,
            )
            record = {
                "map": config["map"],
                "case_id": config["case_id"],
                "split": config["split"],
                "seed": case["seed"],
                "policy": policy,
            }
            try:
                result = episode(env, case, graph, centers, policy)
                write_json_line(log, result)
                record.update(status="completed", **summarize(result, case["refuge"], env.warmup))
                print(policy, result["run"], result["trace"][-1], flush=True)
            except (Exception, KeyboardInterrupt) as error:
                record.update(
                    status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                    error_type=type(error).__name__,
                    error=str(error),
                )
                raise
            finally:
                if path := getattr(env, "episode", None):
                    record.update(run=path.name, episode_dir=str(path))
                try:
                    write_json_line(trials, record)
                finally:
                    env.close()


if __name__ == "__main__":
    main()
