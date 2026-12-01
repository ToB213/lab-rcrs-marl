"""Measure route accessibility at the start of an archived rescue trial."""

import argparse
import heapq
import json
from math import dist
from pathlib import Path

from rcrs_marl.simulation.map_geometry import read_map_geometry


def initial_state(log, tick):
    records = {}
    for line in log.open():
        fields = line.split(maxsplit=4)
        if len(fields) < 3 or fields[1] != str(tick):
            continue
        if fields[0] in {"RCRS_STATE", "RCRS_REPAIR", "RCRS_CHAIN"}:
            records[fields[0]] = line.split()[2:]
        if len(records) == 3:
            break
    if len(records) != 3:
        raise ValueError(f"incomplete world state at tick {tick} in {log}")
    fire, _, ambulance, civilian, buried, hp = map(int, records["RCRS_CHAIN"])

    def pairs(encoded):
        return dict(tuple(map(int, item.split(":"))) for item in encoded.split(","))

    return (
        fire,
        ambulance,
        civilian,
        buried,
        hp,
        (
            pairs(records["RCRS_STATE"][1]),
            pairs(records["RCRS_REPAIR"][0]),
        ),
    )


def find_route(graph, centers, source, target, *, roads=None, costs=None, excluded=None):
    if source not in centers or target not in centers:
        return None
    priority = (0, 0, 0.0)
    distances = {source: priority}
    previous = {source: None}
    pending = [(priority, source)]
    while pending:
        score, node = heapq.heappop(pending)
        if distances[node] != score:
            continue
        if node == target:
            path = []
            while node is not None:
                path.append(node)
                node = previous[node]
            return score, path[::-1]
        for neighbor in sorted(graph[node]):
            if neighbor == excluded or neighbor not in centers:
                continue
            blocked = roads is not None and roads.get(neighbor, 0) > 0
            repair = costs.get(neighbor, 0) if blocked else 0
            next_score = (
                score[0] + blocked,
                score[1] + max(repair, 0),
                score[2] + dist(centers[node], centers[neighbor]),
            )
            if neighbor not in distances or next_score < distances[neighbor]:
                distances[neighbor] = next_score
                previous[neighbor] = node
                heapq.heappush(pending, (next_score, neighbor))
    return None


def measure_stage(graph, centers, roads, costs, source, target):
    clean = find_route(graph, centers, source, target)
    if clean is None:
        return None
    score, path = clean
    actual, _ = find_route(graph, centers, source, target, roads=roads, costs=costs)
    return {
        "source": source,
        "target": target,
        "distance_m": round(score[2], 2),
        "mandatory_roads": sum(
            find_route(graph, centers, source, target, excluded=node) is None
            for node in path[1:-1]
            if node in roads
        ),
        "shortest_path_blocked_roads": sum(roads.get(node, 0) > 0 for node in path[1:]),
        "minimum_blocked_roads": actual[0],
        "repair_cost_at_minimum_blockages": actual[1],
        "origin_blockades": roads.get(source, 0),
        "origin_repair_cost": costs.get(source, 0),
    }


def describe(log, graph, centers, refuge, tick=3):
    fire, ambulance, civilian, buried, hp, (roads, costs) = initial_state(log, tick)
    stages = (
        ("fire_ingress", fire, civilian),
        ("ambulance_ingress", ambulance, civilian),
        ("transport", civilian, refuge),
    )
    return {
        "tick": tick,
        "buriedness": buried,
        "hp": hp,
        "stages": {
            name: measure_stage(graph, centers, roads, costs, source, target)
            for name, source, target in stages
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map_file", type=Path)
    parser.add_argument("kernel_log", type=Path)
    parser.add_argument("refuge", type=int)
    parser.add_argument("--tick", type=int, default=3)
    args = parser.parse_args()
    graph, centers = read_map_geometry(args.map_file)
    print(json.dumps(describe(args.kernel_log, graph, centers, args.refuge, args.tick), indent=2))


if __name__ == "__main__":
    main()
