"""Shared candidate actor and centralized critic for the RCRS task."""

from dataclasses import dataclass

import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical


@dataclass(frozen=True)
class RewardWeights:
    clearance: float = 1.0
    connectivity: float = 0.25
    time: float = 0.01


class RoadTask:
    def __init__(self, env, weights):
        self.env = env
        self.weights = weights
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
            features = np.zeros((len(roads) + 2, 7), dtype=np.float32)
            features[:-2, :4] = base[:, [0, 1, 2 + role, 3 - role]]
            features[:-2, 4] = np.arange(len(roads)) == previous
            if previous is not None:
                features[-2, :4] = features[previous, :4]
            features[-2, 5] = 1
            features[-1, 6] = 1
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


class MAPPO(nn.Module):
    def __init__(self):
        super().__init__()
        self.actor = nn.Sequential(nn.Linear(7, 32), nn.Tanh(), nn.Linear(32, 1))
        self.state_encoder = nn.Sequential(nn.Linear(4, 32), nn.Tanh())
        self.critic = nn.Sequential(nn.Linear(32, 32), nn.Tanh(), nn.Linear(32, 1))

    def policy(self, candidates, masks):
        logits = self.actor(candidates).squeeze(-1)
        return Categorical(logits=logits.masked_fill(~masks, -torch.inf))

    def value(self, state):
        return self.critic(self.state_encoder(state).mean(dim=-2)).squeeze(-1)


@dataclass
class Transition:
    candidates: torch.Tensor
    masks: torch.Tensor
    state: torch.Tensor
    actions: torch.Tensor
    old_log_prob: torch.Tensor
    value: torch.Tensor
    reward: float
    terminal: bool


@torch.no_grad()
def rollout(env, model, weights, seed, policy):
    env.reset(seed=seed)
    task = RoadTask(env, weights)
    transitions = []
    total = 0.0
    cleared = edges = 0
    while env.agents:
        before = env.state()
        candidates, masks, state = task.features(before)
        dist = model.policy(candidates, masks)
        if policy == "random":
            actions = Categorical(probs=masks.float()).sample()
        elif policy == "greedy":
            actions = dist.logits.argmax(-1)
        else:
            actions = dist.sample()
        old_log_prob = dist.log_prob(actions)
        value = model.value(state) if policy == "train" else torch.tensor(0.0)
        _, _, terminated, _, _ = env.step(task.translate(actions))
        terminal = all(terminated.values())
        reward, complete, improved = task.reward(before, env.state())
        transitions.append(
            Transition(candidates, masks, state, actions, old_log_prob, value, reward, terminal)
        )
        total += reward
        cleared += complete
        edges += improved
    bootstrap = float(model.value(task.features(env.state())[2])) if policy == "train" else 0.0
    return transitions, bootstrap, {"return": total, "cleared": cleared, "open_edges": edges}


def update(model, optimizer, episodes, *, epochs=4, gamma=0.99, gae=0.95):
    samples, advantages, returns = [], [], []
    for transitions, bootstrap in episodes:
        current = 0.0
        next_value = bootstrap
        for row in reversed(transitions):
            value = float(row.value)
            continuation = 1.0 - row.terminal
            delta = row.reward + gamma * next_value * continuation - value
            current = delta + gamma * gae * continuation * current
            samples.append(row)
            advantages.append(current)
            returns.append(current + value)
            next_value = value
    advantage = torch.tensor(advantages)
    advantage = ((advantage - advantage.mean()) / (advantage.std(unbiased=False) + 1e-8))[:, None]
    target = torch.tensor(returns)
    candidates, masks, state, actions, old_log_prob = (
        torch.stack([getattr(row, field) for row in samples])
        for field in ("candidates", "masks", "state", "actions", "old_log_prob")
    )
    for _ in range(epochs):
        dist = model.policy(candidates, masks)
        ratio = (dist.log_prob(actions) - old_log_prob).exp()
        actor_loss = -torch.minimum(ratio * advantage, ratio.clamp(0.8, 1.2) * advantage).mean()
        critic_loss = (model.value(state) - target).square().mean()
        entropy = dist.entropy().mean()
        loss = actor_loss + 0.5 * critic_loss - 0.01 * entropy
        if not torch.isfinite(loss):
            raise FloatingPointError("non-finite MAPPO loss")
        optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 0.5)
        optimizer.step()
    return {
        "actor_loss": float(actor_loss.detach()),
        "critic_loss": float(critic_loss.detach()),
        "entropy": float(entropy.detach()),
    }
