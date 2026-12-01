"""Train or replay a MAPPO pilot on the shared three-role rescue benchmark."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from rescue_chain import episode, summarize
from run_records import file_sha256, source_version, trial_record, write_json_line, write_resolved
from torch import nn

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.learning.mappo import MAPPO, Transition, update
from rcrs_marl.simulation.map_geometry import read_map_geometry
from rcrs_marl.simulation.scenario import write_rescue_chain_scenario

ARCHITECTURE = "rescue-chain-mappo-v1"
FEATURES = 12


class RescueChainMAPPO(MAPPO):
    def __init__(self):
        super().__init__()
        self.actor = nn.Sequential(nn.Linear(FEATURES, 32), nn.Tanh(), nn.Linear(32, 1))
        self.state_encoder = nn.Sequential(nn.Linear(FEATURES, 32), nn.Tanh())


def features(decision, *, candidate_mode="all"):
    roads = decision["roads"]
    centers = decision["centers"]
    locations = np.array([centers[road] for road in roads])
    valid = np.isin(roads, decision["candidates"])
    if candidate_mode == "route-union":
        valid &= np.isin(roads, [*decision["ingress"], *decision["transport"]])
    values = np.zeros((2, len(roads) + 1, FEATURES), dtype=np.float32)

    def distances(position):
        return np.log1p(np.linalg.norm(locations - centers[position], axis=1) / 100)

    costs = np.array([decision["costs"][road] for road in roads])
    values[:, :-1, 0] = np.log1p(np.maximum(costs, 0))
    values[:, :-1, 1] = costs < 0
    values[:, :-1, 2] = distances(decision["source"])
    values[:, :-1, 3] = distances(decision["target"])
    values[:, :-1, 4] = np.isin(roads, decision["ingress"])
    values[:, :-1, 5] = np.isin(roads, decision["transport"])
    for agent, position in enumerate(decision["positions"]):
        distance = distances(position)
        values[agent, :-1, 6] = distance
        values[1 - agent, :-1, 7] = distance
    values[:, :, 8] = float(decision["carrying"])
    values[:, :, 9] = np.log1p(max(decision["buried"], 0))
    values[:, :, 10] = decision["time_left"]
    values[:, -1, 11] = 1
    mask = np.broadcast_to(np.append(valid, True), (2, len(roads) + 1)).copy()
    candidates = torch.from_numpy(values)
    masks = torch.from_numpy(mask)
    state = candidates[0, masks[0]].mean(dim=0, keepdim=True)
    return candidates, masks, state


def trajectory(decisions, trace, refuge):
    """Attach rewards to the simulator transitions following each decision."""
    transitions = []
    for index, decision in enumerate(decisions, start=1):
        after = trace[index]
        live_unload = after["civilian"] == refuge and after["hp"] > 0
        terminal = live_unload or after["hp"] <= 0 or index == len(trace) - 1
        transitions.append(Transition(*decision, float(live_unload), terminal))
        if terminal:
            break
    return transitions, 0.0


def run_trial(env, case, graph, centers, model, *, training, stochastic, candidate_mode):
    decisions = []

    @torch.no_grad()
    def select(decision):
        agents = decision["agents"]
        if decision["finished"] or decision["hp"] <= 0:
            return dict.fromkeys(agents)
        roads = decision["roads"]
        candidates, masks, state = features(decision, candidate_mode=candidate_mode)
        distribution = model.policy(candidates, masks)
        actions = distribution.sample() if stochastic else distribution.logits.argmax(dim=-1)
        if training:
            decisions.append(
                (
                    candidates,
                    masks,
                    state,
                    actions,
                    distribution.log_prob(actions),
                    model.value(state),
                )
            )
        return dict(
            zip(agents, [roads[i] if i < len(roads) else None for i in actions], strict=True)
        )

    result = episode(env, case, graph, centers, "mappo", selector=select)
    return trajectory(decisions, result["trace"], case["refuge"]), result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("workspace", "manifest", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--map", default="test")
    parser.add_argument("--steps", type=int, default=300)
    parser.add_argument("--action-timeout", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-rounds", type=int, default=0)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--candidate-mode", choices=("all", "route-union"))
    parser.add_argument("--sample", action="store_true", help="sample actions during evaluation")
    args = parser.parse_args()
    if args.train_rounds < 0 or args.steps < 1 or args.action_timeout < 1:
        parser.error("invalid trial limits")
    if args.checkpoint is not None and args.train_rounds:
        parser.error("choose checkpoint replay or fresh training")
    checkpoint = (
        torch.load(args.checkpoint, map_location="cpu", weights_only=True)
        if args.checkpoint is not None
        else None
    )
    candidate_mode = args.candidate_mode or "all"
    if checkpoint is not None:
        if checkpoint["architecture"] != ARCHITECTURE:
            parser.error("incompatible rescue chain checkpoint")
        saved_mode = checkpoint.get("candidate_mode", "all")
        if args.candidate_mode is not None and args.candidate_mode != saved_mode:
            parser.error("candidate mode differs from checkpoint")
        candidate_mode = saved_mode
    stochastic = bool(args.train_rounds or args.sample)
    policy = "mappo-sample" if stochastic else "mappo-argmax"
    case = json.loads(args.manifest.read_text())
    args.output.mkdir(parents=True, exist_ok=False)
    map_file = args.workspace / "server/maps" / args.map / "map/map.gml"
    write_rescue_chain_scenario(map_file, args.output, case)
    graph, centers = read_map_geometry(map_file)
    write_resolved(
        args.output,
        {
            "map": args.map,
            "case": case,
            "case_id": case.get("id", args.manifest.stem),
            "split": "development",
            "runtime": str(args.workspace.resolve()),
            "steps": args.steps,
            "action_timeout": args.action_timeout,
            "policies": [policy] * max(1, args.train_rounds),
            "training_rounds": args.train_rounds,
            "shared_road_state": True,
            "learning_seed": args.seed,
            "architecture": ARCHITECTURE,
            "candidate_mode": candidate_mode,
            "checkpoint": file_sha256(args.checkpoint) if args.checkpoint else None,
            **source_version(Path(__file__).resolve().parents[1]),
            "sha256": {
                name: file_sha256(args.output / name) for name in ("map.gml", "scenario.xml")
            },
        },
    )
    torch.manual_seed(args.seed)
    torch.set_num_threads(1)
    model = RescueChainMAPPO()
    if checkpoint is not None:
        model.load_state_dict(checkpoint["model"])
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-4) if args.train_rounds else None
    model.train(optimizer is not None)
    with (
        (args.output / "chain.jsonl").open("w") as log,
        (args.output / "trials.jsonl").open("w") as trials,
    ):
        for index in range(max(1, args.train_rounds)):
            env = RCRSEnv(
                args.workspace,
                steps=args.steps,
                learning=True,
                map_dir=args.output,
                action_timeout=args.action_timeout,
                ambulance_target=case["civilian"],
                transport_refuge=case["refuge"],
                shared_road_state=True,
            )
            with trial_record(
                trials,
                env,
                map=args.map,
                case_id=case.get("id", args.manifest.stem),
                policy=policy,
                split="development",
                round=index + 1,
                seed=case["seed"],
                learning_seed=args.seed,
            ) as record:
                batch, result = run_trial(
                    env,
                    case,
                    graph,
                    centers,
                    model,
                    training=optimizer is not None,
                    stochastic=stochastic,
                    candidate_mode=candidate_mode,
                )
                write_json_line(log, result)
                record.update(summarize(result, case["refuge"], env.warmup))
                if optimizer is not None:
                    record.update(
                        episode_return=sum(row.reward for row in batch[0]),
                        **update(model, optimizer, [batch]),
                    )
        if optimizer is not None:
            torch.save(
                {
                    "architecture": ARCHITECTURE,
                    "candidate_mode": candidate_mode,
                    "model": model.state_dict(),
                },
                args.output / "rescue-chain-model.pt",
            )


if __name__ == "__main__":
    main()
