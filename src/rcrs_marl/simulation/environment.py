"""Minimal PettingZoo environment for two RCRS police agents."""

import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path
from random import SystemRandom
from typing import ClassVar
from uuid import uuid4

import numpy as np
from gymnasium import spaces
from pettingzoo import ParallelEnv


class EpisodeFailure(RuntimeError):
    """An incomplete episode that must be discarded by the caller."""


class RCRSEnv(ParallelEnv):
    metadata: ClassVar = {"name": "rcrs_phase1_v0", "render_modes": []}
    warmup = 3

    def __init__(
        self,
        workspace: Path,
        steps: int = 5,
        *,
        learning: bool = False,
        port: int | None = None,
        map_dir: Path | None = None,
        action_timeout: int = 3,
        ambulance_target: int | None = None,
        transport_refuge: int | None = None,
        shared_road_state: bool = False,
    ):
        if steps < 1:
            raise ValueError("an episode requires at least one controlled step")
        self.workspace = workspace.resolve()
        self.server = self.workspace / "server"
        if not (self.server / "jars/rcrs-marl.jar").is_file():
            raise ValueError("prepare the RCRS workspace before running the environment")
        self.map_dir = map_dir.resolve() if map_dir is not None else self.server / "maps/phase1"
        if not all((self.map_dir / name).is_file() for name in ("map.gml", "scenario.xml")):
            raise ValueError(f"expected map.gml and scenario.xml in {self.map_dir}")
        if action_timeout < 1:
            raise ValueError("action_timeout must be positive")
        self.action_timeout = action_timeout
        self.steps = steps
        self.learning = learning
        if ambulance_target is not None and not learning:
            raise ValueError("fixed ambulance target requires learning mode")
        self.ambulance_target = ambulance_target
        if transport_refuge is not None and ambulance_target is None:
            raise ValueError("transport refuge requires a fixed ambulance target")
        self.transport_refuge = transport_refuge
        if shared_road_state and transport_refuge is None:
            raise ValueError("shared road state requires rescue transport mode")
        self.shared_road_state = shared_road_state
        self.fixed_port = port
        self.possible_agents = ["police_0", "police_1"]
        self.agents = []
        self._processes = []
        self._cursor = 0
        self._spaces = {}
        self._tick = 0
        self._state = None

    def observation_space(self, agent):
        return self._spaces["observation"]

    def action_space(self, agent):
        return self._spaces["action"]

    def _launch(self, argv, cwd, output, env=None):
        with output.open("wb") as stream:
            process = subprocess.Popen(
                argv, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, env=env
            )
        self._processes.append(process)
        return process

    def _wait(self, callback, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            result = callback()
            if result is not None:
                return result
            if any(p.poll() is not None for p in self._processes):
                raise EpisodeFailure(f"process exited before completing protocol: {self.episode}")
            time.sleep(0.005)
        raise EpisodeFailure(f"timed out waiting for simulator: {self.episode}")

    @staticmethod
    def _pairs_list(encoded):
        return [tuple(map(int, pair.split(":"))) for pair in encoded.split(",")]

    @staticmethod
    def _pairs(encoded):
        return dict(RCRSEnv._pairs_list(encoded))

    def _read_state(self, tick):
        with self.stdout.open() as stream:
            stream.seek(self._cursor)
            while line := stream.readline():
                if not line.endswith("\n"):
                    break
                self._cursor = stream.tell()
                if line.startswith("RCRS_DEADLINE "):
                    raise EpisodeFailure(line.strip())
                if line.startswith("RCRS_GRAPH "):
                    self.road_edges = tuple(self._pairs_list(line.strip().split()[1]))
                    continue
                if not line.startswith("RCRS_STATE "):
                    continue
                _, step, police, roads, *accepted = line.split()
                step = int(step)
                if step < tick:
                    continue
                if step != tick:
                    raise EpisodeFailure(f"expected step {tick}, received {step}")
                commands = set(map(int, accepted[0].split(","))) if accepted else set()
                return self._pairs(police), self._pairs(roads), commands
        return None

    def _snapshot(self, police, roads):
        self._state = np.array(
            [*(police[ident] for ident in self._ids), *(roads[road] for road in self.road_ids)],
            dtype=np.int64,
        )
        return {agent: self._state.copy() for agent in self.agents}

    def state(self):
        if self._state is None:
            raise RuntimeError("reset has not produced a state")
        return self._state.copy()

    @staticmethod
    def _available_port_pair():
        # RCRS listens on both the configured port and its successor. The local
        # client ephemeral ports should not be used for either listener.
        for port in SystemRandom().sample(range(30000, 45000, 2), 64):
            with socket.socket() as binary, socket.socket() as text:
                try:
                    binary.bind(("", port))
                    text.bind(("", port + 1))
                except OSError:
                    continue
                return port
        raise EpisodeFailure("could not find two consecutive free listener ports")

    def reset(self, seed=None, options=None):
        self.close()
        self._state = None
        self.episode = self.workspace / "episodes" / uuid4().hex
        self.episode.mkdir(parents=True)
        self.stdout = self.episode / "kernel.out"
        self._cursor = 0
        self.road_edges = ()
        self._tick = self.warmup
        server = self.server
        adf = self.workspace / "adf"
        self.port = self.fixed_port or self._available_port_pair()
        # RCRS uses the scenario seed for entity IDs and initial conditions.
        self.seed = 1023 if seed is None else int(seed)
        try:
            self._launch(
                [
                    "java",
                    "-Djava.awt.headless=true",
                    f"-Drcrsmarl.actionSeconds={self.action_timeout}",
                    f"-Drcrsmarl.firstActionSeconds={max(45, self.action_timeout) if self.fixed_port else self.action_timeout}",
                    f"-Dlog4j.configuration=file:{server}/log4j.properties",
                    f"-Dlog4j.log.dir={self.episode}",
                    "-cp",
                    f"{server}/jars/*:{server}/lib/*",
                    "kernel.StartKernel",
                    "-c",
                    str(server / "maps/test/config/phase1.cfg"),
                    "--nogui",
                    "--nomenu",
                    f"--gis.map.dir={self.map_dir}",
                    f"--kernel.port={self.port}",
                    f"--kernel.timesteps={self.warmup + self.steps}",
                    "--kernel.commandcollectors=rcrsmarl.DeadlineCollector",
                    "--kernel.startup.connect-time=30000",
                    *(
                        ["--kernel.agents.auto=rcrsmarl.FixedCivilian*n"]
                        if self.ambulance_target is not None
                        else []
                    ),
                    f"--random.seed={self.seed}",
                    f"--kernel.logname={self.episode}/rescue.log.7z",
                ],
                server / "scripts",
                self.stdout,
            )

            def listening():
                log = self.episode / "kernel.log"
                if log.exists() and "Couldn't start kernel" in log.read_text():
                    raise EpisodeFailure(f"kernel startup failed: {log}")
                try:
                    with socket.create_connection(("127.0.0.1", self.port + 1), timeout=0.1):
                        return True
                except OSError:
                    return None

            self._wait(listening, 12)
            launcher = (adf / "config/launcher.yaml").read_text()
            launcher = re.sub(r"(?m)^  port: 27931$", f"  port: {self.port}", launcher)
            launcher = re.sub(r"(?m)^( +count:) \d+$", r"\1 0", launcher)
            launcher = launcher.replace("police:\n        count: 0", "police:\n        count: 2", 1)
            agent_env = {**os.environ, "RCRS_MAILBOX": str(self.episode)}
            if self.ambulance_target is not None:
                launcher = launcher.replace(
                    "ambulance:\n        count: 0", "ambulance:\n        count: 1", 1
                )
                agent_env["RCRS_AMBULANCE_TARGET"] = str(self.ambulance_target)
            if self.transport_refuge is not None:
                launcher = launcher.replace("fire:\n        count: 0", "fire:\n        count: 1", 1)
                agent_env["RCRS_TRANSPORT_REFUGE"] = str(self.transport_refuge)
                if self.shared_road_state:
                    agent_env["RCRS_SHARED_ROAD_STATE"] = "1"
            if self.learning:
                launcher += (
                    "\nadf_core_python:\n  launcher:\n    loader: rcrs_marl.agent.ExternalLoader\n"
                )
            launch_config = self.episode / "launcher.yaml"
            launch_config.write_text(launcher)
            self._launch(
                [
                    str(adf / ".venv/bin/python"),
                    "-c",
                    (
                        "import sys; from adf_core_python.launcher import Launcher; "
                        "Launcher(sys.argv.pop(1)).launch()"
                    ),
                    str(launch_config),
                    "--logger-file-name",
                    str(self.episode / "adf.log"),
                ],
                adf,
                self.episode / "adf.out",
                agent_env,
            )
            police, roads, _ = self._wait(lambda: self._read_state(self.warmup), 35)
            if len(police) != 2 or not roads:
                raise EpisodeFailure("expected two police agents and at least one road")
            connected = set(
                re.findall(
                    r"Agent (\d+).* acknowledged",
                    (self.episode / "kernel.log").read_text(),
                )
            )
            if not {str(ident) for ident in police} <= connected:
                raise EpisodeFailure("both police agents must be connected before reset returns")
            self._ids = sorted(police)
            self.road_ids = tuple(sorted(roads))
            if not self._spaces:
                self._spaces = {
                    "action": spaces.Discrete(len(self.road_ids) + self.learning),
                    "observation": spaces.Box(
                        low=-1,
                        high=np.iinfo(np.int32).max,
                        shape=(2 + len(self.road_ids),),
                        dtype=np.int64,
                    ),
                }
            if self.action_space(None).n != len(self.road_ids) + self.learning:
                raise EpisodeFailure("road space changed between episodes")
            self.agents = self.possible_agents.copy()
            return self._snapshot(police, roads), {agent: {} for agent in self.agents}
        except BaseException:
            self.close()
            raise

    def step(self, actions):
        if not self.agents or set(actions) != set(self.agents):
            raise ValueError("step requires one action per active police agent")
        if not all(self.action_space(agent).contains(actions[agent]) for agent in self.agents):
            raise ValueError("invalid road action")
        current = self.agents.copy()
        self._tick += 1
        try:
            targets = {
                ident: (
                    None if actions[agent] == len(self.road_ids) else self.road_ids[actions[agent]]
                )
                for agent, ident in zip(current, self._ids, strict=True)
            }
            if self.shared_road_state:
                road_state = dict(zip(self.road_ids, self.state()[2:].tolist(), strict=True))
                pending_roads = self.episode / "roads.tmp"
                pending_roads.write_text(json.dumps(road_state))
                pending_roads.replace(self.episode / f"roads-{self._tick}.json")
            pending = self.episode / "actions.tmp"
            pending.write_text(json.dumps(targets))
            pending.replace(self.episode / f"actions-{self._tick}.json")
            police, roads, accepted = self._wait(
                lambda: self._read_state(self._tick), self.action_timeout + 5
            )
            if accepted != set(self._ids):
                raise EpisodeFailure(f"step {self._tick} did not accept both police actions")
            truncated = self._tick == self.warmup + self.steps
            observations = self._snapshot(police, roads)
            if truncated:
                log = self.episode / "kernel.log"

                def shutdown():
                    return True if "Kernel has shut down" in log.read_text() else None

                self._wait(shutdown, 5)
                self.close()
            return (
                observations,
                dict.fromkeys(current, 0.0),
                dict.fromkeys(current, False),
                dict.fromkeys(current, truncated),
                {
                    agent: {"timestep": self._tick, "road": targets[ident]}
                    for agent, ident in zip(current, self._ids, strict=True)
                },
            )
        except BaseException:
            self.close()
            raise

    def close(self):
        self.agents = []
        for process in reversed(self._processes):
            if process.poll() is None:
                process.terminate()
        for process in self._processes:
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self._processes.clear()
