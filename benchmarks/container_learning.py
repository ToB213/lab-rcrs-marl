"""Verify local parity, persistent reset, batched MAPPO and failure isolation."""

import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.learning.mappo import MAPPO, update
from rcrs_marl.learning.parallel import collect_batch
from rcrs_marl.learning.road_task import RewardWeights, RoadTask
from rcrs_marl.simulation.container import ContainerEnv


def parity(local, worker, weights):
    def trace(env):
        env.reset(seed=1023)
        task = RoadTask(env, weights)
        count = len(env.road_ids)
        snapshots = []
        for n in range(3):
            before = env.state()
            mask = task.features(before)[1]
            actions = dict.fromkeys(env.agents, count)
            actions["police_0"] = env.road_ids.index(912) if n == 0 else count
            env.step(actions)
            after = env.state()
            snapshots.append((before, mask, after, task.reward(before, after)))
        return snapshots

    with ThreadPoolExecutor(max_workers=2) as pool:
        left, right = pool.map(trace, (local, worker))
    assert local.road_ids == worker.road_ids
    assert set(local.road_edges) == set(worker.road_edges)
    for a, b in zip(left, right, strict=True):
        np.testing.assert_array_equal(a[0], b[0])
        assert torch.equal(a[1], b[1])
        np.testing.assert_array_equal(a[2], b[2])
        assert a[3] == b[3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--image", default="rcrs-marl-worker:learning")
    args = parser.parse_args()
    torch.set_num_threads(1)
    torch.manual_seed(42)
    weights = RewardWeights()
    local = RCRSEnv(args.workspace, steps=3, learning=True)
    check = ContainerEnv(args.image, args.logs / "parity", steps=3, learning=True)
    workers = [
        ContainerEnv(args.image, args.logs / str(i), steps=5, learning=True, persistent=True)
        for i in range(2)
    ]
    model = MAPPO()
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)
    try:
        parity(local, check, weights)
        print(
            json.dumps(
                {
                    "parity_steps": 3,
                    "road_ids": len(local.road_ids),
                    "road_edges": len(local.road_edges),
                }
            ),
            flush=True,
        )
    finally:
        local.close()
        check.close()
    try:
        names = ids = None
        for label in ("first", "persistent", "fault", "recovery"):
            start = time.monotonic()
            reset_seconds = None

            def ready(start=start):
                nonlocal reset_seconds
                reset_seconds = time.monotonic() - start

            def fault(envs, active, label=label):
                if label == "fault" and 0 in active and len(active[0][1]) == 1:
                    subprocess.run(
                        ["docker", "kill", envs[0].name],
                        capture_output=True,
                        check=True,
                        timeout=10,
                    )

            complete, failed = collect_batch(
                workers,
                model,
                weights,
                1023,
                on_reset=ready,
                on_step=fault,
            )
            assert set(complete) == ({1} if label == "fault" else {0, 1})
            assert set(failed) == ({0} if label == "fault" else set())
            assert all(len(rows) == 5 for rows, _ in complete.values())
            if label == "first":
                names = [env.name for env in workers]
                ids = [env.episode_id for env in workers]
            elif label == "persistent":
                assert names == [env.name for env in workers]
                assert all(a != b.episode_id for a, b in zip(ids, workers, strict=True))
            elif label == "recovery":
                assert workers[0].name != names[0] and workers[1].name == names[1]
            before = {name: value.detach().clone() for name, value in model.named_parameters()}
            metrics = update(model, optimizer, list(complete.values()))
            assert any(
                not torch.equal(before[name], value)
                for name, value in model.named_parameters()
                if name.startswith("actor.")
            )
            assert any(
                not torch.equal(before[name], value)
                for name, value in model.named_parameters()
                if name.startswith("critic.")
            )
            print(
                json.dumps(
                    {
                        "round": label,
                        "reset_seconds": reset_seconds,
                        "complete": sorted(complete),
                        "failed": sorted(failed),
                        **metrics,
                    }
                ),
                flush=True,
            )
    finally:
        for env in workers:
            env.close()


if __name__ == "__main__":
    main()
