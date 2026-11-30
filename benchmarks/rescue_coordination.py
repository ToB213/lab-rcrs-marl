"""Compare road-task assignment by the ambulance's actual arrival."""

import argparse
import json
import math
import re
from collections import deque
from pathlib import Path
from xml.etree import ElementTree as ET

from cross_map import GML, RCR, centroids
from rescue_route import assign_route, route_blockers

from rcrs_marl.environment import RCRSEnv

TARGET = 940
PRIORITY = (912, 256)


def adjacency(path):
    graph = {}
    for entity in ET.parse(path).getroot().iter():
        if entity.tag not in (RCR + "road", RCR + "building"):
            continue
        graph[int(entity.attrib[GML + "id"])] = {
            int(edge.attrib[RCR + "neighbour"])
            for edge in entity.iter(GML + "directedEdge")
            if RCR + "neighbour" in edge.attrib
        }
    return graph


def reachable(graph, source, target, roads):
    frontier = deque([source])
    seen = {source}
    while frontier:
        current = frontier.popleft()
        if current == target:
            return True
        for dest in graph.get(current, ()):
            if dest not in seen and roads.get(dest, 0) == 0:
                seen.add(dest)
                frontier.append(dest)
    return False


def rescue_state(env, tick):
    matches = re.findall(r"^RCRS_RESCUE (\d+) (\S+) (\S+)$", env.stdout.read_text(), re.MULTILINE)
    for time, ambulance, civilian in reversed(matches):
        if int(time) == tick:
            return int(ambulance.split(":")[1]), int(civilian.split(":")[1])
    raise RuntimeError(f"missing rescue state at {tick}")


def police_activity(env, tick):
    output = env.stdout.read_text()
    costs = re.search(rf"^RCRS_REPAIR {tick} (\S+)$", output, re.MULTILINE)
    if costs is None:
        raise RuntimeError(f"missing road repair costs at {tick}")
    records = re.findall(rf"^RCRS_POLICE_COMMAND {tick} (\d+) (\S+) (.*)$", output, re.MULTILINE)
    return (
        {int(key): int(value) for key, value in (item.split(":") for item in costs[1].split(","))},
        [
            {"agent": int(agent), "kind": kind, "details": details}
            for agent, kind, details in records
        ],
    )


def choose_fixed(env, policy, centers, assignments, index, before, open_tasks):
    targets = {}
    for i, agent in enumerate(env.agents):
        if policy == "nearest":
            options = [road for road in env.road_ids if before[2 + index[road]] > 0]
            x, y = centers[before[i]]
            options.sort(
                key=lambda road: (
                    (centers[road][0] - x) ** 2 + (centers[road][1] - y) ** 2,
                    road,
                )
            )
        elif policy in ("split", "help"):
            options = [road for road in open_tasks if road == assignments[agent]]
            if policy == "help" and not options:
                options = open_tasks
        else:
            options = open_tasks
        targets[agent] = options[0] if options else None
    return targets


def run(env, policy, seed, graph, centers):
    target = env.ambulance_target
    env.reset(seed=seed)
    tracked = tuple(road for road in PRIORITY if road in env.road_ids)
    start, casualty = rescue_state(env, env.warmup)
    assert casualty == target and start != target
    positions = env.state()[:2]
    index = {road: i for i, road in enumerate(env.road_ids)}
    initial = dict(zip(env.road_ids, env.state()[2:].tolist(), strict=True))
    if policy in ("split", "independent", "help"):
        assert all(initial[target] > 0 for target in PRIORITY)
    initial_open = initial.get(start, 0) == 0 and reachable(graph, start, target, initial)
    order = (
        min(
            (PRIORITY, PRIORITY[::-1]),
            key=lambda pair: sum(
                math.dist(centers[position], centers[road])
                for position, road in zip(positions, pair, strict=True)
            ),
        )
        if len(tracked) == len(PRIORITY)
        else (None, None)
    )
    assignments = dict(zip(env.agents, order, strict=True))
    trace = []
    opened = env.warmup if reachable(graph, start, target, initial) else None
    arrived = None
    full_open = env.warmup if initial_open else None
    position = start
    costs, _ = police_activity(env, env.warmup)
    while env.agents:
        before = env.state()
        open_tasks = [road for road in tracked if before[2 + index[road]] > 0]
        priorities = []
        if policy in ("route-independent", "route-assigned", "route-split"):
            current_roads = dict(zip(env.road_ids, before[2:].tolist(), strict=True))
            if arrived is None:
                priorities = route_blockers(graph, centers, current_roads, costs, position, target)
            targets = assign_route(
                env.agents,
                before[:2],
                priorities,
                centers,
                coordinated=policy != "route-independent",
            )
            if policy == "route-split" and len(priorities) == 1:
                road = priorities[0]
                closest = min(
                    range(len(env.agents)),
                    key=lambda i: math.dist(centers[before[i]], centers[road]),
                )
                targets = {
                    agent: road if i == closest else None for i, agent in enumerate(env.agents)
                }
        else:
            targets = choose_fixed(env, policy, centers, assignments, index, before, open_tasks)
        actions = {
            agent: index[target] if target is not None else len(index)
            for agent, target in targets.items()
        }
        _, _, _, _, info = env.step(actions)
        tick = info["police_0"]["timestep"]
        state = env.state()
        roads = dict(zip(env.road_ids, state[2:].tolist(), strict=True))
        position, casualty = rescue_state(env, tick)
        assert casualty == target
        if opened is None and reachable(graph, start, target, roads):
            opened = tick
        if (
            full_open is None
            and roads.get(start, 0) == 0
            and reachable(graph, start, target, roads)
        ):
            full_open = tick
        if arrived is None and position == casualty:
            arrived = tick
        costs, commands = police_activity(env, tick)
        trace.append(
            {
                "timestep": tick,
                "targets": targets,
                "route_priorities": priorities,
                "origin_repair_cost": costs[start],
                "ambulance_road_blockades": roads.get(position),
                "ambulance_road_repair_cost": costs.get(position),
                "route_repair_costs": {road: costs[road] for road in priorities},
                "police_positions": state[:2].tolist(),
                "accepted_commands": commands,
                "critical_repair_costs": {road: costs[road] for road in tracked},
                "ambulance_position": position,
                "civilian_position": casualty,
                "critical_blockades": {road: roads[road] for road in tracked},
                "duplicate": targets["police_0"] is not None
                and targets["police_0"] == targets["police_1"],
                "cleared": sum(count > 0 and roads[road] == 0 for road, count in initial.items()),
            }
        )
    return {
        "policy": policy,
        "seed": seed,
        "initial_path_open": initial_open,
        "run": env.episode.name,
        "path_open_step": opened,
        "full_path_open_step": full_open,
        "arrival_step": arrived,
        "duplicate_steps": sum(x["duplicate"] for x in trace),
        "cleared_roads": trace[-1]["cleared"],
        "trace": trace,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("workspace", "map_dir", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--steps", type=int, default=40)
    parser.add_argument("--seed", type=int, default=1023)
    parser.add_argument(
        "--policies",
        nargs="+",
        choices=("split", "independent", "help", "nearest", "route-independent", "route-assigned"),
        default=("split", "independent", "help", "nearest"),
    )
    args = parser.parse_args()
    map_file = args.map_dir / "map.gml"
    graph = adjacency(map_file)
    centers = centroids(map_file)
    env = RCRSEnv(
        args.workspace,
        steps=args.steps,
        learning=True,
        map_dir=args.map_dir,
        ambulance_target=TARGET,
    )
    try:
        with args.output.open("x") as out:
            for policy in args.policies:
                result = run(env, policy, args.seed, graph, centers)
                out.write(json.dumps(result) + "\n")
                out.flush()
                summary = {key: value for key, value in result.items() if key != "trace"}
                print(json.dumps(summary), flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    main()
