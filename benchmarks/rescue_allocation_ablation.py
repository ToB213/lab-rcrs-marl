"""Compare early rescue allocation interventions on a development case."""

import argparse
import json
from pathlib import Path

from rescue_chain import episode, random_route_selector, summarize
from run_records import file_sha256, source_version, trial_record, write_json_line, write_resolved

from rcrs_marl.environment import EpisodeFailure, RCRSEnv
from rcrs_marl.simulation.map_geometry import read_map_geometry
from rcrs_marl.simulation.scenario import write_rescue_chain_scenario

POLICIES = ("route", "random-route", "route-prefix", "hold", "hold-together")


def held_selector(seed, prefix_steps, hold_steps, *, together):
    random_select = random_route_selector(seed)
    previous = {}

    def select(decision):
        proposed = random_select(decision)
        step = decision["step"]
        if step >= prefix_steps or decision["hp"] <= 0 or decision["finished"]:
            return proposed
        if step % hold_steps == 0:
            previous.clear()
            previous.update(proposed)
            if together:
                first_agent = decision["agents"][0]
                previous.update(dict.fromkeys(proposed, proposed[first_agent]))
        legal = decision["candidates"]
        return {agent: road if road in legal else None for agent, road in previous.items()}

    return select


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("workspace", "manifest", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--steps", type=int, default=300)
    parser.add_argument("--prefix-steps", type=int, default=80)
    parser.add_argument("--hold-steps", type=int, default=8)
    parser.add_argument("--policy-seed", type=int, default=42)
    parser.add_argument("--policies", nargs="+", choices=POLICIES, default=POLICIES)
    args = parser.parse_args()
    if not 0 < args.hold_steps <= args.prefix_steps < args.steps:
        parser.error("require 0 < hold steps <= prefix steps < horizon")
    case = json.loads(args.manifest.read_text())
    args.output.mkdir(parents=True)
    map_file = args.workspace / "server/maps" / case["map"] / "map/map.gml"
    write_rescue_chain_scenario(map_file, args.output, case)
    graph, centers = read_map_geometry(map_file)
    write_resolved(
        args.output,
        {
            "case": case,
            "case_id": case["id"],
            "map": case["map"],
            "steps": args.steps,
            "policies": args.policies,
            "prefix_steps": args.prefix_steps,
            "hold_steps": args.hold_steps,
            "policy_seed": args.policy_seed,
            "sha256": {
                name: file_sha256(args.output / name) for name in ("map.gml", "scenario.xml")
            },
            **source_version(Path(__file__).resolve().parents[1]),
        },
    )
    with (
        (args.output / "chain.jsonl").open("w") as log,
        (args.output / "trials.jsonl").open("w") as trials,
    ):
        for policy in args.policies:
            if policy in ("hold", "hold-together"):
                select = held_selector(
                    args.policy_seed,
                    args.prefix_steps,
                    args.hold_steps,
                    together=policy == "hold-together",
                )
            elif policy == "route":
                select = None
            else:
                select = random_route_selector(
                    args.policy_seed,
                    route_prefix_steps=args.prefix_steps if policy == "route-prefix" else 0,
                )
            env = RCRSEnv(
                args.workspace,
                steps=args.steps,
                learning=True,
                map_dir=args.output,
                action_timeout=20,
                ambulance_target=case["civilian"],
                transport_refuge=case["refuge"],
                shared_road_state=True,
            )
            try:
                with trial_record(
                    trials,
                    env,
                    map=case["map"],
                    case_id=case["id"],
                    split="development",
                    seed=case["seed"],
                    policy=policy,
                    policy_seed=args.policy_seed,
                ) as record:
                    result = episode(env, case, graph, centers, policy, selector=select)
                    write_json_line(log, result)
                    record.update(summarize(result, case["refuge"], env.warmup))
                    print(case["id"], policy, record["live_unload"], flush=True)
            except EpisodeFailure as error:
                print(case["id"], policy, error, flush=True)


if __name__ == "__main__":
    main()
