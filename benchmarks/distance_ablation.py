"""Paired ablation of straight-line distance in the shared MAPPO actor."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import torch
from cross_map import evaluate

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.learning.mappo import MAPPO, rollout, update
from rcrs_marl.learning.road_task import RewardWeights
from rcrs_marl.simulation.map_geometry import centroids


def run(args):
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    weights = RewardWeights()
    maps = {
        "A": RCRSEnv(args.workspace, steps=args.steps, learning=True),
        "B": RCRSEnv(args.workspace, steps=args.steps, learning=True, map_dir=args.map_b),
    }
    centers = {name: centroids(env.map_dir / "map.gml") for name, env in maps.items()}
    with (output / "metrics.jsonl").open("w") as log:

        def emit(row):
            print(json.dumps(row), flush=True)
            log.write(json.dumps(row) + "\n")
            log.flush()

        for train_seed in args.train_seed:
            for mode in ("zero", "straight"):
                torch.manual_seed(train_seed)
                network = MAPPO(distance_mode=mode)
                optimizer = torch.optim.Adam(network.parameters(), lr=3e-4)
                batch = []
                for n in range(args.episodes):
                    rows, bootstrap, stats = rollout(
                        maps["A"], network, weights, 1023, "train", centers=centers["A"]
                    )
                    emit(
                        {
                            "stage": "train",
                            "mode": mode,
                            "train_seed": train_seed,
                            "episode": n + 1,
                            **stats,
                        }
                    )
                    batch.append((rows, bootstrap))
                    if len(batch) == 2 or n + 1 == args.episodes:
                        emit(
                            {
                                "stage": "update",
                                "mode": mode,
                                "train_seed": train_seed,
                                "episode": n + 1,
                                **update(network, optimizer, batch),
                            }
                        )
                        batch.clear()
                torch.save(
                    {
                        "model": network.state_dict(),
                        "distance_mode": mode,
                        "rewards": asdict(weights),
                        "seed": train_seed,
                    },
                    output / f"{mode}-{train_seed}.pt",
                )

        # Reload only after all training has finished. Map B is evaluation-only.
        for name, env in maps.items():
            for seed in args.eval_seed:
                baselines = MAPPO().eval()
                row = evaluate(env, baselines, weights, seed, "nearest", centers[name])
                emit({"stage": "eval", "map": name, "variant": "nearest", **row})
                for train_seed in args.train_seed:
                    for mode in ("zero", "straight"):
                        checkpoint = torch.load(
                            output / f"{mode}-{train_seed}.pt",
                            weights_only=True,
                            map_location="cpu",
                        )
                        network = MAPPO(distance_mode=checkpoint["distance_mode"]).eval()
                        network.load_state_dict(checkpoint["model"])
                        row = evaluate(env, network, weights, seed, "mappo", centers[name])
                        emit(
                            {
                                "stage": "eval",
                                "map": name,
                                "variant": mode,
                                "train_seed": train_seed,
                                **row,
                            }
                        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("workspace", "map_b", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--train-seed", type=int, nargs="+", default=[42, 123])
    parser.add_argument("--eval-seed", type=int, nargs="+", default=[1024, 1025])
    parser.add_argument("--steps", type=int, default=12)
    parser.add_argument("--episodes", type=int, default=4)
    args = parser.parse_args()
    if args.episodes < 1 or args.steps < 1:
        parser.error("episodes and steps must be positive")
    torch.set_num_threads(1)
    run(args)


if __name__ == "__main__":
    main()
