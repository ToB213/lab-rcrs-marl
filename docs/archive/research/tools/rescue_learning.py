"""Pilot MAPPO on first physical arrival of the ambulance."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from rescue_cases import scenarios
from rescue_route import route_blockers
from run_records import file_sha256, source_version, trial_record, write_resolved
from torch import nn

from rcrs_marl.learning.mappo import MAPPO, Transition, update
from rcrs_marl.simulation.map_geometry import read_map_geometry
from rcrs_marl.simulation.rescue_log import police_activity, rescue_state

FEATURES = 9


class RescueMAPPO(MAPPO):
    def __init__(self):
        super().__init__()
        self.actor = nn.Sequential(nn.Linear(FEATURES, 32), nn.Tanh(), nn.Linear(32, 1))
        self.state_encoder = nn.Sequential(nn.Linear(FEATURES, 32), nn.Tanh())


def features(roads, state, position, target, costs, priorities, centers, previous):
    locations = np.array([centers[road] for road in roads])
    ranks = {road: 1 / (i + 1) for i, road in enumerate(priorities[:3])}

    def distances(source):
        return np.log1p(np.linalg.norm(locations - centers[source], axis=1) / 100)

    common = np.stack(
        (
            np.log1p([max(costs[road], 0) for road in roads]),
            [costs[road] < 0 for road in roads],
            distances(position),
            distances(target),
            [ranks.get(road, 0) for road in roads],
        ),
        axis=1,
    )
    values = []
    for role in range(2):
        per_agent = np.zeros((len(roads) + 1, FEATURES), dtype=np.float32)
        per_agent[:-1, :5] = common
        per_agent[:-1, 5] = distances(state[role])
        per_agent[:-1, 6] = distances(state[1 - role])
        per_agent[:-1, 7] = np.array(roads) == previous[1 - role]
        per_agent[-1, 8] = 1
        values.append(per_agent)
    mask = torch.tensor([[road in ranks for road in roads] + [True]] * 2)
    return torch.tensor(np.stack(values)), mask


@torch.no_grad()
def episode(env, row, model, graph, centers, *, training, trace=None, select_action=None):
    env.reset(seed=row["seed"])
    roads = env.road_ids
    previous = [None, None]
    transitions = []
    total = 0.0
    first = None
    tick = env.warmup

    def observation():
        state = env.state()
        position, target = rescue_state(env, tick)
        assert target == row["civilian"]
        costs, _ = police_activity(env, tick)
        priorities = route_blockers(
            graph, centers, dict(zip(roads, state[2:], strict=True)), costs, position, target
        )
        candidates, mask = features(
            roads, state, position, target, costs, priorities, centers, previous
        )
        return candidates, mask, priorities

    while env.agents:
        candidates, mask, priorities = observation()
        critic = candidates.mean(dim=0)
        dist = model.policy(candidates, mask)
        action = dist.sample() if training else dist.logits.argmax(-1)
        if not training and select_action is not None:
            action = select_action(dist.logits, mask)
        previous[:] = [roads[i] if i < len(roads) else None for i in action.tolist()]
        _, _, _, _, info = env.step(dict(zip(env.agents, action.tolist(), strict=True)))
        tick = info["police_0"]["timestep"]
        position, target = rescue_state(env, tick)
        arrived = position == target
        reward = float(arrived) - 0.01
        total += reward
        transitions.append(
            Transition(
                candidates,
                mask,
                critic,
                action,
                dist.log_prob(action),
                model.value(critic),
                reward,
                arrived,
            )
        )
        if trace is not None:
            costs, commands = police_activity(env, tick)
            trace(
                {
                    "timestep": tick,
                    "route_priorities": priorities,
                    "candidate_roads": priorities[:3],
                    "targets": dict(zip(("police_0", "police_1"), previous, strict=True)),
                    "police_positions": env.state()[:2].tolist(),
                    "repair_costs": costs,
                    "accepted_commands": commands,
                    "ambulance_position": position,
                }
            )
        if arrived:
            first = tick
            env.close()
            break
    bootstrap = 0.0
    if first is None:
        candidates, _, _ = observation()
        bootstrap = float(model.value(candidates.mean(dim=0)))
    return (transitions, bootstrap), {
        "case": row["id"],
        "split": row["split"],
        "arrival_step": first,
        "steps": len(transitions),
        "return": total,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("workspace", "manifest", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument(
        "--seed", type=int, default=42, help="PyTorch initialization and sampling seed"
    )
    parser.add_argument(
        "--save-rounds", action="store_true", help="save round zero and every update"
    )
    parser.add_argument(
        "--skip-smoke", action="store_true", help="defer evaluation to rescue_replay"
    )
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("rounds must be positive")
    args.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    torch.manual_seed(args.seed)
    cases = list(scenarios(args.workspace, args.manifest, args.output, args.steps))
    map_file = args.workspace / "server/maps/test/map/map.gml"
    graph, centers = read_map_geometry(map_file)
    write_resolved(
        args.output,
        {
            "map": "test",
            "manifest": str(args.manifest.resolve()),
            "cases": [row for row, _ in cases],
            "runtime": str(args.workspace.resolve()),
            "steps": args.steps,
            "rounds": args.rounds,
            "learning_seed": args.seed,
            "save_rounds": args.save_rounds,
            "skip_smoke": args.skip_smoke,
            "checkpoint": "rescue-model.pt",
            "sha256": {"map.gml": file_sha256(map_file), "manifest": file_sha256(args.manifest)},
            **source_version(Path(__file__).resolve().parents[1]),
        },
    )
    model = RescueMAPPO()
    initial = {key: value.clone() for key, value in model.state_dict().items()}
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)

    def save(path):
        torch.save({"model": model.state_dict(), "architecture": "rescue-mappo-v1"}, path)

    arrivals = 0
    with (
        (args.output / "metrics.jsonl").open("w") as log,
        (args.output / "trials.jsonl").open("w") as trials,
    ):

        def emit(row):
            print(json.dumps(row), flush=True)
            log.write(json.dumps(row) + "\n")
            log.flush()

        try:
            if args.save_rounds:
                save(args.output / "round-0.pt")
            for n in range(args.rounds):
                batch = []
                for row, env in cases:
                    if row["split"] != "train":
                        continue
                    start = time.monotonic()
                    with trial_record(
                        trials,
                        env,
                        map="test",
                        case_id=row["id"],
                        split=row["split"],
                        seed=row["seed"],
                        policy="mappo-sample",
                        round=n + 1,
                        learning_seed=args.seed,
                    ) as record:
                        item, result = episode(env, row, model, graph, centers, training=True)
                        record.update(
                            steps=result["steps"],
                            arrival_timestep=result["arrival_step"],
                            episode_return=result["return"],
                        )
                    batch.append(item)
                    arrivals += result["arrival_step"] is not None
                    emit(
                        {
                            "stage": "train",
                            "round": n + 1,
                            "seconds": time.monotonic() - start,
                            **result,
                        }
                    )
                emit({"stage": "update", "round": n + 1, **update(model, optimizer, batch)})
                if args.save_rounds:
                    save(args.output / f"round-{n + 1}.pt")
            if not arrivals:
                raise RuntimeError("the pilot did not experience an arrival reward")
            for scope in ("actor.", "critic."):
                assert any(
                    not torch.equal(initial[k], v)
                    for k, v in model.state_dict().items()
                    if k.startswith(scope)
                )
            path = args.output / "rescue-model.pt"
            save(path)
            if args.skip_smoke:
                return
            checkpoint = torch.load(path, map_location="cpu", weights_only=True)
            restored = RescueMAPPO().eval()
            restored.load_state_dict(checkpoint["model"])
            for row, env in cases:
                if row["split"] == "eval":
                    with trial_record(
                        trials,
                        env,
                        map="test",
                        case_id=row["id"],
                        split=row["split"],
                        seed=row["seed"],
                        policy="mappo-argmax",
                        checkpoint=path.name,
                    ) as record:
                        _, result = episode(env, row, restored, graph, centers, training=False)
                        record.update(
                            steps=result["steps"],
                            arrival_timestep=result["arrival_step"],
                            episode_return=result["return"],
                        )
                    emit({"stage": "heldout_smoke", **result})
        finally:
            for _, env in cases:
                env.close()


if __name__ == "__main__":
    main()
