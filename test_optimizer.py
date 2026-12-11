"""Exhaustive independent tests for reductions, expansion and solver results."""
import itertools
import random
import unittest
from importlib.util import find_spec

from optimize import solve


def oracle(n,edges):
    for size in range(n+1):
        for c in itertools.combinations(range(n),size):
            if all(a in c or b in c for a,b in edges):
                return size


@unittest.skipUnless(find_spec("ortools"),"install requirements-optimize.txt")
class ExactTests(unittest.TestCase):
    def check_graph(self,n,edges):
        rows=[{"left_id":a,"right_id":b} for a,b in edges]
        chosen,lb,_,_=solve(rows)
        self.assertEqual(len(chosen),oracle(n,edges))
        self.assertEqual(lb,len(chosen))
        self.assertTrue(all(a in chosen or b in chosen for a,b in edges))

    def test_exhaustive(self):
        edges=list(itertools.combinations(range(5),2))
        for mask in range(1024):
            self.check_graph(5,[edge for i,edge in enumerate(edges) if mask & (1<<i)])

    def test_random(self):
        rng=random.Random(2026)
        for n in range(6,13):
            for density in (.15,.32,.47,.62,.89):
                self.check_graph(n,[e for e in itertools.combinations(range(n),2)
                                    if rng.random()<density])

    def test_real_example(self):
        rows=[219994,312357,4065,330177,198531]
        chosen,lb,_,_=solve([{"left_id":a,"right_id":b} for a,b in zip(rows,rows[1:])])
        self.assertEqual(chosen,[312357,330177])
        self.assertEqual(lb,2)
