"""Compare two local and two container environments, then verify container isolation."""

import argparse
import json
import random
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rcrs_marl.environment import RCRSEnv
from rcrs_marl.simulation.container import ContainerEnv
from rcrs_marl.simulation.environment import EpisodeFailure

STEPS = 12


def memory_mib(envs, container):
    if container:
        names = [env.name for env in envs if env.process is not None]
        if not names:
            return 0
        result = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", *names],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        values = []
        for line in result.stdout.splitlines():
            value = line.split("/")[0].strip()
            for unit, factor in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024)):
                if value.endswith(unit):
                    values.append(float(value[:-3]) * factor)
                    break
        return sum(values)
    pids = [worker.pid for env in envs for worker in env._processes if worker.poll() is None]
    if not pids:
        return 0
    result = subprocess.run(
        ["ps", "-o", "rss=", "-p", ",".join(map(str, pids))],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    return sum(map(int, result.stdout.split())) / 1024


def run_trial(envs, container, pool):
    stop = threading.Event()
    peak = [0.0]

    def sample():
        while not stop.is_set():
            peak[0] = max(peak[0], memory_mib(envs, container))
            stop.wait(0.15)

    monitor = threading.Thread(target=sample, daemon=True)
    monitor.start()
    try:
        start = time.monotonic()
        list(pool.map(lambda env: env.reset(seed=1023), envs))
        reset = time.monotonic() - start
        start = time.monotonic()
        policies = [random.Random(seed) for seed in (42, 123)]

        def rollout(pair):
            env, rng = pair
            for tick in range(STEPS):
                actions = {agent: rng.randrange(env.action_space(agent).n) for agent in env.agents}
                _, _, terminated, truncated, info = env.step(actions)
                assert set(info) == set(env.possible_agents)
                assert all(row["timestep"] == 4 + tick for row in info.values())
                assert not any(terminated.values())
                assert all(truncated.values()) == (tick == STEPS - 1)

        list(pool.map(rollout, zip(envs, policies, strict=True)))
        elapsed = time.monotonic() - start
        return {
            "reset_seconds": reset,
            "step_seconds": elapsed,
            "steps_per_second": 2 * STEPS / elapsed,
            "sampled_peak_mib": peak[0],
        }
    finally:
        stop.set()
        monitor.join(timeout=6)
        for env in envs:
            env.close()


def inspect_isolation(envs):
    for env in envs:
        inspect = json.loads(subprocess.check_output(["docker", "inspect", env.name]))[0]
        assert inspect["HostConfig"]["NetworkMode"] == "none"
        assert not inspect["HostConfig"]["PortBindings"]
        assert env.port == 27931
    assert envs[0].name != envs[1].name


def verify_restart(envs, pool):
    victim, survivor = envs
    list(pool.map(lambda env: env.reset(seed=1023), envs))
    inspect_isolation(envs)
    old_name, survivor_name = victim.name, survivor.name
    stopped = threading.Event()

    def restart():
        subprocess.run(["docker", "kill", old_name], capture_output=True, check=True, timeout=10)
        stopped.set()
        try:
            victim.step(dict.fromkeys(victim.agents, 0))
        except EpisodeFailure:
            pass
        else:
            raise AssertionError("stopped container accepted an action")
        victim.reset(seed=1023)

    recovery = pool.submit(restart)
    assert stopped.wait(timeout=2), "victim stop exceeded the isolation check window"
    first = survivor.step(dict.fromkeys(survivor.agents, 0))
    progressed_during_restart = not recovery.done()
    assert first[4]["police_0"]["timestep"] == 4 and progressed_during_restart
    for tick in range(5, 4 + STEPS):
        _, _, _, _, info = survivor.step(dict.fromkeys(survivor.agents, 0))
        assert info["police_0"]["timestep"] == tick
    recovery.result()
    assert victim.name != old_name and survivor.name == survivor_name
    _, _, _, _, info = victim.step(dict.fromkeys(victim.agents, 0))
    assert info["police_0"]["timestep"] == 4 and victim.port == 27931
    return {
        "isolated_ports": [27931, 27932],
        "host_port_bindings": 0,
        "survivor_steps": STEPS,
        "progressed_during_restart": progressed_during_restart,
        "replacement_first_timestep": 4,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_workspace", type=Path)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--image", default="rcrs-marl-worker:local")
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    local = [RCRSEnv(args.local_workspace, steps=STEPS) for _ in range(2)]
    containers = [ContainerEnv(args.image, args.logs / str(i), steps=STEPS) for i in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            print(json.dumps(verify_restart(containers, pool)), flush=True)
            for n in range(args.trials):
                for kind, envs in (("local", local), ("container", containers)):
                    print(
                        json.dumps(
                            {
                                "kind": kind,
                                "trial": n + 1,
                                **run_trial(envs, kind == "container", pool),
                            }
                        ),
                        flush=True,
                    )
        finally:
            for env in local + containers:
                env.close()


if __name__ == "__main__":
    main()
