"""Prepare a dedicated copy of the built server and generated ADF project."""

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def use_straight_line_search(sample: Path):
    """Use geometric distance when ranking the generated sample's buildings."""
    matches = list((sample / "src").glob("*/module/complex/sample_search.py"))
    if len(matches) != 1:
        raise ValueError("expected one generated SampleSearch module")
    search = matches[0]
    code = search.read_text()
    old = "self._path_planning.get_distance(position, building_id)"
    if code.count(old) != 1:
        raise ValueError("expected the pinned sample's building-distance calculation")
    search.write_text(code.replace(old, "self._world_info.get_distance(position, building_id)"))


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
    use_straight_line_search(sample_copy)
    # The spawned ADF process only needs its adapter, not the training stack.
    adapter = sample_copy / "rcrs_marl"
    (adapter / "simulation").mkdir(parents=True, exist_ok=True)
    source = ROOT / "src/rcrs_marl"
    shutil.copyfile(source / "agent.py", adapter / "agent.py")
    shutil.copyfile(source / "simulation/adf_adapter.py", adapter / "simulation/adf_adapter.py")
    module = sample_copy / "config/module.yaml"
    text = module.read_text()
    old = "src.rcrs-sample-agent.module.complex.sample_road_detector.SampleRoadDetector"
    if text.count(old) != 1:
        raise ValueError("expected the generated sample's PoliceForce road detector")
    text = text.replace(old, "rcrs_marl.agent.ExternalRoadDetector")
    section, separator, tail = text.partition("DefaultTacticsPoliceForce:\n")
    police, next_section, rest = tail.partition("\n\n")
    clear = "adf_core_python.implement.action.default_extend_action_clear.DefaultExtendActionClear"
    if not separator or police.count(clear) != 1:
        raise ValueError("expected the generated sample's PoliceForce clear action")
    police = police.replace(clear, "rcrs_marl.agent.VertexSafeClear")
    module.write_text(section + separator + police + next_section + rest)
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
            *map(str, sorted((ROOT / "integrations/rcrs-java").glob("*.java"))),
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
