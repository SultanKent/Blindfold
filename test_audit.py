import csv
import tempfile
import unittest
from pathlib import Path

from blindfold import audit, encode, repair, survival
from lab import query


class AuditTests(unittest.TestCase):
    def test_label_blind(self):
        train = [(1, 0, 1, 0), (1, 2, 1, 1), (2, 3, 0, 2), (3, 4, 0, 3)]
        probes = [(0, 2, 1, 0), (1, 3, 0, 1), (2, 4, 0, 2)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = root / "a", root / "b"
            a.mkdir()
            b.mkdir()
            original, curve, _ = audit(train, probes, a)
            flipped, _, _ = audit(train, [(x,y,1-v,i) for x,y,v,i in probes], b)
            for name in ("witnesses.csv", "quarantine.csv"):
                self.assertEqual((a / name).read_bytes(), (b / name).read_bytes())
            self.assertEqual(original["correct"], 3)
            self.assertEqual(flipped["correct"], 0)
            self.assertEqual(original["covered"], 2)
            self.assertEqual(curve, [2, 0])

    def test_example(self):
        self.assertEqual(len(query()), 4)
        self.assertEqual(len(query([0, 2, 5, 7])), 0)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            from lab import EXAMPLE, read_csv
            ids = {}
            train, valid = [encode(read_csv(EXAMPLE / f), ids)
                            for f in ("train.csv", "validation.csv")]
            result, _, _ = audit(train, valid, root)
            self.assertEqual(result["conflicts"], 1)
            self.assertEqual(result["verified_remaining"], 0)
            with (root / "predictions.csv").open() as f:
                self.assertEqual([r["used_fallback"] for r in csv.DictReader(f)], list("0011"))

    def test_repeat_pairs(self):
        paths = [{"left_id": 4, "right_id": i} for i in [1, 2, 2, 3]]
        self.assertEqual(repair(paths)[0], [4])
        self.assertEqual(survival(paths, [2, 4]), [4, 2, 0])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            encode([("x", "y", 2, 0)], {})

if __name__ == "__main__":
    unittest.main()
