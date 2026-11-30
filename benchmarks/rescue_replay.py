"""Trace a frozen rescue MAPPO checkpoint on development evaluation cases."""

import argparse
import json
from pathlib import Path

import torch
from cross_map import centroids
from rescue_coordination import adjacency
from rescue_learning import RescueMAPPO, episode
from rescue_suite import scenarios


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("workspace", "manifest", "output", "checkpoint"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--steps", type=int, default=60)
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
                    env, row, model, graph, centers, training=False, trace=records.append
                )
                log.write(json.dumps({**result, "run": env.episode.name, "trace": records}) + "\n")
                log.flush()
            finally:
                env.close()


if __name__ == "__main__":
    main()
