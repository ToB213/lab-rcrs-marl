"""Prepare a dedicated copy of the built server and generated ADF project."""

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prepare(server: Path, sample: Path, workspace: Path):
    if workspace.exists():
        raise FileExistsError(f"choose a new workspace: {workspace}")
    if not (server / "jars/kernel.jar").is_file():
        raise ValueError("build the pinned RCRS server before preparing the runtime")
    workspace.mkdir(parents=True)
    runtime = workspace / "server"
    runtime.mkdir()
    for name in ("maps", "jars", "lib", "scripts"):
        shutil.copytree(server / name, runtime / name)
    shutil.copyfile(server / "log4j.properties", runtime / "log4j.properties")
    sample_copy = workspace / "adf"
    shutil.copytree(sample, sample_copy, ignore=shutil.ignore_patterns(".venv", ".*", "*.log*"))
    shutil.copytree(ROOT / "src/rcrs_marl", sample_copy / "rcrs_marl")
    module = sample_copy / "config/module.yaml"
    text = module.read_text()
    old = "src.rcrs-sample-agent.module.complex.sample_road_detector.SampleRoadDetector"
    if text.count(old) != 1:
        raise ValueError("expected the generated sample's PoliceForce road detector")
    module.write_text(text.replace(old, "rcrs_marl.agent.ExternalRoadDetector"))
    subprocess.run(
        ["uv", "sync", "--locked", "--no-dev", "--python", "3.13"], cwd=sample_copy, check=True
    )

    config = runtime / "maps/test/config"
    inline = (config / "kernel-inline.cfg").read_text()
    excluded = (
        "kernel.viewers.auto",
        "kernel.agents.auto",
        "FireSimulatorWrapper",
        "IgnitionSimulator",
    )
    profile = "\n".join(
        line for line in inline.splitlines() if not any(token in line for token in excluded)
    )
    (config / "phase1.cfg").write_text(
        profile + "\nkernel.agents.auto +: sample.SampleCivilian*n"
        "\nkernel.viewers.auto +: rcrsmarl.StateViewer\n"
    )
    map_dir = runtime / "maps/phase1"
    shutil.copytree(runtime / "maps/test/map", map_dir)
    scenario = map_dir / "scenario.xml"
    text = scenario.read_text().replace("scenario:firebrigade", "scenario:policeforce")
    scenario.write_text(
        "\n".join(line for line in text.splitlines() if "scenario:ambulanceteam" not in line) + "\n"
    )

    classes = workspace / "classes"
    classes.mkdir()
    classpath = f"{runtime}/jars/*:{runtime}/lib/*"
    subprocess.run(
        [
            "javac",
            "-proc:none",
            "-cp",
            classpath,
            "-d",
            str(classes),
            *map(str, sorted((ROOT / "java").glob("*.java"))),
        ],
        check=True,
    )
    subprocess.run(
        ["jar", "cf", str(runtime / "jars/rcrs-marl.jar"), "-C", str(classes), "."],
        check=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("server", "sample", "workspace"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    prepare(args.server.resolve(), args.sample.resolve(), args.workspace.resolve())
