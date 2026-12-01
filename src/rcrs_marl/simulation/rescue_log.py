"""Read rescue and police telemetry from the RCRS viewer log."""

import re


def rescue_state(env, tick):
    matches = re.findall(r"^RCRS_RESCUE (\d+) (\S+) (\S+)$", env.stdout.read_text(), re.MULTILINE)
    for time, ambulance, civilian in reversed(matches):
        if int(time) == tick:
            return int(ambulance.split(":")[1]), int(civilian.split(":")[1])
    raise RuntimeError(f"missing rescue state at {tick}")


def police_activity(env, tick):
    output = env.stdout.read_text()
    costs = re.search(rf"^RCRS_REPAIR {tick} (\S+)$", output, re.MULTILINE)
    if costs is None:
        raise RuntimeError(f"missing road repair costs at {tick}")
    records = re.findall(rf"^RCRS_POLICE_COMMAND {tick} (\d+) (\S+) (.*)$", output, re.MULTILINE)
    return (
        {int(key): int(value) for key, value in (item.split(":") for item in costs[1].split(","))},
        [
            {"agent": int(agent), "kind": kind, "details": details}
            for agent, kind, details in records
        ],
    )
