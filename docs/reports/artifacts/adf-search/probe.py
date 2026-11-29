"""Append to a scratch copy of SampleSearch to compare candidate-selection algorithms."""

import heapq
import json
import os
import time
from itertools import count

_original_calculate = SampleSearch.calculate


def one_search(planner, source, candidates):
    ranks = {ident: i for i, ident in enumerate(candidates)}
    sequence = count()
    queue = [(0.0, next(sequence), source)]
    distances = {source: 0.0}
    result = None
    best = float("inf")
    while queue:
        cost, _, node = heapq.heappop(queue)
        if cost > best:
            break
        if cost != distances[node]:
            continue
        if node in ranks and (result is None or ranks[node] < ranks[result]):
            result, best = node, cost
        for neighbor in planner._graph.get(node, ()):
            distance = cost + planner.distance(node, neighbor)
            if distance <= best and distance < distances.get(neighbor, float("inf")):
                distances[neighbor] = distance
                heapq.heappush(queue, (distance, next(sequence), neighbor))
    return result


def profiled_calculate(self):
    source = self._agent_info.get_position_entity_id()
    candidates = tuple(self._unreached_building_ids)
    planner = self._path_planning
    if source is None or not candidates:
        return _original_calculate(self)

    if os.environ.get("RCRS_ONE_SEARCH") == "1":
        self._result = one_search(planner, source, candidates)
        return self

    calls = 0
    original_path = planner.get_path

    def counted_path(*args, **kwargs):
        nonlocal calls
        calls += 1
        return original_path(*args, **kwargs)

    planner.get_path = counted_path
    start = time.perf_counter()
    try:
        result = _original_calculate(self)
    finally:
        elapsed = time.perf_counter() - start
        planner.get_path = original_path
    start = time.perf_counter()
    selected = one_search(planner, source, candidates)
    optimized = time.perf_counter() - start
    print("ADF_SEARCH_PROFILE " + json.dumps({
        "agent": str(self._agent_info.get_entity_id()),
        "step": self._agent_info.get_time(),
        "source": str(source),
        "candidates": len(candidates),
        "astar_calls": calls,
        "current_seconds": elapsed,
        "one_search_seconds": optimized,
        "current_target": None if self._result is None else str(self._result),
        "one_search_target": None if selected is None else str(selected),
        "same_target": selected == self._result,
    }), flush=True)
    return result


SampleSearch.calculate = profiled_calculate
