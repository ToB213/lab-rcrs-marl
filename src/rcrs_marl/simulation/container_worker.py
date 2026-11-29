"""Serve one environment over the container's standard input and output."""

import json
import sys
from pathlib import Path

from rcrs_marl.environment import EpisodeFailure, RCRSEnv


def main():
    env = RCRSEnv(Path("/runtime"), steps=int(sys.argv[1]), port=27931, learning=sys.argv[2] == "1")
    try:
        for line in sys.stdin:
            request = json.loads(line)
            method = request["method"]
            if method == "close":
                break
            try:
                if method == "reset":
                    obs, info = env.reset(seed=request.get("seed"), options=request.get("options"))
                    result = [obs, info]
                elif method == "step":
                    result = env.step(request["actions"])
                else:
                    raise ValueError(f"unknown method {method}")
                reply = {
                    "result": result,
                    "agents": env.agents,
                    "roads": env.road_ids,
                    "edges": env.road_edges,
                    "episode": env.episode.name,
                    "port": env.port,
                }
            except (EpisodeFailure, ValueError, OSError) as error:
                reply = {"error": str(error)}
            print(json.dumps(reply, default=lambda value: value.tolist()), flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    main()
