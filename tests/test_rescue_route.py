import unittest

from benchmarks.rescue_route import assign_route, route_blockers


class RescueRouteTest(unittest.TestCase):
    def setUp(self):
        self.graph = {1: {2, 3}, 2: {4}, 3: {4}, 4: set()}
        self.centers = {1: (0, 0), 2: (1, 0), 3: (1, 3), 4: (2, 0)}

    def test_origin_is_a_task_even_if_downstream_path_is_clear(self):
        self.assertEqual(route_blockers(self.graph, self.centers, {1: 1}, {1: 15}, 1, 4), [1])

    def test_route_changes_when_shortest_geometric_path_is_costly(self):
        roads = {1: 1, 2: 1, 3: 1}
        self.assertEqual(
            route_blockers(self.graph, self.centers, roads, {1: 2, 2: 15, 3: 1}, 1, 4),
            [1, 3],
        )

    def test_independent_and_assigned_share_priorities_and_allow_help(self):
        cases = [
            (False, [1, 2], {"a": 1, "b": 1}),
            (True, [1, 2], {"a": 2, "b": 1}),
            (True, [1], {"a": 1, "b": 1}),
        ]
        for mode, priorities, expected in cases:
            self.assertEqual(
                assign_route(["a", "b"], [2, 1], priorities, self.centers, coordinated=mode),
                expected,
            )


if __name__ == "__main__":
    unittest.main()
