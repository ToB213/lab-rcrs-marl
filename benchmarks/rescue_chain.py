"""Verify road clearing, extrication and refuge transport on a prepared RCRS map."""

import argparse
import json
import math
import os
import random
from pathlib import Path

from rescue_route import assign_route, route_blockers
from run_records import file_sha256, source_version, trial_record, write_json_line, write_resolved

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.simulation.map_geometry import read_map_geometry
from rcrs_marl.simulation.rescue_log import read_chain_tick
from rcrs_marl.simulation.scenario import write_rescue_chain_scenario


def rescue_targets(decision, policy):
    agents = decision["agents"]
    positions = decision["positions"]
    if policy == "wait" or decision["finished"]:
        return dict.fromkeys(agents), []
    priorities = decision["ingress"]
    if policy == "lookahead" and len(priorities) < 2:
        priorities = list(dict.fromkeys([*priorities, *decision["transport"]]))
    centers = decision["centers"]
    if policy == "nearest":
        targets = {
            agent: min(
                decision["candidates"],
                key=lambda road: (math.dist(centers[road], centers[position]), road),
                default=None,
            )
            for agent, position in zip(agents, positions, strict=True)
        }
    else:
        targets = assign_route(agents, positions, priorities, centers, coordinated=True)
    return targets, priorities


def route_candidates(decision):
    """Keep valid closed roads that occur on the active or next rescue route."""
    route_roads = set(decision["ingress"]) | set(decision["transport"])
    return [road for road in decision["candidates"] if road in route_roads]


def random_route_selector(seed, *, support_single_route=False, route_prefix_steps=0):
    rng = random.Random(seed)

    def select(decision):
        if decision["finished"] or decision["hp"] <= 0:
            return dict.fromkeys(decision["agents"])
        choices = [*route_candidates(decision), None]
        assignments = {agent: rng.choice(choices) for agent in decision["agents"]}
        if decision["step"] < route_prefix_steps:
            return rescue_targets(decision, "route")[0]
        current = decision["ingress"]
        if support_single_route and len(current) == 1 and current[0] in choices:
            return dict.fromkeys(decision["agents"], current[0])
        return assignments

    return select


def rescue_decision(env, case, graph, centers, world, costs, tick):
    fire, ambulance_id, ambulance, civilian, buried, hp = world
    observations = env.state()
    roads = dict(zip(env.road_ids, observations[2:].tolist(), strict=True))
    finished = civilian == case["refuge"]
    carrying = civilian == ambulance_id
    source, target = (
        (ambulance, case["refuge"])
        if carrying
        else (fire if buried else ambulance, case["civilian"])
    )
    ingress = route_blockers(graph, centers, roads, costs, source, target) if not finished else []
    transport = []
    if not (carrying or finished):
        transport = route_blockers(graph, centers, roads, costs, case["civilian"], case["refuge"])
    return {
        "agents": tuple(env.agents),
        "positions": tuple(observations[:2]),
        "roads": env.road_ids,
        "candidates": [road for road, count in roads.items() if count > 0 and not finished],
        "centers": centers,
        "costs": costs,
        "source": source,
        "target": target,
        "finished": finished,
        "carrying": carrying,
        "buried": buried,
        "hp": hp,
        "step": tick - env.warmup,
        "time_left": (env.steps - (tick - env.warmup)) / env.steps,
        "ingress": ingress,
        "transport": transport,
    }


def episode(env, case, graph, centers, policy, *, selector=None):
    env.reset(seed=case["seed"])
    indices = {road: index for index, road in enumerate(env.road_ids)}
    trace = []
    tick = env.warmup
    with env.stdout.open() as stream:
        world, costs = read_chain_tick(stream, tick)
        if world[4] <= 0:
            raise RuntimeError("the rescue chain requires a buried civilian after warmup")
        while env.agents:
            fire, ambulance_id, ambulance, civilian, buried, hp = world
            decision = rescue_decision(env, case, graph, centers, world, costs, tick)
            if selector is None:
                targets, priorities = rescue_targets(decision, policy)
            else:
                targets = selector(decision)
                priorities = decision["ingress"]
            if targets.keys() != set(env.agents) or any(
                road is not None and road not in decision["candidates"] for road in targets.values()
            ):
                raise ValueError("illegal rescue assignment")
            trace.append(
                {
                    "timestep": tick,
                    "fire": fire,
                    "ambulance": ambulance,
                    "ambulance_id": ambulance_id,
                    "civilian": civilian,
                    "buried": buried,
                    "hp": hp,
                    "targets": targets,
                    "priorities": priorities,
                    "origin_cost": costs[case["fire"]],
                }
            )
            _, _, _, _, info = env.step(
                {
                    agent: indices[road] if road is not None else len(indices)
                    for agent, road in targets.items()
                }
            )
            tick = info["police_0"]["timestep"]
            world, costs = read_chain_tick(stream, tick)
        fire, ambulance_id, ambulance, civilian, buried, hp = world
        trace.append(
            {
                "timestep": tick,
                "fire": fire,
                "ambulance": ambulance,
                "ambulance_id": ambulance_id,
                "civilian": civilian,
                "buried": buried,
                "hp": hp,
            }
        )
    return {"policy": policy, "run": env.episode.name, "trace": trace}


def summarize(result, refuge, warmup):
    trace = result["trace"]
    first_unload = next((state for state in trace if state["civilian"] == refuge), None)
    return {
        "steps": trace[-1]["timestep"] - warmup,
        "unload_step": None if first_unload is None else first_unload["timestep"] - warmup,
        "live_unload": first_unload is not None and first_unload["hp"] > 0,
        "final_hp": trace[-1]["hp"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("workspace", "manifest", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--steps", type=int, default=160)
    parser.add_argument("--map", default="test")
    parser.add_argument("--action-timeout", type=int, default=3)
    parser.add_argument(
        "--policies",
        nargs="+",
        choices=("wait", "route", "nearest", "lookahead", "random-route", "random-route-support"),
        default=("wait", "route", "nearest"),
    )
    parser.add_argument("--shared-road-state", action="store_true")
    parser.add_argument("--policy-seed", type=int, default=42)
    parser.add_argument("--route-prefix-steps", type=int, default=0)
    parser.add_argument("--split", choices=("development", "train", "evaluation"))
    args = parser.parse_args()
    random_modes = ("random-route", "random-route-support")
    if args.route_prefix_steps and (
        args.route_prefix_steps < 0
        or args.route_prefix_steps >= args.steps
        or not set(args.policies) <= set(random_modes)
    ):
        parser.error("route prefix must be shorter than the horizon and use a random-route policy")
    case = json.loads(args.manifest.read_text())
    args.output.mkdir(parents=True, exist_ok=False)
    map_file = args.workspace / "server/maps" / args.map / "map/map.gml"
    write_rescue_chain_scenario(map_file, args.output, case)
    graph, centers = read_map_geometry(map_file)
    config = {
        "map": args.map,
        "case_id": case.get("id", args.manifest.stem),
        "split": args.split or case.get("split", "unspecified"),
        "case": case,
        "manifest": str(args.manifest.resolve()),
        "runtime": str(args.workspace.resolve()),
        "steps": args.steps,
        "action_timeout": args.action_timeout,
        "policies": args.policies,
        "shared_road_state": args.shared_road_state,
        "policy_seed": args.policy_seed,
        "route_prefix_steps": args.route_prefix_steps,
        "trace_routes": os.environ.get("RCRS_TRACE_AMBULANCE") == "1",
        **source_version(Path(__file__).resolve().parents[1]),
        "sha256": {name: file_sha256(args.output / name) for name in ("map.gml", "scenario.xml")},
    }
    write_resolved(args.output, config)
    with (
        (args.output / "chain.jsonl").open("w") as log,
        (args.output / "trials.jsonl").open("w") as trials,
    ):
        for policy in args.policies:
            env = RCRSEnv(
                args.workspace,
                steps=args.steps,
                learning=True,
                map_dir=args.output,
                action_timeout=args.action_timeout,
                ambulance_target=case["civilian"],
                transport_refuge=case["refuge"],
                shared_road_state=args.shared_road_state,
            )
            with trial_record(
                trials,
                env,
                map=config["map"],
                case_id=config["case_id"],
                split=config["split"],
                seed=case["seed"],
                policy=policy,
            ) as record:
                selector = (
                    random_route_selector(
                        args.policy_seed,
                        support_single_route=policy == "random-route-support",
                        route_prefix_steps=args.route_prefix_steps,
                    )
                    if policy in random_modes
                    else None
                )
                if selector is not None:
                    record.update(
                        policy_seed=args.policy_seed, route_prefix_steps=args.route_prefix_steps
                    )
                result = episode(env, case, graph, centers, policy, selector=selector)
                write_json_line(log, result)
                record.update(summarize(result, case["refuge"], env.warmup))
                print(policy, result["run"], result["trace"][-1], flush=True)


if __name__ == "__main__":
    main()
