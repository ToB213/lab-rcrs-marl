"""Write a standalone RCRS map and scenario in an experiment directory."""

import shutil
from xml.etree import ElementTree as ET

SCENARIO_NAMESPACE = "urn:roborescue:map:scenario"


def write_scenario(map_file, directory, placements):
    shutil.copyfile(map_file, directory / "map.gml")
    namespace = f"{{{SCENARIO_NAMESPACE}}}"
    root = ET.Element(namespace + "scenario")
    for kind, positions in placements.items():
        for position in positions:
            ET.SubElement(root, namespace + kind, {namespace + "location": str(position)})
    ET.register_namespace("scenario", SCENARIO_NAMESPACE)
    ET.ElementTree(root).write(directory / "scenario.xml", encoding="UTF-8", xml_declaration=True)


def write_rescue_chain_scenario(map_file, directory, case):
    """Write the common placements for a three-role rescue case."""
    write_scenario(
        map_file,
        directory,
        {
            "civilian": [case["civilian"]],
            "ambulanceteam": [case["ambulance"]],
            "firebrigade": [case["fire"]],
            "policeforce": case["police"],
            "refuge": [case["refuge"]],
        },
    )
