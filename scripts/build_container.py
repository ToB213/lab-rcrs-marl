"""Build a local RCRS worker image from the pinned, built server and ADF sample."""

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server", type=Path)
    parser.add_argument("sample", type=Path)
    parser.add_argument("--tag", default="rcrs-marl-worker:local")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="rcrs-worker-") as directory:
        context = Path(directory)
        for name in ("pyproject.toml", "uv.lock", "scripts/prepare_phase1.py"):
            target = context / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        for name in ("src", "integrations/rcrs-java"):
            shutil.copytree(
                ROOT / name, context / name, ignore=shutil.ignore_patterns("__pycache__")
            )
        shutil.copyfile(ROOT / "integrations/container/Dockerfile", context / "Dockerfile")
        server = context / "server"
        server.mkdir()
        for name in ("maps", "jars", "lib", "scripts"):
            shutil.copytree(args.server / name, server / name)
        shutil.copyfile(args.server / "log4j.properties", server / "log4j.properties")
        shutil.copytree(
            args.sample,
            context / "sample",
            ignore=shutil.ignore_patterns(".*", "*.log*", "__pycache__"),
        )
        subprocess.run(["docker", "build", "-t", args.tag, str(context)], check=True)


if __name__ == "__main__":
    main()
