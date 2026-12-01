"""Run the frozen rescue scenario split with the three rule baselines."""

import argparse
import json
from pathlib import Path

from rescue_cases import scenarios
from rescue_coordination import run

from rcrs_marl.simulation.map_geometry import read_map_geometry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("workspace", "manifest", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--split", choices=("train", "eval"))
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--map", default="test")
    parser.add_argument("--action-timeout", type=int, default=3)
    parser.add_argument(
        "--policies",
        nargs="+",
        choices=("nearest", "route-independent", "route-split", "route-assigned"),
        default=("nearest", "route-independent", "route-assigned"),
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    map_file = args.workspace / "server/maps" / args.map / "map/map.gml"
    graph, centers = read_map_geometry(map_file)
    with (args.output / "baselines.jsonl").open("w") as log:
        for row, env in scenarios(
            args.workspace,
            args.manifest,
            args.output,
            args.steps,
            map_name=args.map,
            action_timeout=args.action_timeout,
        ):
            if args.split and row["split"] != args.split:
                continue
            try:
                for policy in args.policies:
                    result = run(env, policy, row["seed"], graph, centers)
                    summary = {
                        "case": row["id"],
                        "split": row["split"],
                        **{k: v for k, v in result.items() if k != "trace"},
                    }
                    log.write(
                        json.dumps({**summary, "trace": result["trace"]} if args.trace else summary)
                        + "\n"
                    )
                    log.flush()
                    print(json.dumps(summary), flush=True)
            finally:
                env.close()


if __name__ == "__main__":
    main()
