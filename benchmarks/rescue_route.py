"""Route-based police baselines for a fixed ambulance objective."""

import heapq
import math


def route_blockers(graph, centers, roads, costs, source, target):
    """Rank known blockades on the lowest-cost route, including its origin."""
    frontier = [(0.0, int(source))]
    best = {source: 0.0}
    previous = {source: None}
    while frontier:
        cost, current = heapq.heappop(frontier)
        if cost != best[current]:
            continue
        if current == target:
            path = []
            while current is not None:
                path.append(current)
                current = previous[current]
            return [road for road in reversed(path) if roads.get(road, 0) > 0]
        for neighbor in sorted(graph.get(current, ())):
            if neighbor not in centers:
                continue
            # Work and distance are heuristic proxies, not simulator travel times.
            work = costs.get(neighbor, 0)
            if work < 0:
                work = 15
            distance = math.dist(centers[current], centers[neighbor])
            score = cost + distance + 2 * work
            if score < best.get(neighbor, math.inf):
                best[neighbor] = score
                previous[neighbor] = current
                heapq.heappush(frontier, (score, neighbor))
    return [source] if roads.get(source, 0) > 0 else []


def assign_route(agents, positions, priorities, centers, *, coordinated):
    if not priorities:
        return dict.fromkeys(agents)
    if not coordinated or len(priorities) == 1:
        return dict.fromkeys(agents, priorities[0])
    first = tuple(priorities[:2])
    assignment = min(
        (first, first[::-1]),
        key=lambda pair: sum(
            math.dist(centers[position], centers[road])
            for position, road in zip(positions, pair, strict=True)
        ),
    )
    return dict(zip(agents, assignment, strict=True))
