"""Trace a frozen rescue MAPPO checkpoint on development evaluation cases."""

import argparse
import json
import math
from functools import partial
from pathlib import Path

import torch
from cross_map import centroids
from rescue_coordination import adjacency
from rescue_learning import RescueMAPPO, episode
from rescue_suite import scenarios
from run_records import file_sha256, source_version, trial_record, write_resolved


def distinct_roads(logits, mask):
    """Choose the highest-scoring distinct pair when both teams can split."""
    road_mask = mask[:, :-1]
    if int(road_mask.any(dim=0).sum()) < 2:
        return logits.argmax(dim=-1)
    scores = logits[0, :-1, None] + logits[1, None, :-1]
    different = ~torch.eye(scores.shape[0], dtype=torch.bool, device=logits.device)
    valid = road_mask[0, :, None] & road_mask[1, None, :] & different
    if not valid.any():
        return logits.argmax(dim=-1)
    best = scores.masked_fill(~valid, -torch.inf).flatten().argmax()
    return torch.stack((best // scores.shape[1], best % scores.shape[1]))


def penalize_duplicate_roads(logits, mask, *, penalty):
    """Score all legal pairs and discount assigning both teams to one road."""
    scores = logits[0, :, None] + logits[1, None, :]
    valid = mask[0, :, None] & mask[1, None, :]
    road_indices = torch.arange(scores.shape[0] - 1, device=scores.device)
    scores[road_indices, road_indices] -= penalty
    best = scores.masked_fill(~valid, -torch.inf).flatten().argmax()
    return torch.stack((best // scores.shape[1], best % scores.shape[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("workspace", "manifest", "output", "checkpoint"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--steps", type=int, default=60)
    parser.add_argument(
        "--selection", choices=("independent", "distinct", "penalized"), default="independent"
    )
    parser.add_argument("--duplicate-penalty", type=float)
    args = parser.parse_args()
    select_action = None
    if args.selection == "penalized":
        penalty = args.duplicate_penalty
        if penalty is None or not math.isfinite(penalty) or penalty < 0:
            parser.error("penalized selection requires a finite, nonnegative --duplicate-penalty")
        select_action = partial(penalize_duplicate_roads, penalty=penalty)
    elif args.duplicate_penalty is not None:
        parser.error("--duplicate-penalty requires penalized selection")
    elif args.selection == "distinct":
        select_action = distinct_roads
    args.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    model = RescueMAPPO().eval()
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model.load_state_dict(checkpoint["model"])
    map_file = args.workspace / "server/maps/test/map/map.gml"
    graph, centers = adjacency(map_file), centroids(map_file)
    write_resolved(
        args.output,
        {
            "map": "test",
            "manifest": str(args.manifest.resolve()),
            "runtime": str(args.workspace.resolve()),
            "steps": args.steps,
            "selection": args.selection,
            "duplicate_penalty": args.duplicate_penalty,
            "checkpoint": str(args.checkpoint.resolve()),
            "sha256": {
                "map.gml": file_sha256(map_file),
                "manifest": file_sha256(args.manifest),
                "checkpoint": file_sha256(args.checkpoint),
            },
            **source_version(Path(__file__).resolve().parents[1]),
        },
    )
    with (
        (args.output / "trace.jsonl").open("w") as log,
        (args.output / "trials.jsonl").open("w") as trials,
    ):
        for row, env in scenarios(args.workspace, args.manifest, args.output, args.steps):
            if row["split"] != "eval":
                continue
            records = []
            with trial_record(
                trials,
                env,
                map="test",
                case_id=row["id"],
                split=row["split"],
                seed=row["seed"],
                policy=f"mappo-{args.selection}",
                checkpoint=str(args.checkpoint.resolve()),
            ) as record:
                _, result = episode(
                    env,
                    row,
                    model,
                    graph,
                    centers,
                    training=False,
                    trace=records.append,
                    select_action=select_action,
                )
                record.update(
                    steps=result["steps"],
                    arrival_timestep=result["arrival_step"],
                    episode_return=result["return"],
                )
                log.write(
                    json.dumps(
                        {
                            **result,
                            "selection": args.selection,
                            "duplicate_penalty": args.duplicate_penalty,
                            "run": env.episode.name,
                            "trace": records,
                        }
                    )
                    + "\n"
                )
                log.flush()


if __name__ == "__main__":
    main()
