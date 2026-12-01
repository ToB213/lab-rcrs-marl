import unittest
from io import StringIO

from rcrs_marl.simulation.rescue_log import read_chain_tick


class RescueTelemetryTest(unittest.TestCase):
    def test_reads_consecutive_completed_ticks_from_one_stream(self):
        stream = StringIO(
            "RCRS_REPAIR 2 19:8\n"
            "RCRS_REPAIR 3 19:5,20:0\n"
            "RCRS_CHAIN 3 19 100 19 22 30 9990\n"
            "RCRS_STATE 3 ignored\n"
            "RCRS_REPAIR 4 19:0,20:0\n"
            "RCRS_CHAIN 4 20 100 19 22 30 9980\n"
            "RCRS_STATE 4 ignored\n"
        )
        self.assertEqual(read_chain_tick(stream, 3), ([19, 100, 19, 22, 30, 9990], {19: 5, 20: 0}))
        self.assertEqual(read_chain_tick(stream, 4), ([20, 100, 19, 22, 30, 9980], {19: 0, 20: 0}))

    def test_missing_required_record_does_not_consume_next_tick(self):
        stream = StringIO(
            "RCRS_CHAIN 3 19 100 19 22 30 9990\n"
            "RCRS_STATE 3 ignored\n"
            "RCRS_REPAIR 4 19:0\n"
            "RCRS_CHAIN 4 20 100 19 22 30 9980\n"
            "RCRS_STATE 4 ignored\n"
        )
        with self.assertRaisesRegex(RuntimeError, "missing rescue chain telemetry at 3"):
            read_chain_tick(stream, 3)
        self.assertEqual(read_chain_tick(stream, 4), ([20, 100, 19, 22, 30, 9980], {19: 0}))
