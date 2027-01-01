import sys
import unittest
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stability_candidates import distortions, predict


class CandidateTests(unittest.TestCase):
    def test_each_family_has_eight_reproducible_crops(self):
        source = np.full((112, 112, 3), 180, dtype=np.uint8)
        samples = list(distortions(source))
        counts = Counter(name for name, _ in samples)
        self.assertEqual(len(counts), 5)
        self.assertEqual(set(counts.values()), {8})
        for (_, a), (_, b) in zip(samples, distortions(source), strict=True):
            self.assertEqual(a.shape, source.shape)
            np.testing.assert_array_equal(a, b)
        self.assertTrue((source == 180).all())

    def test_held_out_targets_cannot_change_predictions(self):
        rng = np.random.default_rng(7)
        x, y = rng.random((40, 9)), rng.random(40)
        x[:, 2] = 0
        test = np.arange(40) % 5 == 3
        before = dict(predict(x, y, test))
        y[test] = np.nan
        for name, values in predict(x, y, test):
            self.assertEqual(values.shape, (8,))
            self.assertTrue(np.isfinite(values).all())
            np.testing.assert_array_equal(values, before[name])
