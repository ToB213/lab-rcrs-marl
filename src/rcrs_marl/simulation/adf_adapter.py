"""ADF road detector driven by a per-episode action mailbox."""

import json
import os
import time
from pathlib import Path

from adf_core_python.core.agent.action.common.action_rest import ActionRest
from adf_core_python.core.component.module.complex.road_detector import RoadDetector
from adf_core_python.implement.default_loader import DefaultLoader
from adf_core_python.implement.tactics.default_tactics_police_force import DefaultTacticsPoliceForce
from rcrscore.entities import EntityID, Road


def requested_road(step, agent_id):
    action_file = Path(os.environ["RCRS_MAILBOX"]) / f"actions-{step}.json"
    deadline = time.monotonic() + (45 if step == 4 else 5)
    while True:
        try:
            return json.loads(action_file.read_text())[str(agent_id)]
        except FileNotFoundError:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"missing external action for timestep {step}") from None
            time.sleep(0.005)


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


class ExternalPoliceTactics(DefaultTacticsPoliceForce):
    def think(self, agent_info, *args):
        step = agent_info.get_time()
        if step > 3 and requested_road(step, agent_info.get_entity_id()) is None:
            return ActionRest()
        return super().think(agent_info, *args)


class ExternalLoader(DefaultLoader):
    def get_tactics_police_force(self):
        return ExternalPoliceTactics()
