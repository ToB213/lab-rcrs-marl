"""ADF road detector driven by a per-episode action mailbox."""

import json
import os
import time
from collections import deque
from pathlib import Path

from adf_core_python.core.agent.action.ambulance.action_load import ActionLoad
from adf_core_python.core.agent.action.ambulance.action_rescue import ActionRescue
from adf_core_python.core.agent.action.ambulance.action_unload import ActionUnload
from adf_core_python.core.agent.action.common.action_move import ActionMove
from adf_core_python.core.agent.action.common.action_rest import ActionRest
from adf_core_python.core.agent.action.police.action_clear import ActionClear
from adf_core_python.core.component.module.complex.road_detector import RoadDetector
from adf_core_python.implement.action.default_extend_action_clear import DefaultExtendActionClear
from adf_core_python.implement.default_loader import DefaultLoader
from adf_core_python.implement.tactics.default_tactics_ambulance_team import (
    DefaultTacticsAmbulanceTeam,
)
from adf_core_python.implement.tactics.default_tactics_fire_brigade import DefaultTacticsFireBrigade
from adf_core_python.implement.tactics.default_tactics_police_force import DefaultTacticsPoliceForce
from rcrscore.entities import Civilian, EntityID, Road
from rcrscore.entities.area import Area


def read_mailbox(step, name):
    path = Path(os.environ["RCRS_MAILBOX"]) / f"{name}-{step}.json"
    deadline = time.monotonic() + (45 if step == 4 else 5)
    while True:
        try:
            return json.loads(path.read_text())
        except FileNotFoundError:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"missing {name} mailbox for timestep {step}") from None
            time.sleep(0.005)


def requested_road(step, agent_id):
    return read_mailbox(step, "actions")[str(agent_id)]


class ExternalRoadDetector(RoadDetector):
    def calculate(self):
        step = self._agent_info.get_time()
        self._external_target = None
        if step > 3:
            value = requested_road(step, self._agent_info.get_entity_id())
            if value is not None:
                target = EntityID(value)
                if not isinstance(self._world_info.get_entity(target), Road):
                    raise TypeError(f"target entity is not a road: {target}")
                self._external_target = target
        return self

    def get_target_entity_id(self):
        return self._external_target


class VertexSafeClear(DefaultExtendActionClear):
    def _get_area_clear_action(self, police_entity, road):
        try:
            return super()._get_area_clear_action(police_entity, road)
        except ZeroDivisionError:
            # A vertex under the agent has no direction for a vector clear.
            point = police_entity.get_x(), police_entity.get_y()
            for blockade in self.world_info.get_blockades(road):
                apexes = blockade.get_apexes() or []
                if point in zip(apexes[:-2:2], apexes[1:-1:2], strict=True):
                    return ActionClear(blockade)
            raise


class ExternalPoliceTactics(DefaultTacticsPoliceForce):
    def think(self, agent_info, *args):
        step = agent_info.get_time()
        if step <= 3 and "RCRS_AMBULANCE_TARGET" in os.environ:
            return ActionRest()
        if step > 3 and requested_road(step, agent_info.get_entity_id()) is None:
            return ActionRest()
        return super().think(agent_info, *args)


class FixedTargetAmbulance(DefaultTacticsAmbulanceTeam):
    def think(self, agent_info, world_info, *args):
        source = agent_info.get_position_entity_id()
        target = EntityID(int(os.environ["RCRS_AMBULANCE_TARGET"]))
        if source is None or source == target or agent_info.get_time() <= 3:
            return ActionRest()
        return fixed_route(agent_info, world_info, source, target)


def fixed_route(agent_info, world_info, source, target):
    if source is None:
        return ActionRest()
    blocked = set() if os.environ.get("RCRS_TRACE_AMBULANCE") == "1" else None
    shared = (
        read_mailbox(agent_info.get_time(), "roads")
        if os.environ.get("RCRS_SHARED_ROAD_STATE") == "1"
        else {}
    )

    def trace(path):
        if blocked is not None:
            record = {
                "timestep": agent_info.get_time(),
                "source": source.get_value(),
                "agent": agent_info.get_entity_id().get_value(),
                "excluded_roads": sorted(blocked),
                "path": [area.get_value() for area in path],
            }
            print(f"RCRS_AMBULANCE_ROUTE {json.dumps(record)}", flush=True)

    frontier = deque([source])
    parent = {source: None}
    while frontier:
        current = frontier.popleft()
        if current == target:
            path = []
            while current is not None:
                path.append(current)
                current = parent[current]
            path.reverse()
            trace(path)
            return ActionMove(path)
        area = world_info.get_entity(current)
        if not isinstance(area, Area):
            continue
        for neighbor in sorted(area.get_neighbors(), key=lambda ident: ident.get_value()):
            if neighbor in parent:
                continue
            entity = world_info.get_entity(neighbor)
            if not isinstance(entity, Area):
                continue
            if isinstance(entity, Road):
                count = shared.get(str(neighbor.get_value()), -1)
                closed = count > 0 if count >= 0 else bool(entity.get_blockades())
                if closed:
                    if blocked is not None:
                        blocked.add(neighbor.get_value())
                    continue
            parent[neighbor] = current
            frontier.append(neighbor)
    trace([])
    return ActionRest()


def rescue_civilian(world_info):
    civilians = world_info.get_entities_of_types([Civilian])
    return next(iter(civilians), None)


class FixedRescueFireBrigade(DefaultTacticsFireBrigade):
    def think(self, agent_info, world_info, *args):
        if agent_info.get_time() <= 3:
            return ActionRest()
        civilian = rescue_civilian(world_info)
        if civilian is not None and civilian.get_buriedness() == 0:
            return ActionRest()
        source = agent_info.get_position_entity_id()
        target = EntityID(int(os.environ["RCRS_AMBULANCE_TARGET"]))
        if source == target:
            return ActionRest() if civilian is None else ActionRescue(civilian.get_entity_id())
        return fixed_route(agent_info, world_info, source, target)


class FixedTransportAmbulance(DefaultTacticsAmbulanceTeam):
    def think(self, agent_info, world_info, *args):
        if agent_info.get_time() <= 3:
            return ActionRest()
        civilian = rescue_civilian(world_info)
        source = agent_info.get_position_entity_id()
        refuge = EntityID(int(os.environ["RCRS_TRANSPORT_REFUGE"]))
        if civilian is not None and civilian.get_position() == agent_info.get_entity_id():
            if source == refuge:
                return ActionUnload()
            return fixed_route(agent_info, world_info, source, refuge)
        if civilian is not None and civilian.get_position() == refuge:
            return ActionRest()
        target = EntityID(int(os.environ["RCRS_AMBULANCE_TARGET"]))
        if source == target:
            return (
                ActionRest()
                if civilian is None or civilian.get_buriedness() != 0
                else ActionLoad(civilian.get_entity_id())
            )
        return fixed_route(agent_info, world_info, source, target)


class ExternalLoader(DefaultLoader):
    def get_tactics_fire_brigade(self):
        if "RCRS_TRANSPORT_REFUGE" in os.environ:
            return FixedRescueFireBrigade()
        return super().get_tactics_fire_brigade()

    def get_tactics_ambulance_team(self):
        if "RCRS_TRANSPORT_REFUGE" in os.environ:
            return FixedTransportAmbulance()
        if "RCRS_AMBULANCE_TARGET" in os.environ:
            return FixedTargetAmbulance()
        return super().get_tactics_ambulance_team()

    def get_tactics_police_force(self):
        return ExternalPoliceTactics()
