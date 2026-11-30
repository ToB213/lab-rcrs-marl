"""Compare road-task assignment by the ambulance's actual arrival."""

import argparse
import json
import re
from collections import deque
from pathlib import Path
from xml.etree import ElementTree as ET

from cross_map import GML, RCR, centroids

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


def run(env, policy, seed, graph, centers):
    env.reset(seed=seed)
    start, casualty = rescue_state(env, env.warmup)
    assert casualty == TARGET and start != TARGET
    positions = env.state()[:2]
    index = {road: i for i, road in enumerate(env.road_ids)}
    initial = dict(zip(env.road_ids, env.state()[2:].tolist(), strict=True))
    assert all(initial[target] > 0 for target in PRIORITY)
    assert not reachable(graph, start, TARGET, initial)
    assignments = dict(
        zip(env.agents, sorted(PRIORITY, key=lambda x: x != positions[0]), strict=True)
    )
    trace = []
    opened = arrived = None
    while env.agents:
        before = env.state()
        open_tasks = [road for road in PRIORITY if before[2 + index[road]] > 0]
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
            elif policy == "split":
                options = [road for road in open_tasks if road == assignments[agent]]
            else:
                options = open_tasks
            targets[agent] = options[0] if options else None
        actions = {
            agent: index[target] if target is not None else len(index)
            for agent, target in targets.items()
        }
        _, _, _, _, info = env.step(actions)
        tick = info["police_0"]["timestep"]
        state = env.state()
        roads = dict(zip(env.road_ids, state[2:].tolist(), strict=True))
        position, casualty = rescue_state(env, tick)
        assert casualty == TARGET
        if opened is None and reachable(graph, start, TARGET, roads):
            opened = tick
        if arrived is None and position == casualty:
            arrived = tick
        trace.append(
            {
                "timestep": tick,
                "targets": targets,
                "ambulance_position": position,
                "civilian_position": casualty,
                "critical_blockades": {road: roads[road] for road in PRIORITY},
                "duplicate": targets["police_0"] is not None
                and targets["police_0"] == targets["police_1"],
                "cleared": sum(count > 0 and roads[road] == 0 for road, count in initial.items()),
            }
        )
    return {
        "policy": policy,
        "seed": seed,
        "run": env.episode.name,
        "path_open_step": opened,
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
            for policy in ("split", "independent", "nearest"):
                result = run(env, policy, args.seed, graph, centers)
                out.write(json.dumps(result) + "\n")
                out.flush()
                summary = {key: value for key, value in result.items() if key != "trace"}
                print(json.dumps(summary), flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    main()
