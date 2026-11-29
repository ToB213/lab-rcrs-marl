"""Evaluate a saved MAPPO policy and two baselines on a prepared map directory."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import torch
from torch.distributions import Categorical

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.learning.mappo import MAPPO
from rcrs_marl.learning.road_task import RewardWeights, RoadTask

GML = "{http://www.opengis.net/gml}"
RCR = "{urn:roborescue:map:gml}"
LINK = "{http://www.w3.org/1999/xlink}"


def centroids(path):
    root = ET.parse(path).getroot()
    coordinates = {}
    for node in root.iter(GML + "Node"):
        coordinates[node.attrib[GML + "id"]] = tuple(
            map(float, node.find(".//" + GML + "coordinates").text.split(","))
        )
    segments = {}
    for edge in root.iter(GML + "Edge"):
        segments[edge.attrib[GML + "id"]] = {
            node.attrib["orientation"]: coordinates[node.attrib[LINK + "href"][1:]] for node in edge
        }
    centers = {}
    for kind in ("road", "building"):
        for area in root.iter(RCR + kind):
            points = [
                segments[edge.attrib[LINK + "href"][1:]][edge.attrib["orientation"]]
                for edge in area.iter(GML + "directedEdge")
            ]
            pairs = list(zip(points, points[1:] + points[:1], strict=True))
            areas = [a[0] * b[1] - b[0] * a[1] for a, b in pairs]
            total = math.fsum(areas)
            if not total:
                center = tuple(math.fsum(row) / len(points) for row in zip(*points, strict=True))
            else:
                center = tuple(
                    math.fsum(
                        (a[i] + b[i]) * weight for (a, b), weight in zip(pairs, areas, strict=True)
                    )
                    / (3 * total)
                    for i in range(2)
                )
            centers[int(area.attrib[GML + "id"])] = center
    return centers


def nearest(road_ids, positions, masks, centers):
    result = []
    for position, mask in zip(positions, masks, strict=True):
        valid = [i for i, road in enumerate(road_ids) if mask[i] and road in centers]
        result.append(
            min(
                valid,
                key=lambda i: (math.dist(centers[position], centers[road_ids[i]]), road_ids[i]),
            )
            if position in centers and valid
            else len(road_ids) + 1
        )
    return result


@torch.inference_mode()
def evaluate(env, model, weights, seed, policy, centers):
    torch.manual_seed(seed)
    env.reset(seed=seed)
    task = RoadTask(env, weights, distance_mode=model.distance_mode, centers=centers)
    total = 0.0
    cleared = opened = count = 0
    first_clear = None
    initial_blocked = int(np.count_nonzero(env.state()[2:] > 0))
    while env.agents:
        before = env.state()
        features, mask, _ = task.features(before)
        if policy == "mappo":
            actions = model.policy(features, mask).logits.argmax(dim=-1)
        elif policy == "random":
            actions = Categorical(probs=mask.float()).sample()
        else:
            actions = nearest(env.road_ids, before[:2], mask, centers)
        env.step(task.translate(actions))
        reward, roads, edges = task.reward(before, env.state())
        total += reward
        cleared += roads
        opened += edges
        count += 1
        if roads and first_clear is None:
            first_clear = count
    return {
        "first_clear_step": first_clear,
        "policy": policy,
        "seed": seed,
        "steps": count,
        "roads": len(env.road_ids),
        "road_edges": len(env.road_edges),
        "initial_blocked": initial_blocked,
        "return": total,
        "cleared": cleared,
        "open_edges": opened,
        "run": env.episode.name,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("map_dir", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, nargs="+", default=[1023, 1024, 1025])
    parser.add_argument("--steps", type=int, default=12)
    parser.add_argument("--action-timeout", type=int, default=20)
    parser.add_argument("--random-only", action="store_true", help="validate a new map first")
    args = parser.parse_args()
    torch.set_num_threads(1)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model = MAPPO(distance_mode=checkpoint.get("distance_mode")).eval()
    model.load_state_dict(checkpoint["model"])
    weights = RewardWeights(**checkpoint["rewards"])
    centers = centroids(args.map_dir / "map.gml")
    fingerprints = {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in (
            ("checkpoint", args.checkpoint),
            ("map", args.map_dir / "map.gml"),
            ("scenario", args.map_dir / "scenario.xml"),
        )
    }
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "inputs.json").write_text(json.dumps(fingerprints, indent=2) + "\n")
    env = RCRSEnv(
        args.workspace,
        steps=args.steps,
        learning=True,
        map_dir=args.map_dir,
        action_timeout=args.action_timeout,
    )
    try:
        with (args.output / "metrics.jsonl").open("w") as stream:
            for seed in args.seed:
                for policy in ("random",) if args.random_only else ("mappo", "random", "nearest"):
                    result = evaluate(env, model, weights, seed, policy, centers)
                    print(json.dumps(result), flush=True)
                    stream.write(json.dumps(result) + "\n")
                    stream.flush()
    finally:
        env.close()


if __name__ == "__main__":
    main()
