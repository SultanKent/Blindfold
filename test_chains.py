import tempfile
import unittest
from pathlib import Path

from chains import audit_chains, verify_quotient


class Chains(unittest.TestCase):
    def test_long_routes_and_negative_bridge(self):
        train=[(0,1,1,0),(1,2,1,1),(2,3,1,2),(3,4,0,3),(4,5,1,4)]
        probes=[(0,3,0),(1,5,1)]
        result,cuts=audit_chains(train,probes,set())
        self.assertEqual(result["before"]["same_only"],1)
        self.assertEqual(result["before"]["different_only"],1)
        self.assertEqual(result["extended"]["exposed"],0)
        with tempfile.TemporaryDirectory() as tmp:
            for blocked,expected in ((set(),2),(cuts,0)):
                self.assertEqual(verify_quotient(train,probes,blocked,
                                 Path(tmp)/f"graph{expected}.rl"),expected)

    def test_two_negative_edges_are_inconclusive(self):
        result,cuts=audit_chains([(0,1,0,0),(1,2,0,1)],[(0,2,0)],set())
        self.assertEqual(result["before"]["exposed"],0)
        self.assertFalse(cuts)
