"""ADF road detector driven by a per-episode action mailbox."""

import json
import os
import time
from pathlib import Path

from adf_core_python.core.component.module.complex.road_detector import RoadDetector
from rcrscore.entities import EntityID, Road


class ExternalRoadDetector(RoadDetector):
    def calculate(self):
        step = self._agent_info.get_time()
        self._external_target = None
        if step <= 3:
            return self
        action_file = Path(os.environ["RCRS_MAILBOX"]) / f"actions-{step}.json"
        deadline = time.monotonic() + 5
        while True:
            try:
                actions = json.loads(action_file.read_text())
                break
            except FileNotFoundError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"missing external action for timestep {step}")
                time.sleep(0.005)
        target = EntityID(actions[str(self._agent_info.get_entity_id())])
        if not isinstance(self._world_info.get_entity(target), Road):
            raise TypeError(f"target entity is not a road: {target}")
        self._external_target = target
        return self

    def get_target_entity_id(self):
        return self._external_target
