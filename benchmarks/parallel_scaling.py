"""Measure persistent container rollout scaling at fixed episode and step counts."""

import argparse
import json
import subprocess
import threading
import time
from pathlib import Path

import torch

from rcrs_marl.learning.mappo import MAPPO
from rcrs_marl.learning.parallel import collect_batch
from rcrs_marl.learning.road_task import RewardWeights
from rcrs_marl.simulation.container import ContainerEnv


def mib(value):
    value = value.strip()
    for unit, factor in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 1024**2)):
        if value.endswith(unit):
            return float(value[: -len(unit)]) * factor
    raise ValueError(value)


def sample_usage(envs, stop, records):
    while not stop.is_set():
        names = [env.name for env in envs if env.process is not None]
        if len(names) == len(envs):
            result = subprocess.run(
                ["docker", "stats", "--no-stream", "--format", "{{json .}}", *names],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            rows = [json.loads(line) for line in result.stdout.splitlines()]
            if len(rows) == len(names) and all(row["MemUsage"] for row in rows):
                records.append(
                    (
                        sum(float(row["CPUPerc"].rstrip("%")) for row in rows),
                        sum(mib(row["MemUsage"].split("/")[0]) for row in rows),
                    )
                )
        stop.wait(0.1)


def measure(image, output, workers, episodes, steps):
    torch.manual_seed(42)
    model = MAPPO().eval()
    envs = [
        ContainerEnv(image, output / str(i), steps=steps, learning=True, persistent=True)
        for i in range(workers)
    ]
    records = []
    stop = threading.Event()
    monitor = threading.Thread(target=sample_usage, args=(envs, stop, records), daemon=True)
    monitor.start()
    start = time.monotonic()
    resets, compute = [], []
    try:
        for _ in range(episodes // workers):
            later = time.monotonic()

            def ready(start=later):
                resets.append(time.monotonic() - start)

            complete, failed = collect_batch(envs, model, RewardWeights(), 1023, on_reset=ready)
            if failed:
                raise RuntimeError(f"workers failed: {failed}")
            assert len(complete) == workers and all(
                len(rows) == steps for rows, _ in complete.values()
            )
            compute.append(time.monotonic() - later - resets[-1])
        elapsed = time.monotonic() - start
    finally:
        stop.set()
        monitor.join(timeout=16)
        for env in envs:
            env.close()
    if not records:
        raise RuntimeError("no resource samples")
    return {
        "workers": workers,
        "episodes": episodes,
        "steps": episodes * steps,
        "elapsed_seconds": elapsed,
        "first_reset_seconds": resets[0],
        "warm_reset_seconds": resets[1:],
        "rollout_seconds": sum(compute),
        "steps_per_second": episodes * steps / elapsed,
        "active_steps_per_second": episodes * steps / sum(compute),
        "sampled_peak_cpu_percent": max(cpu for cpu, _ in records),
        "sampled_peak_memory_mib": max(mem for _, mem in records),
        "samples": len(records),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--image", default="rcrs-marl-worker:phase3")
    parser.add_argument("--episodes", type=int, default=8)
    parser.add_argument("--steps", type=int, default=12)
    args = parser.parse_args()
    if args.episodes < 8 or args.episodes % 8 or args.steps < 1:
        parser.error("episodes must be a positive multiple of 8; steps must be positive")
    torch.set_num_threads(1)
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "metrics.jsonl").open("w") as stream:
        for workers in (1, 2, 4, 8):
            row = measure(
                args.image, args.output / str(workers), workers, args.episodes, args.steps
            )
            print(json.dumps(row), flush=True)
            stream.write(json.dumps(row) + "\n")
            stream.flush()


if __name__ == "__main__":
    main()
