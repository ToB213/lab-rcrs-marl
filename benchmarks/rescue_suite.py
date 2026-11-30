"""Run the frozen rescue scenario split with the three rule baselines."""

import argparse
import json
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET

from cross_map import centroids
from rescue_coordination import adjacency, run

from rcrs_marl.environment import RCRSEnv

NS = "urn:roborescue:map:scenario"


def scenarios(workspace, manifest, output, steps, *, map_name="test", action_timeout=3):
    entries = json.loads(manifest.read_text())
    if len({row["id"] for row in entries}) != len(entries):
        raise ValueError("duplicate case IDs")
    for row in entries:
        path = output / "scenarios" / row["id"]
        path.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(workspace / "server/maps" / map_name / "map/map.gml", path / "map.gml")
        root = ET.Element(f"{{{NS}}}scenario")
        for kind, positions in (
            ("civilian", [row["civilian"]]),
            ("ambulanceteam", [row["ambulance"]]),
            ("policeforce", row["police"]),
        ):
            for position in positions:
                ET.SubElement(root, f"{{{NS}}}{kind}", {f"{{{NS}}}location": str(position)})
        ET.register_namespace("scenario", NS)
        ET.ElementTree(root).write(path / "scenario.xml", encoding="UTF-8", xml_declaration=True)
        env = RCRSEnv(
            workspace,
            steps=steps,
            learning=True,
            map_dir=path,
            action_timeout=action_timeout,
            ambulance_target=row["civilian"],
        )
        yield row, env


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
    graph, centers = adjacency(map_file), centroids(map_file)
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
