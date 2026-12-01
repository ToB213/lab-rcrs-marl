"""Read area geometry and directed adjacency from RCRS map files."""

import math
from xml.etree import ElementTree as ET

GML = "{http://www.opengis.net/gml}"
RCR = "{urn:roborescue:map:gml}"
LINK = "{http://www.w3.org/1999/xlink}"


def _centroids(root):
    coordinates = {}
    for node in root.iter(GML + "Node"):
        coordinates[node.attrib[GML + "id"]] = tuple(
            map(float, node.find(".//" + GML + "coordinates").text.split(","))
        )
    segments = {}
    for edge in root.iter(GML + "Edge"):
        segments[edge.attrib[GML + "id"]] = {
            node.attrib["orientation"]: coordinates[node.attrib[LINK + "href"][1:]] for node in edge
        }
    centers = {}
    for kind in ("road", "building"):
        for area in root.iter(RCR + kind):
            points = [
                segments[edge.attrib[LINK + "href"][1:]][edge.attrib["orientation"]]
                for edge in area.iter(GML + "directedEdge")
            ]
            pairs = list(zip(points, points[1:] + points[:1], strict=True))
            areas = [a[0] * b[1] - b[0] * a[1] for a, b in pairs]
            total = math.fsum(areas)
            if not total:
                center = tuple(math.fsum(row) / len(points) for row in zip(*points, strict=True))
            else:
                center = tuple(
                    math.fsum(
                        (a[i] + b[i]) * weight for (a, b), weight in zip(pairs, areas, strict=True)
                    )
                    / (3 * total)
                    for i in range(2)
                )
            centers[int(area.attrib[GML + "id"])] = center
    return centers


def _adjacency(root):
    graph = {}
    for entity in root.iter():
        if entity.tag not in (RCR + "road", RCR + "building"):
            continue
        graph[int(entity.attrib[GML + "id"])] = {
            int(edge.attrib[RCR + "neighbour"])
            for edge in entity.iter(GML + "directedEdge")
            if RCR + "neighbour" in edge.attrib
        }
    return graph


def centroids(path):
    """Return road and building centers keyed by area ID."""
    return _centroids(ET.parse(path).getroot())


def read_map_geometry(path):
    """Return directed adjacency and area centers from one parse of the map."""
    root = ET.parse(path).getroot()
    return _adjacency(root), _centroids(root)
