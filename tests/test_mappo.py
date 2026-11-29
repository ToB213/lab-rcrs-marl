import unittest
from types import SimpleNamespace

import numpy as np
import torch

from rcrs_marl.mappo import MAPPO, RewardWeights, RoadTask


class RoadTaskTest(unittest.TestCase):
    def setUp(self):
        self.env = SimpleNamespace(
            road_ids=(10, 20, 30), road_edges=((10, 20), (20, 30)), agents=["police_0", "police_1"]
        )
        self.task = RoadTask(self.env, RewardWeights())

    def test_wait_is_available_when_roads_are_clear_or_unknown(self):
        candidates, mask, _ = self.task.features(np.array([10, 20, 0, -1, 0]))
        self.assertEqual(MAPPO().policy(candidates, mask).sample().tolist(), [4, 4])
        self.assertEqual(self.task.translate(torch.tensor([4, 4])), {"police_0": 3, "police_1": 3})

    def test_continue_preserves_requested_road(self):
        self.task.translate(torch.tensor([1, 4]))
        _, mask, _ = self.task.features(np.array([10, 20, 0, 1, 0]))
        self.assertTrue(mask[0, 3])
        self.assertFalse(mask[1, 3])
        self.assertEqual(self.task.translate(torch.tensor([3, 4]))["police_0"], 1)

    def test_completion_reward_deduplicates_and_does_not_reward_first_observation(self):
        before = np.array([10, 20, 0, 2, -1])
        after = np.array([10, 20, 0, 0, 0])
        self.assertEqual(self.task.reward(before, after), (1.24, 1, 1))
        self.assertEqual(self.task.reward(before, after)[1], 0)


if __name__ == "__main__":
    unittest.main()
