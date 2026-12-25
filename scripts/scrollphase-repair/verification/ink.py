"""Independent PHerc. 1447 check. Python 3.10+ suffices for binary predictions.

No imports from Repair or its scoring scripts. When --layers is given, also
check the Reader V3 outputs, tied thresholds, average precision and all calls
from raw logits. This optional step requires NumPy and SciPy.
"""
import argparse
import ast
import base64
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1] / "results" / "ink"
SOURCE = ("https://raw.githubusercontent.com/salasana7/papyrus-repair/"
          "bae01dea0e894d54e7e5ff9cf4f21455c4dad67d/examples/")
LABELS = {
    "w058": "65da1641d03c068bd2afa12f21578bdda092ade4081acbe358580b2c7beb2704",
    "w060": "9f5a57801380d17c09dc94a96faa847a72ed0722b0c84a43395d5ecf54195972",
}
BLOBS = {
    "w058": "4408011d15be0fa0a27e2e0d1c4dbd399cf527a4",
    "w060": "40c103a94db44faf150136a2608de3826ea31548",
}
SEAL = {
    "calls.npz": "8d5efb54a0e4b541e2a38ca9b7057c0e3d59012206e590281066fb81cd6a7b1e",
    "ink-receipt.json": "a30dd50698d07cf86cc90ccbb8cf207ec762942315cbf1b26144793dbe513e36",
    "measured.json": "4372c6274fe75166c610abe1e9c277b65e8203eaf2555f5528c7106cb8dcff70",
    "tile-locks.json": "f2ac8002d9c05eaed58c7ff82a9fdbd7c2de5c40e76bba2b2aaf56ca40ac4703",
}
PRIMARY = ("transport", "guided", "villa", "published")
METHODS = PRIMARY + ("harmonic", "plate", "collar", "motion", "ridge")
COUNT = ("ink", "background", "hits", "false")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def sealed(path, expected):
    data = path.read_bytes()
    check(sha(data) == expected, "SHA-256 mismatch for " + path.name)
    return data


def labels(case, inputs, fetch):
    path = inputs / "examples" / case / "labels.npz"
    if path.is_file():
        return sealed(path, LABELS[case])
    check(fetch, "missing " + str(path) + " (pass --fetch to download in memory)")
    try:
        with urlopen(SOURCE + case + "/labels.npz", timeout=60) as response:
            check(response.url.startswith("https://"), "require HTTPS")
            data = response.read(65537)
    except (URLError, TimeoutError):
        # GitHub also serves the same bytes by immutable Git object ID.
        url = "https://api.github.com/repos/salasana7/papyrus-repair/git/blobs/" + BLOBS[case]
        with urlopen(url, timeout=60) as response:
            check(response.url.startswith("https://"), "require HTTPS")
            doc = json.loads(response.read(131073))
        check(doc["sha"] == BLOBS[case] and doc["encoding"] == "base64", "blob ID")
        data = base64.b64decode("".join(doc["content"].split()), validate=True)
    check(len(data) <= 65536 and sha(data) == LABELS[case], "changed labels " + case)
    return data


def payload(archive, key, dtype, shape):
    # The three pinned NPZs contain only C-contiguous, one-byte NPY v1 arrays.
    size = math.prod(shape)
    member = archive.getinfo(key + ".npy")
    check(member.file_size == size + 128, "array length " + key)
    data = archive.read(member)
    check(data[:10] == b"\x93NUMPY\x01\x00v\x00", "NPY header " + key)
    info = ast.literal_eval(data[10:128].decode("ascii"))
    check(info == {"descr": dtype, "shape": shape, "fortran_order": False},
          "array type " + key)
    return data[128:]


def squares(field):
    # 3 rows by 4 columns of 384px tiles. Extract just their 256px centers.
    for row in range(3):
        for col in range(4):
            start = (row * 384 + 64) * 1536 + col * 384 + 64
            yield b"".join(field[i:i+256] for i in range(start, start+256*1536, 1536))


def bits(values):
    # Pack a mask in row-major order with the first pixel in the high bit.
    return int("".join("1" if x else "0" for x in values), 2)


def counts(ink, certain, predicted):
    positive = certain & ink
    negative = certain & ~ink
    return (positive.bit_count(), negative.bit_count(),
            (positive & predicted).bit_count(), (negative & predicted).bit_count())


def rows(filename, receipt, keys):
    data = sealed(ROOT / filename, receipt["files"][filename]).decode("utf-8")
    result = {}
    for row in csv.DictReader(io.StringIO(data)):
        key = tuple(row[k] for k in keys)
        check(key not in result, "duplicate row " + str(key))
        result[key] = row
    return result


def compare(row, answer, key):
    check(tuple(int(row[k]) for k in COUNT) == answer, "counts " + str(key))
    if "recall" in row:
        check(float(row["recall"]) == answer[2] / answer[0], "recall " + str(key))


def rank(scores, positive, np):
    """Sum positives and negatives at each distinct score before accumulating."""
    check(positive.dtype == bool and scores.shape == positive.shape, "score shape")
    n = int(positive.sum())
    m = positive.size - n
    if not min(n, m):
        return None, None
    # Reverse ascending unique values. This avoids order-dependent breaking of ties.
    values, group = np.unique(scores, return_inverse=True)
    group = group.ravel()
    tp = np.bincount(group[positive.ravel()], minlength=len(values))[::-1]
    fp = np.bincount(group[~positive.ravel()], minlength=len(values))[::-1]
    pos, neg = tp.cumsum(), fp.cumsum()
    affordable = int(np.searchsorted(neg, m // 20, side="right"))
    cutoff = float(values[-affordable]) if affordable else None
    ap = float((tp * (pos / (pos + neg))).sum() / n)
    return cutoff, ap


def average_precision(row, observed, key):
    expected = row["ap"]
    check((observed is None and not expected) or
          (observed is not None and expected and abs(float(expected)-observed) < 1e-12),
          "average precision " + str(key))


def continuous(folder, case, method, locks, pos, valid, binary, summary, details):
    import numpy as np
    from scipy.ndimage import gaussian_filter

    blocks = []
    for i in range(12):
        tag = f"{case}-{i:02d}"
        ref = locks[tag]["models"][method]
        path = folder / tag / (method + ".npz")
        check(path.stat().st_size < 2**20, "oversized reader tile")
        with np.load(path, allow_pickle=False) as z:
            logits = z["logits"]
        check(logits.shape == (384, 384) and logits.dtype == np.dtype("<f4")
              and sha(logits.tobytes()) == ref["logits"], "logits " + tag + " " + method)
        blocks.append(logits)
    # Assemble the entire winding before smoothing, including the unscored margins.
    grid = np.block([blocks[n:n+4] for n in (0, 4, 8)])
    smoothed = gaussian_filter(grid, sigma=4.0)
    crops = smoothed.reshape(3,384,4,384).transpose(0,2,1,3)[:, :, 64:320, 64:320]
    crops = crops.reshape(12,256,256)
    truth, keep = (np.frombuffer(b"".join(v), dtype=bool).reshape(crops.shape)
                   for v in (pos, valid))
    cut, ap = rank(crops[keep], truth[keep], np)
    row = summary[case, method]
    check(cut is not None and cut == float(row["threshold"]), "threshold " + case + method)
    average_precision(row, ap, (case, method))
    encoded = np.packbits(crops >= cut, axis=-1, bitorder="big").tobytes()
    check(encoded == binary, "threshold map " + case + method)
    for i in range(12):
        key = case, method, str(i+1)
        _, local = rank(crops[i][keep[i]], truth[i][keep[i]], np)
        average_precision(details[key], local, key)


def run(inputs, fetch=False, layers=None, primary=False):
    check(not primary or layers is not None, "--primary needs --layers")
    receipt = json.loads(sealed(ROOT / "ink-receipt.json", SEAL["ink-receipt.json"]))
    check(receipt["labels"] == LABELS and receipt["measured"] == SEAL["measured.json"],
          "receipt dependencies")
    measured = json.loads(sealed(ROOT / "measured.json", receipt["measured"]))
    locks = json.loads(sealed(ROOT / "tile-locks.json", SEAL["tile-locks.json"]))
    check(len(locks) == 24 and set(locks) == set(measured["records"]), "tiles")
    for tag, record in locks.items():
        b = (json.dumps(record, indent=1, sort_keys=True) + "\n").encode()
        check(sha(b) == measured["records"][tag] and set(record["models"]) == set(METHODS),
              "prior prediction register " + tag)
    summary = rows("ink-summary.csv", receipt, ("case", "method"))
    details = rows("ink-by-gap.csv", receipt, ("case", "method", "gap"))
    check(len(summary) == 27 and len(details) == 216, "incomplete tables")
    pooled = {k: (0,0,0,0) for k in METHODS}
    methods = PRIMARY if primary else METHODS
    with zipfile.ZipFile(io.BytesIO(sealed(ROOT / "calls.npz", SEAL["calls.npz"]))) as calls:
        expected = sorted(c + "_" + name + ".npy" for c in LABELS for name in METHODS)
        check(sorted(calls.namelist()) == expected, "binary methods")
        for case in LABELS:
            with zipfile.ZipFile(io.BytesIO(labels(case, inputs, fetch))) as af:
                ink, valid = (list(squares(payload(af, k, "|b1", (1152,1536))))
                              for k in ("ink", "certainty"))
            bits_in = list(zip(map(bits, ink), map(bits, valid), strict=True))
            for method in METHODS:
                raw = payload(calls, case + "_" + method, "|u1", (12,256,32))
                result = []
                for i, (positive, certain) in enumerate(bits_in):
                    pred = int.from_bytes(raw[8192*i:8192*(i+1)], "big")
                    values = counts(positive, certain, pred)
                    key = case, method, str(i+1)
                    compare(details[key], values, key)
                    result.append(values)
                answer = tuple(map(sum, zip(*result)))
                check(20 * answer[3] <= answer[1], "background budget")
                compare(summary[case, method], answer, (case, method))
                pooled[method] = tuple(x+y for x,y in zip(pooled[method], answer))
                if layers is not None and method in methods:
                    continuous(layers, case, method, locks, ink, valid, raw, summary, details)
    print("method         hits      false    recall")
    for method, answer in pooled.items():
        compare(summary["both", method], answer, ("both", method))
        print(f"{method:10} {answer[2]:8,d} {answer[3]:10,d} {answer[2]/answer[0]:9.3%}")
    for name in PRIMARY:
        check(pooled[name][:2] == (375004,1076383) and pooled[name][3] == 53818,
              "primary denominator or false calls")
    print("Repair minus M7", pooled["transport"][2]-pooled["guided"][2], "hits")
    print("Repair minus inpaint", pooled["transport"][2]-pooled["villa"][2], "hits")
    print("PASS  216 gap rows, 27 summaries, 18 winding budgets from binary calls")
    if layers is not None:
        print(f"PASS  {24*len(methods)} logit hashes, {2*len(methods)} cutoffs and maps,"
              " winding and gap AP including undefined cases")
    else:
        print("Binary recount only. Use --layers for thresholds, logit hashes and AP.")
    return pooled


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path, nargs="?", default=Path("pinned-data"))
    p.add_argument("--fetch", action="store_true", help="Fetch the two missing labels in memory")
    p.add_argument("--layers", type=Path, help="Retained ink_replay.py output directory")
    p.add_argument("--primary", action="store_true", help="Four-surface continuous replay")
    args = p.parse_args()
    run(args.inputs, args.fetch, args.layers, args.primary)
