"""Trace a frozen rescue MAPPO checkpoint on development evaluation cases."""

import argparse
import json
from pathlib import Path

import torch
from cross_map import centroids
from rescue_coordination import adjacency
from rescue_learning import RescueMAPPO, episode
from rescue_suite import scenarios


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("workspace", "manifest", "output", "checkpoint"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--steps", type=int, default=60)
    parser.add_argument("--selection", choices=("independent", "distinct"), default="independent")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    model = RescueMAPPO().eval()
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model.load_state_dict(checkpoint["model"])
    map_file = args.workspace / "server/maps/test/map/map.gml"
    graph, centers = adjacency(map_file), centroids(map_file)
    with (args.output / "trace.jsonl").open("w") as log:
        for row, env in scenarios(args.workspace, args.manifest, args.output, args.steps):
            if row["split"] != "eval":
                continue
            records = []
            try:
                _, result = episode(
                    env,
                    row,
                    model,
                    graph,
                    centers,
                    training=False,
                    trace=records.append,
                    select_action=distinct_roads if args.selection == "distinct" else None,
                )
                log.write(
                    json.dumps(
                        {
                            **result,
                            "selection": args.selection,
                            "run": env.episode.name,
                            "trace": records,
                        }
                    )
                    + "\n"
                )
                log.flush()
            finally:
                env.close()


if __name__ == "__main__":
    main()
