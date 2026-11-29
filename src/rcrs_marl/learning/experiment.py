"""Train and independently evaluate a Phase 2 MAPPO checkpoint."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import torch
from torch.utils.tensorboard import SummaryWriter

from rcrs_marl.environment import EpisodeFailure, RCRSEnv
from rcrs_marl.learning.mappo import MAPPO, rollout, update
from rcrs_marl.learning.parallel import collect_batch
from rcrs_marl.learning.road_task import RewardWeights
from rcrs_marl.simulation.container import ContainerEnv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("train", "evaluate"))
    parser.add_argument("workspace", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--episodes", type=int, default=8)
    parser.add_argument("--steps", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--clearance", type=float, default=1.0)
    parser.add_argument("--connectivity", type=float, default=0.25)
    parser.add_argument("--time-cost", type=float, default=0.01)
    parser.add_argument("--container-image", help="use persistent Docker workers for training")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.workers < 1 or (args.workers > 1 and not args.container_image):
        parser.error("parallel training requires --container-image and positive --workers")
    if args.container_image and args.mode != "train":
        parser.error("--container-image is supported for training")
    if args.episodes < 1 or args.steps < 1:
        parser.error("episodes and steps must be positive")
    if args.mode == "evaluate" and not args.checkpoint:
        parser.error("evaluate requires --checkpoint")
    torch.set_num_threads(1)
    torch.manual_seed(args.seed)
    args.output.mkdir(parents=True, exist_ok=False)
    workers = (
        [
            ContainerEnv(
                args.container_image,
                args.output / "workers" / str(i),
                steps=args.steps,
                learning=True,
                persistent=True,
            )
            for i in range(min(args.workers, args.episodes))
        ]
        if args.container_image
        else [RCRSEnv(args.workspace, steps=args.steps, learning=True)]
    )
    env = workers[0]
    model = MAPPO()
    weights = RewardWeights(args.clearance, args.connectivity, args.time_cost)
    if args.checkpoint:
        checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
        model.load_state_dict(checkpoint["model"])
        weights = RewardWeights(**checkpoint["rewards"])

    def emit(record):
        print(json.dumps(record), flush=True)
        journal.write(json.dumps(record) + "\n")
        journal.flush()

    with (args.output / "metrics.jsonl").open("w") as journal:
        try:
            if args.mode == "train":
                optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)
                group = []
                complete = 0
                with SummaryWriter(str(args.output / "tensorboard")) as writer:
                    if args.container_image:
                        discarded = 0
                        while complete < args.episodes and discarded <= 3:
                            batch = workers[: args.episodes - complete]
                            episodes, failed = collect_batch(batch, model, weights, 1023)
                            discarded += len(failed)
                            for slot, reason in failed.items():
                                emit({"discarded_slot": slot, "reason": reason})
                            for slot, (rows, _) in episodes.items():
                                complete += 1
                                score = sum(row.reward for row in rows)
                                emit({"episode": complete, "slot": slot, "return": score})
                                writer.add_scalar("train/return", score, complete)
                            if episodes:
                                metrics = update(model, optimizer, list(episodes.values()))
                                emit({"update_at_episode": complete, **metrics})
                                for key, value in metrics.items():
                                    writer.add_scalar(f"train/{key}", value, complete)
                    else:
                        for attempt in range(args.episodes + 3):
                            try:
                                transitions, bootstrap, result = rollout(
                                    env, model, weights, 1023, "train"
                                )
                            except EpisodeFailure as failure:
                                emit({"discarded_attempt": attempt + 1, "reason": str(failure)})
                                continue
                            complete += 1
                            group.append((transitions, bootstrap))
                            emit({"episode": complete, **result})
                            for key, value in result.items():
                                writer.add_scalar(f"train/{key}", value, complete)
                            if len(group) == 2 or complete == args.episodes:
                                metrics = update(model, optimizer, group)
                                emit({"update_at_episode": complete, **metrics})
                                for key, value in metrics.items():
                                    writer.add_scalar(f"train/{key}", value, complete)
                                group.clear()
                            if complete == args.episodes:
                                break
                if complete != args.episodes:
                    raise RuntimeError("not enough complete episodes to finish training")
                torch.save(
                    {
                        "model": model.state_dict(),
                        "rewards": asdict(weights),
                        "episodes": complete,
                        "seed": args.seed,
                    },
                    args.output / "model.pt",
                )
            else:
                model.eval()
                for policy in ("greedy", "random"):
                    results = []
                    for n in range(args.episodes):
                        _, _, result = rollout(env, model, weights, 1023, policy)
                        emit({"policy": policy, "episode": n + 1, **result})
                        results.append(result)
                    emit(
                        {
                            "policy": policy,
                            "episodes": len(results),
                            **{
                                f"mean_{key}": sum(row[key] for row in results) / len(results)
                                for key in results[0]
                            },
                        }
                    )
        finally:
            for worker in workers:
                worker.close()


if __name__ == "__main__":
    main()
