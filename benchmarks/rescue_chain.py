"""Verify road clearing, extrication and refuge transport on the standard map."""

import argparse
import json
import math
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET

from cross_map import centroids
from rescue_coordination import adjacency, police_activity
from rescue_route import assign_route, route_blockers
from rescue_suite import NS

from rcrs_marl.environment import RCRSEnv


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
    args = parser.parse_args()
    case = json.loads(args.manifest.read_text())
    args.output.mkdir(parents=True, exist_ok=False)
    map_file = args.workspace / "server/maps" / args.map / "map/map.gml"
    shutil.copyfile(map_file, args.output / "map.gml")
    graph, centers = adjacency(map_file), centroids(map_file)
    root = ET.Element(f"{{{NS}}}scenario")
    for kind, positions in (
        ("civilian", [case["civilian"]]),
        ("ambulanceteam", [case["ambulance"]]),
        ("firebrigade", [case["fire"]]),
        ("policeforce", case["police"]),
        ("refuge", [case["refuge"]]),
    ):
        for position in positions:
            ET.SubElement(root, f"{{{NS}}}{kind}", {f"{{{NS}}}location": str(position)})
    ET.register_namespace("scenario", NS)
    ET.ElementTree(root).write(args.output / "scenario.xml", encoding="UTF-8", xml_declaration=True)
    with (args.output / "chain.jsonl").open("w") as log:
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
            try:
                result = episode(env, case, graph, centers, policy)
                log.write(json.dumps(result) + "\n")
                log.flush()
                print(policy, result["run"], result["trace"][-1], flush=True)
            finally:
                env.close()


if __name__ == "__main__":
    main()
