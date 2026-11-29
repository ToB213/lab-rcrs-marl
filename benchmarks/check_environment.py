"""Check the Parallel API and recovery from a missing agent response."""

import argparse
import signal
import socket
from pathlib import Path

from pettingzoo.test import parallel_api_test

from rcrs_marl.environment import EpisodeFailure, RCRSEnv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    env = RCRSEnv(args.workspace, steps=3)
    try:
        parallel_api_test(env, num_cycles=3)
        env.reset(seed=1023)
        owned = env._processes.copy()
        port = env.port
        owned[-1].send_signal(signal.SIGSTOP)
        try:
            env.step(dict.fromkeys(env.agents, 0))
        except EpisodeFailure as error:
            assert "RCRS_DEADLINE step=4" in str(error), error
        else:
            raise AssertionError("missing responses were accepted")
        assert not env.agents and all(process.poll() is not None for process in owned)
        for listener_port in (port, port + 1):
            with socket.socket() as probe:
                probe.settimeout(1)
                assert probe.connect_ex(("127.0.0.1", listener_port)) != 0
        env.reset(seed=1023)
        env.step(dict.fromkeys(env.agents, 0))
        print("Deadline fault, process cleanup, port release, and reset recovery passed.")
    finally:
        env.close()


if __name__ == "__main__":
    main()
