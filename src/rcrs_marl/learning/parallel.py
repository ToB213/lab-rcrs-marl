"""Collect on-policy episodes with one batched forward pass per active group."""

from concurrent.futures import ThreadPoolExecutor

import torch

from rcrs_marl.learning.mappo import Transition
from rcrs_marl.learning.road_task import RoadTask
from rcrs_marl.simulation.environment import EpisodeFailure


@torch.no_grad()
def collect_batch(envs, model, weights, seed, *, on_reset=None, on_step=None):
    """Return completed rollouts by slot and separately report failed slots."""
    active = {}
    complete, failed = {}, {}
    with ThreadPoolExecutor(max_workers=len(envs)) as pool:
        starts = {i: pool.submit(env.reset, seed=seed) for i, env in enumerate(envs)}
        for i, future in starts.items():
            try:
                future.result()
                active[i] = (RoadTask(envs[i], weights), [])
            except EpisodeFailure as error:
                failed[i] = str(error)
        if on_reset:
            on_reset()
        while active:
            slots = list(active)
            states = [envs[i].state() for i in slots]
            candidates, masks, critic = map(
                torch.stack,
                zip(
                    *(active[i][0].features(state) for i, state in zip(slots, states, strict=True)),
                    strict=True,
                ),
            )
            distribution = model.policy(candidates, masks)
            actions = distribution.sample()
            log_prob = distribution.log_prob(actions)
            values = model.value(critic)
            pending = {}
            for row, i in enumerate(slots):
                task, _ = active[i]
                pending[i] = pool.submit(envs[i].step, task.translate(actions[row]))
            for row, i in enumerate(slots):
                task, transitions = active[i]
                env = envs[i]
                try:
                    _, _, terminated, _, _ = pending[i].result()
                except EpisodeFailure as error:
                    failed[i] = str(error)
                    del active[i]
                    continue
                reward, _, _ = task.reward(states[row], env.state())
                transitions.append(
                    Transition(
                        candidates[row],
                        masks[row],
                        critic[row],
                        actions[row],
                        log_prob[row],
                        values[row],
                        reward,
                        all(terminated.values()),
                    )
                )
                if not env.agents:
                    bootstrap = float(model.value(task.features(env.state())[2]))
                    complete[i] = transitions, bootstrap
                    del active[i]
            if on_step:
                on_step(envs, active)
    return complete, failed
