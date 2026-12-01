"""Inventory RCRS road networks without running a scenario."""

import argparse
import hashlib
import json
from itertools import combinations
from math import dist, exp, log, sqrt
from pathlib import Path
from xml.etree import ElementTree

from rcrs_marl.simulation.map_geometry import GML, RCR, read_map_geometry


def components_and_bridges(graph):
    """Find component sizes and bridges in an undirected graph."""
    entered = {}
    low = {}
    components = 0
    largest = set()
    bridges = 0
    for root in graph:
        if root in entered:
            continue
        components += 1
        component = {root}
        entered[root] = low[root] = len(entered)
        stack = [(root, None, iter(graph[root]))]
        while stack:
            node, parent, neighbors = stack[-1]
            neighbor = next(neighbors, None)
            if neighbor is None:
                stack.pop()
                if parent is not None:
                    low[parent] = min(low[parent], low[node])
                    bridges += low[node] > entered[parent]
            elif neighbor not in entered:
                entered[neighbor] = low[neighbor] = len(entered)
                component.add(neighbor)
                stack.append((neighbor, node, iter(graph[neighbor])))
            elif neighbor != parent:
                low[node] = min(low[node], entered[neighbor])
        if len(component) > len(largest):
            largest = component
    return components, largest, bridges


def describe_map(path):
    data = path.read_bytes()
    root = ElementTree.fromstring(data)
    roads = {int(item.attrib[GML + "id"]) for item in root.iter(RCR + "road")}
    if not roads:
        raise ValueError(f"no roads in {path}")
    buildings = {int(item.attrib[GML + "id"]) for item in root.iter(RCR + "building")}
    adjacency, centers = read_map_geometry(path)
    graph = {road: set() for road in sorted(roads)}
    for road, neighbors in graph.items():
        for neighbor in (adjacency[road] & roads) - {road}:
            neighbors.add(neighbor)
            graph[neighbor].add(road)
    components, main_component, bridges = components_and_bridges(graph)
    edge_count = sum(map(len, graph.values())) // 2
    x, y = zip(*(centers[road] for road in roads), strict=True)
    topology = [[road, sorted(neighbors)] for road, neighbors in graph.items()]
    return {
        "map": path.parent.parent.name,
        "map_sha256": hashlib.sha256(data).hexdigest(),
        "road_graph_id_sha256": hashlib.sha256(json.dumps(topology).encode()).hexdigest(),
        "roads": len(roads),
        "buildings": len(buildings),
        "road_extent_m": [(max(x) - min(x)) / 1000, (max(y) - min(y)) / 1000],
        "components": components,
        "largest_component_roads": len(main_component),
        "buildings_adjacent_to_largest_component": sum(
            bool(adjacency[building] & main_component) for building in buildings
        ),
        "edges": edge_count,
        "mean_degree": 2 * edge_count / len(roads),
        "bridge_fraction": bridges / edge_count if edge_count else None,
    }


def comparable_pairs(rows):
    """Screen for similar size and report an exploratory structural distance."""
    pairs = []
    for left, right in combinations(rows, 2):
        roads = abs(log(left["roads"] / right["roads"]))
        extent = abs(
            log(dist([0, 0], left["road_extent_m"]) / dist([0, 0], right["road_extent_m"]))
        )
        if max(roads, extent) > log(1.5):
            continue
        if left["bridge_fraction"] is None or right["bridge_fraction"] is None:
            continue
        # Mean degree is on a roughly two-unit scale across these maps.
        degree_delta = (left["mean_degree"] - right["mean_degree"]) / 2
        bridge_delta = left["bridge_fraction"] - right["bridge_fraction"]
        pairs.append(
            {
                "maps": [left["map"], right["map"]],
                "road_count_ratio": round(exp(roads), 4),
                "extent_ratio": round(exp(extent), 4),
                "screening_distance": round(sqrt(degree_delta**2 + bridge_delta**2), 4),
            }
        )
    return sorted(pairs, key=lambda pair: pair["screening_distance"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("maps_dir", type=Path)
    args = parser.parse_args()
    paths = sorted(args.maps_dir.glob("*/map/map.gml"))
    if not paths:
        parser.error("no */map/map.gml files found")
    rows = [describe_map(path) for path in paths]
    print(json.dumps({"maps": rows, "comparable_pairs": comparable_pairs(rows)}, indent=2))


if __name__ == "__main__":
    main()
