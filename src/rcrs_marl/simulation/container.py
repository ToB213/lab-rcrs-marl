"""Host adapter for an isolated RCRS container worker."""

import json
import queue
import subprocess
import threading
from pathlib import Path
from uuid import uuid4

import numpy as np
from gymnasium import spaces
from pettingzoo import ParallelEnv

from rcrs_marl.simulation.environment import EpisodeFailure


class ContainerEnv(ParallelEnv):
    """Use the same reset/step interface with an isolated worker container."""

    def __init__(self, image: str, logs: Path, steps: int = 5, *, learning=False, persistent=False):
        self.image = image
        self.logs = logs.resolve()
        self.logs.mkdir(parents=True, exist_ok=True)
        self.steps = steps
        self.learning = learning
        self.persistent = persistent
        self.possible_agents = ["police_0", "police_1"]
        self.agents = []
        self.process = None
        self._spaces = None
        self._state = None

    def observation_space(self, agent):
        return self._spaces[0]

    def action_space(self, agent):
        return self._spaces[1]

    def _request(self, method, **data):
        try:
            self.process.stdin.write(json.dumps({"method": method, **data}) + "\n")
            self.process.stdin.flush()
            line = self.responses.get(timeout=55 if method == "reset" else 15)
            if not line:
                raise EpisodeFailure(f"container exited: {self.name}")
            reply = json.loads(line)
            if "error" in reply:
                raise EpisodeFailure(reply["error"])
            self.agents = reply["agents"]
            self.port = reply["port"]
            self.road_ids = tuple(reply["roads"])
            self.road_edges = tuple(map(tuple, reply["edges"]))
            self.episode_id = reply["episode"]
            obs, *rest = reply["result"]
            observations = {key: np.asarray(value, dtype=np.int64) for key, value in obs.items()}
            self._state = next(iter(observations.values())).copy()
            return (observations, *rest)
        except (BrokenPipeError, queue.Empty, ValueError) as error:
            raise EpisodeFailure(f"container communication failed: {self.name}") from error

    def _start(self):
        self.name = f"rcrs-marl-{uuid4().hex}"
        self.responses = queue.Queue()
        log = self.logs / self.name
        log.mkdir()
        with (log / "worker.stderr").open("w") as errors:
            self.process = subprocess.Popen(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--init",
                    "-i",
                    "--network",
                    "none",
                    "--name",
                    self.name,
                    "--mount",
                    f"type=bind,source={log},target=/runtime/episodes",
                    self.image,
                    str(self.steps),
                    str(int(self.learning)),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errors,
                text=True,
            )

        def read(stream, responses):
            for line in stream:
                responses.put(line)
            responses.put(None)

        self.reader = threading.Thread(
            target=read, args=(self.process.stdout, self.responses), daemon=True
        )
        self.reader.start()

    def reset(self, seed=None, options=None):
        if not self.persistent or (self.process is not None and self.process.poll() is not None):
            self.close()
        self._state = None
        if self.process is None:
            self._start()
        try:
            obs, info = self._request("reset", seed=seed, options=options)
            roads = len(self.road_ids)
            if self._spaces is None:
                self._spaces = (
                    spaces.Box(
                        low=-1, high=np.iinfo(np.int32).max, shape=(roads + 2,), dtype=np.int64
                    ),
                    spaces.Discrete(roads + self.learning),
                )
            return obs, info
        except BaseException:
            self.close()
            raise

    def state(self):
        if self._state is None:
            raise RuntimeError("reset has not produced a state")
        return self._state.copy()

    def step(self, actions):
        if not self.agents or set(actions) != set(self.agents):
            raise ValueError("step requires one action per active police agent")
        if not all(self.action_space(agent).contains(value) for agent, value in actions.items()):
            raise ValueError("invalid road action")
        try:
            return self._request(
                "step", actions={key: int(value) for key, value in actions.items()}
            )
        except BaseException:
            self.close()
            raise

    def close(self):
        self.agents = []
        if self.process is None:
            return
        process = self.process
        self.process = None
        try:
            if process.poll() is None:
                process.stdin.write('{"method":"close"}\n')
                process.stdin.flush()
        except BrokenPipeError:
            pass
        finally:
            process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "stop", "--time", "2", self.name],
                capture_output=True,
                timeout=10,
                check=False,
            )
            process.wait(timeout=5)
        finally:
            self.reader.join(timeout=1)
            process.stdout.close()
