"""Small hand-computable tests. NumPy is needed only for TestContinuous."""
import io
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import ink
import paired

try:
    import numpy as np
except ImportError:
    np = None


class TestBinary(unittest.TestCase):
    def test_bit_order(self):
        mask = [1,0,0,0,0,1,1,0,1,0,0,0,0,0,0,0]
        self.assertEqual(ink.bits(mask), int.from_bytes(bytes([0x86,0x80]), "big"))

    def test_uncertain_pixels(self):
        self.assertEqual(ink.counts(0b110010, 0b101101, 0b111010), (1,3,1,1))

    def test_pixel_transitions(self):
        # Each of the four agreement cells occurs once per class. Top bit unknown.
        self.assertEqual(paired.cells(0x1f0, 0xff, 0x1cc, 0xaa), [1]*8)
        self.assertEqual(paired.cells(0x1f0, 0xff, 0, 0xcc), [0,0,2,2,0,0,2,2])

    def test_changed_calls(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "calls.npz"
            data = (ink.ROOT / p.name).read_bytes()
            p.write_bytes(data[:-1] + bytes([data[-1]^1]))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                ink.sealed(p, ink.SEAL[p.name])

    def test_local_labels_fail_closed(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "examples/w060/labels.npz"
            p.parent.mkdir(parents=True)
            p.write_bytes(b"invalid")
            with patch.object(ink, "urlopen", side_effect=AssertionError("network")):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    ink.labels("w060", Path(root), True)

    def test_second_endpoint(self):
        data = b"example payload"
        class Response(io.BytesIO):
            url = "https://api.github.com"
        doc = dict(sha=ink.BLOBS["w058"], encoding="base64",
                   content=ink.base64.b64encode(data).decode("ascii"))
        with tempfile.TemporaryDirectory() as root, patch.dict(ink.LABELS, w058=ink.sha(data)):
            def request():
                return patch.object(ink, "urlopen", side_effect=[
                    ink.URLError("transient"), Response(ink.json.dumps(doc).encode("utf-8"))])
            with request():
                self.assertEqual(ink.labels("w058", Path(root), True), data)
            doc["content"] = ink.base64.b64encode(data+b"x").decode("ascii")
            with request(), self.assertRaisesRegex(ValueError, "changed labels"):
                ink.labels("w058", Path(root), True)

    def test_scored_centers(self):
        field = bytearray(1152 * 1536)
        for i in range(12):
            row, col = divmod(i, 4)
            offset = (row * 384 + 64) * 1536 + col * 384 + 64
            field[offset-1] = 255
            field[offset] = i+1
            field[offset+255*1536+255] = 9
        chunks = list(ink.squares(field))
        self.assertEqual(len(chunks), 12)
        for i, b in enumerate(chunks):
            self.assertEqual((len(b), b[0], b[-1], sum(b)), (65536,i+1,9,i+10))


@unittest.skipIf(np is None, "NumPy needed for optional continuous checks")
class TestContinuous(unittest.TestCase):
    def test_whole_ties_only(self):
        # Budget = one of 20 background pixels. Taking the second pair breaks it.
        scores = np.array([3.,3.,2.,2.,2.]+[1.]*17)
        truth = np.array([1,0,1,0,0]+[0]*17, dtype=bool)
        cut, ap = ink.rank(scores, truth, np)
        self.assertEqual(cut, 3.0)
        self.assertAlmostEqual(ap, (1/2 + 2/5)/2)
        self.assertEqual(ink.rank(scores[::-1], truth[::-1], np), (cut,ap))

    def test_empty_budget(self):
        cut, ap = ink.rank(np.array([2.,2.]), np.array([False,True]), np)
        self.assertIsNone(cut)
        self.assertEqual(ap, 0.5)

    def test_undefined_class(self):
        for a in ([], [True,True], [False,False]):
            self.assertEqual(ink.rank(np.ones(len(a)), np.array(a,dtype=bool),np),
                             (None,None))


if __name__ == "__main__":
    unittest.main()
