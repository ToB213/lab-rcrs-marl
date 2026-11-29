"""Run consecutive random-policy episodes with no retry on failure."""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from rcrs_marl.environment import RCRSEnv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--episodes", type=int, default=100)
    parser.add_argument("--steps", type=int, default=5)
    parser.add_argument("--policy-seed", type=int, default=20261129)
    args = parser.parse_args()
    if args.episodes < 1:
        parser.error("--episodes must be positive")
    rng = np.random.default_rng(args.policy_seed)
    env = RCRSEnv(args.workspace, steps=args.steps)
    start = time.monotonic()
    try:
        for n in range(1, args.episodes + 1):
            obs, _ = env.reset(seed=1023)
            assert all(env.observation_space(agent).contains(value) for agent, value in obs.items())
            count = 0
            while env.agents:
                actions = {
                    agent: int(rng.integers(env.action_space(agent).n)) for agent in env.agents
                }
                obs, _, terminated, truncated, _ = env.step(actions)
                assert not any(terminated.values())
                count += 1
                assert all(truncated.values()) == (count == args.steps)
            assert count == args.steps
            print(
                json.dumps({"episode": n, "controlled_steps": count, "run": env.episode.name}),
                flush=True,
            )
    finally:
        env.close()
    print(json.dumps({"completed": args.episodes, "elapsed_s": round(time.monotonic() - start, 2)}))


if __name__ == "__main__":
    main()
