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


def read_chain_tick(stream, tick):
    """Read one rescue snapshot from a viewer stream positioned before the tick."""
    world = costs = None
    tick_text = str(tick)
    for line in stream:
        fields = line.split(maxsplit=2)
        if len(fields) != 3 or fields[1] != tick_text:
            continue
        kind, _, payload = fields
        if kind == "RCRS_REPAIR":
            costs = dict(tuple(map(int, entry.split(":"))) for entry in payload.strip().split(","))
        elif kind == "RCRS_CHAIN":
            world = list(map(int, payload.split()))
        elif kind == "RCRS_STATE":
            if world is None or costs is None:
                break
            return world, costs
    raise RuntimeError(f"missing rescue chain telemetry at {tick}")
