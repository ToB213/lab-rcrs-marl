"""Road task features, action masks and team reward."""

from dataclasses import dataclass

import numpy as np
import torch


@dataclass(frozen=True)
class RewardWeights:
    clearance: float = 1.0
    connectivity: float = 0.25
    time: float = 0.01


class RoadTask:
    def __init__(self, env, weights, *, distance_mode=None, centers=None):
        self.env = env
        self.weights = weights
        self.distance_mode = distance_mode
        self.centers = centers
        if distance_mode == "straight":
            self.road_centers = np.array([centers[road] for road in env.road_ids])

        self.cleared = set()
        self.previous = [None, None]
        index = {road: n for n, road in enumerate(env.road_ids)}
        if not env.road_edges:
            raise ValueError("learning runtime requires the viewer road graph")
        self.edges = np.array([(index[a], index[b]) for a, b in env.road_edges])

    def features(self, state):
        positions, counts = state[:2], state[2:]
        roads = np.array(self.env.road_ids)
        available = counts > 0
        base = np.stack(
            [
                np.log1p(counts.clip(min=0)),
                counts < 0,
                roads == positions[0],
                roads == positions[1],
            ],
            axis=-1,
        ).astype(np.float32)
        candidates, masks = [], []
        for role, previous in enumerate(self.previous):
            features = np.zeros(
                (len(roads) + 2, 7 + (self.distance_mode is not None)), dtype=np.float32
            )
            features[:-2, :4] = base[:, [0, 1, 2 + role, 3 - role]]
            features[:-2, 4] = np.arange(len(roads)) == previous
            if previous is not None:
                features[-2, :4] = features[previous, :4]
            features[-2, 5] = 1
            features[-1, 6] = 1
            if self.distance_mode == "straight":
                origin = self.centers.get(positions[role])
                features[:-2, 7] = (
                    -1.0
                    if origin is None
                    else np.log1p(np.linalg.norm(self.road_centers - origin, axis=1) / 100)
                )
                if previous is not None:
                    features[-2, 7] = features[previous, 7]
            candidates.append(features)
            masks.append(np.r_[available, previous is not None and available[previous], True])
        return (
            torch.tensor(np.stack(candidates)),
            torch.tensor(np.stack(masks)),
            torch.tensor(base),
        )

    def translate(self, actions):
        count = len(self.env.road_ids)
        result = {}
        for i, agent in enumerate(self.env.agents):
            action = int(actions[i])
            if action < count:
                self.previous[i] = action
            result[agent] = self.previous[i] if action == count else min(action, count)
        return result

    def reward(self, before, after):
        old, new = before[2:], after[2:]
        opened = set(np.flatnonzero((old > 0) & (new == 0)).tolist())
        completions = opened - self.cleared
        self.cleared.update(opened)
        # A road-to-road edge is open under the MVP proxy if both endpoints
        # have a known zero blockade count.
        a, b = self.edges.T
        old_open = (old[a] == 0) & (old[b] == 0)
        new_open = (new[a] == 0) & (new[b] == 0)
        # Require known endpoints and a witnessed clearance, not first sighting.
        improved = int(((~old_open) & new_open & (old[a] >= 0) & (old[b] >= 0)).sum())
        reward = (
            len(completions) * self.weights.clearance
            + improved * self.weights.connectivity
            - self.weights.time
        )
        return reward, len(completions), improved
