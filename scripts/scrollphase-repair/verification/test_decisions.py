"""Offline tests for cross-CPU comparisons. No detector or upstream files."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

import decisions
import ink


class Decisions(unittest.TestCase):
    def setUp(self):
        # Twenty certain negatives allow one false positive. The last value
        # has no label, but a decision change there must still be reported.
        self.scores = np.arange(22.0)
        self.truth = np.arange(22) == 20
        self.certain = np.arange(22) != 21
        self.frozen = self.scores >= 19

    def compare(self):
        return decisions.compare(self.scores, self.truth, self.certain, self.frozen)

    def test_order_preserving_change(self):
        self.scores += 0.03125
        result = self.compare()
        self.assertEqual(result["threshold"], 19.03125)
        self.assertEqual(result["changed_pixels"], 0)

    def test_changed_unknown_pixel(self):
        self.scores[-1] = 0
        result = self.compare()
        self.assertEqual(result["changed_pixels"], 1)
        self.assertEqual(result["changed_certain_pixels"], 0)

    def test_equal_counts_do_not_hide_swapped_calls(self):
        self.scores[18], self.scores[19] = 19, 18
        result = self.compare()
        self.assertEqual(result["changed_pixels"], 2)
        self.assertEqual(result["gained_false"], 1)
        self.assertEqual(result["lost_false"], 1)
        self.assertEqual(result["lost_hits"], 0)

    def test_whole_negative_tie(self):
        self.scores[18] = 19
        result = self.compare()
        self.assertEqual(result["threshold"], 20)
        self.assertEqual(result["lost_false"], 1)

    def test_changed_hit(self):
        self.scores[20] = -1
        self.assertEqual(self.compare()["lost_hits"], 1)

    def test_nonfinite_even_when_uncertain(self):
        self.scores[-1] = np.nan
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            self.compare()

    def test_one_bit_fails_report(self):
        row = dict(changed_pixels=1, changed_certain_pixels=0, exact_logit_hashes=0,
                   winding_abs_ap_change=0.0, gap_abs_ap_changes=[0.0])
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(SystemExit, "DIFFERENT"):
            decisions.report([row])

    def test_ap_support(self):
        self.assertIsNone(decisions.gap_ap({"ap": ""}, None))
        with self.assertRaisesRegex(ValueError, "AP support"):
            decisions.gap_ap({"ap": "0.9"}, None)

    def test_broken_replay_chain(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            measured = json.loads((ink.ROOT / "measured.json").read_text())
            tag = next(iter(measured["records"]))
            tile = json.loads((ink.ROOT / "tile-locks.json").read_text())[tag]
            (root / tag).mkdir()
            tile["models"]["transport"]["stack"] = "changed"
            data = json.dumps(tile).encode()
            (root / tag / "tile.json").write_bytes(data)
            (root / "measured.json").write_text(json.dumps(measured))
            with self.assertRaisesRegex(ValueError, "receipt"):
                decisions.registered(root)
            measured["records"][tag] = ink.sha(data)
            (root / "measured.json").write_text(json.dumps(measured))
            with self.assertRaisesRegex(ValueError, "transport stack"):
                decisions.registered(root)

    def test_changed_array_with_valid_archive_hash(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "example").mkdir()
            layer = np.zeros((384, 384), dtype="u1")
            logits = np.ones(layer.shape, dtype="<f4")
            data = io.BytesIO()
            np.savez_compressed(data, logits=logits, layer12=layer)
            (root / "example" / "model.npz").write_bytes(data.getvalue())
            current = dict(sha=ink.sha(data.getvalue()), layer12=ink.sha(layer.tobytes()), logits="bad")
            tiles = {"example": {"actual": {"model": current}}}
            with self.assertRaisesRegex(ValueError, "changed logits"):
                decisions.tile_array(root, tiles, "example", "model")


if __name__ == "__main__":
    unittest.main()
