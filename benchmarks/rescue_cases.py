"""Prepare fixed-target ambulance scenarios for the rescue pilot."""

import json

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.simulation.scenario import write_scenario


def scenarios(workspace, manifest, output, steps, *, map_name="test", action_timeout=3):
    entries = json.loads(manifest.read_text())
    if len({row["id"] for row in entries}) != len(entries):
        raise ValueError("duplicate case IDs")
    for row in entries:
        path = output / "scenarios" / row["id"]
        path.mkdir(parents=True, exist_ok=True)
        write_scenario(
            workspace / "server/maps" / map_name / "map/map.gml",
            path,
            {
                "civilian": [row["civilian"]],
                "ambulanceteam": [row["ambulance"]],
                "policeforce": row["police"],
            },
        )
        env = RCRSEnv(
            workspace,
            steps=steps,
            learning=True,
            map_dir=path,
            action_timeout=action_timeout,
            ambulance_target=row["civilian"],
        )
        yield row, env
