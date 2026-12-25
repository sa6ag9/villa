"""Compare CT replay decisions across CPUs without asserting equal raw logits.

Run ink.py first for the strict check. This diagnostic checks the replay's own
receipts, the registered inputs and every decision after a fresh calibration.
It reports changes in numerical scores without applying an AP tolerance.
"""

import argparse
import io
import json
from pathlib import Path
import zipfile

import numpy as np
from scipy.ndimage import gaussian_filter

import ink


def small(path, limit):
    ink.check(path.is_file() and path.stat().st_size <= limit, "bad size " + path.name)
    return path.read_bytes()


def registered(folder):
    """Bind the retained run to this benchmark before reading the label masks."""
    expected = json.loads(ink.sealed(ink.ROOT / "measured.json", ink.SEAL["measured.json"]))
    tiles = json.loads(ink.sealed(ink.ROOT / "tile-locks.json", ink.SEAL["tile-locks.json"]))
    actual = json.loads(small(folder / "measured.json", 2**18))
    hashes = actual.pop("records")
    fixed = expected.pop("records")
    ink.check(actual == expected and set(hashes) == set(fixed) == set(tiles), "input register")
    for tag, ref in tiles.items():
        record = (json.dumps(ref, indent=1, sort_keys=True) + "\n").encode()
        ink.check(ink.sha(record) == fixed[tag], "reference " + tag)
        raw = small(folder / tag / "tile.json", 2**16)
        ink.check(ink.sha(raw) == hashes[tag], "receipt " + tag)
        tile = json.loads(raw)
        for key in ("case", "i", "locked", "reader", "blocks"):
            ink.check(tile[key] == ref[key], "input " + tag + " " + key)
        names = set(tile["models"])
        ink.check(names in (set(ink.PRIMARY), set(ink.METHODS)), "method list " + tag)
        for name, model in tile["models"].items():
            for key in ("stack", "layer12", "mesh", "scale", "valid"):
                ink.check(model[key] == ref["models"][name][key], "input " + tag + " " + name + " " + key)
        ref["actual"] = tile["models"]
    ink.check(len({tuple(sorted(v["actual"])) for v in tiles.values()}) == 1, "inconsistent run")
    return tiles


def tile_array(folder, tiles, tag, name):
    current = tiles[tag]["actual"][name]
    data = small(folder / tag / (name + ".npz"), 2**20)
    ink.check(ink.sha(data) == current["sha"], "archive " + tag + " " + name)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        ink.check(sorted(z.namelist()) == ["layer12.npy", "logits.npy"], "tile members")
        ink.check(all(m.file_size < 2**20 for m in z.infolist()), "array size")
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        scores, layer = z["logits"], z["layer12"]
    ink.check(scores.dtype == np.dtype("<f4") and scores.shape == (384, 384)
              and np.isfinite(scores).all(), "invalid logits " + tag)
    ink.check(layer.dtype == np.uint8 and layer.shape == scores.shape
              and ink.sha(layer.tobytes()) == current["layer12"], "changed plane " + tag)
    ink.check(ink.sha(scores.tobytes()) == current["logits"], "changed logits " + tag)
    return scores, current["logits"] == tiles[tag]["models"][name]["logits"]


def gap_ap(record, observed):
    expected = record["ap"]
    if observed is None or not expected:
        ink.check(observed is None and not expected, "changed AP support")
        return None
    return abs(float(expected) - observed)


def compare(scores, truth, valid, frozen):
    """Recompute a whole-tie cutoff. Inspect every pixel, including uncertain ones."""
    ink.check(scores.shape == truth.shape == valid.shape == frozen.shape, "map dimensions")
    ink.check(np.isfinite(scores).all(), "nonfinite score")
    threshold, ap = ink.rank(scores[valid], truth[valid], np)
    ink.check(threshold is not None, "undefined threshold")
    calculated = scores >= threshold
    changed = calculated != frozen
    return {
        "threshold": threshold,
        "ap": ap,
        "changed_pixels": int(changed.sum()),
        "changed_certain_pixels": int((valid & changed).sum()),
        "gained_hits": int((valid & truth & changed & calculated).sum()),
        "lost_hits": int((valid & truth & changed & frozen).sum()),
        "gained_false": int((valid & ~truth & changed & calculated).sum()),
        "lost_false": int((valid & ~truth & changed & frozen).sum()),
    }


def evaluate(inputs, folder, full=False):
    tiles = registered(folder)
    methods = ink.METHODS if full else ink.PRIMARY
    ink.check(set(methods) <= set(tiles["w058-00"]["actual"]), "requires a full replay")
    receipt = json.loads(ink.sealed(ink.ROOT / "ink-receipt.json", ink.SEAL["ink-receipt.json"]))
    summary = ink.rows("ink-summary.csv", receipt, ("case", "method"))
    details = ink.rows("ink-by-gap.csv", receipt, ("case", "method", "gap"))
    frozen = ink.sealed(ink.ROOT / "calls.npz", ink.SEAL["calls.npz"])
    rows = []
    with zipfile.ZipFile(io.BytesIO(frozen)) as calls:
        for case in ink.LABELS:
            with zipfile.ZipFile(io.BytesIO(ink.labels(case, inputs, False))) as lab:
                truth, valid = (
                    np.frombuffer(b"".join(ink.squares(ink.payload(lab, k, "|b1", (1152, 1536)))),
                                  dtype=bool).reshape(12, 256, 256)
                    for k in ("ink", "certainty")
                )
            for name in methods:
                parts, exact = zip(*(tile_array(folder, tiles, f"{case}-{i:02d}", name)
                                     for i in range(12)))
                grid = np.block([list(parts[i:i + 4]) for i in (0, 4, 8)])
                filtered = gaussian_filter(grid, 4.0)
                field = filtered.reshape(3, 384, 4, 384).transpose(0, 2, 1, 3)
                scores = field[:, :, 64:320, 64:320].reshape(12, 256, 256)
                raw = ink.payload(calls, case + "_" + name, "|u1", (12, 256, 32))
                expected = np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape(scores.shape).astype(bool)
                diff = compare(scores, truth, valid, expected)
                ref = summary[case, name]
                delta = []
                for i in range(12):
                    _, local = ink.rank(scores[i][valid[i]], truth[i][valid[i]], np)
                    delta.append(gap_ap(details[case, name, str(i + 1)], local))
                rows.append(dict(case=case, method=name, exact_logit_hashes=sum(exact),
                                 recorded_threshold=float(ref["threshold"]),
                                 winding_abs_ap_change=gap_ap(ref, diff["ap"]),
                                 gap_abs_ap_changes=delta, **diff))
    return rows


def report(rows):
    result = {
        "equal_logit_hashes": sum(r["exact_logit_hashes"] for r in rows),
        "arrays": len(rows) * 12,
        "decisions": len(rows) * 12 * 256**2,
        "changed_pixels": sum(r["changed_pixels"] for r in rows),
        "changed_certain_pixels": sum(r["changed_certain_pixels"] for r in rows),
        "max_winding_abs_ap_change": max(r["winding_abs_ap_change"] for r in rows),
        "max_gap_abs_ap_change": max(v for r in rows for v in r["gap_abs_ap_changes"] if v is not None),
        "windings": rows,
    }
    print(json.dumps(result, indent=2, allow_nan=False))
    if result["changed_pixels"]:
        raise SystemExit("DIFFERENT DECISIONS. See the winding and method breakdown above.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path, help="Root containing examples/w0*/labels.npz")
    p.add_argument("layers", type=Path, help="Completed ink_replay.py output")
    p.add_argument("--full", action="store_true", help="Compare all nine surfaces")
    a = p.parse_args()
    report(evaluate(a.inputs, a.layers, a.full))
