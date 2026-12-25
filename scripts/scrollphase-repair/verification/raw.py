"""Cross-check the per-gap CT replay receipts against the earlier frozen records."""

import argparse
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
locks = {
    "tile-locks.json": "f2ac8002d9c05eaed58c7ff82a9fdbd7c2de5c40e76bba2b2aaf56ca40ac4703",
    "measured.json": "4372c6274fe75166c610abe1e9c277b65e8203eaf2555f5528c7106cb8dcff70",
    "sections.json": "5ebd33dfa663670cdca204e8e22d049351b95dec438fe4c55dc1485e0232009e",
}


def encode(item):
    return (json.dumps(item, indent=1, sort_keys=True, allow_nan=False) + "\n").encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def require(value, why):
    if not value:
        raise ValueError(why)


def registries(root):
    base = root / "results/ink"
    data = {}
    for name, checksum in locks.items():
        blob = (base / name).read_bytes()
        require(sha(blob) == checksum, name)
        data[name] = json.loads(blob)
    tiles = data["tile-locks.json"]
    log = data["measured.json"]
    cross = data["sections.json"]
    ct = {**log["ct"], **cross["extra"]}
    require(
        len(ct) == 629
        and len(tiles) == 24
        and set(tiles) == set(log["records"]) == set(cross["plates"]),
        "registries",
    )
    for tag, t in tiles.items():
        require(len(t["models"]) == 9 and sha(encode(t)) == log["records"][tag], tag)
    return tiles, cross, ct


def entry(tag, tile, cross, keys):
    return dict(
        tag=tag,
        registration=locks["tile-locks.json"],
        models=tile["models"],
        sections=cross["plates"][tag]["hash"],
        sources=sorted(keys),
    )


def check_receipt(folder, tag, item):
    f = folder / (tag + ".json")
    require(
        not f.is_symlink() and f.is_file() and f.read_bytes() == encode(item),
        "replay disagrees at " + tag,
    )


def run(a):
    tiles, cross, ct = registries(a.release)
    if a.receipts:
        require(
            {p.stem for p in a.receipts.glob("*.json")} == set(tiles), "receipt set"
        )
    if a.show:
        require(a.receipts is not None, "--show requires all 24 receipts")
    else:
        expected = json.loads((here / "raw.json").read_bytes())
    calls = 0
    sources = set()
    checked = {}
    for tag, tile in sorted(tiles.items()):
        baseline = set(tile["blocks"])
        if a.receipts:
            d = json.loads((a.receipts / (tag + ".json")).read_bytes())
            extra = sorted(set(d["sources"]) - baseline)
        else:
            extra = expected["records"][tag]["additional_section_blocks"]
        keys = baseline | set(extra)
        require(
            keys <= set(ct) and len(keys) == len(baseline) + len(extra), "CT sources"
        )
        item = entry(tag, tile, cross, keys)
        if a.receipts:
            check_receipt(a.receipts, tag, item)
        checked[tag] = dict(additional_section_blocks=extra, sha256=sha(encode(item)))
        sources.update(keys)
        calls += len(item["models"])
    require(sources == set(ct) and calls == 216, "coverage")
    report = dict(
        registered=locks,
        ct_blocks=len(sources),
        ct_bytes=len(sources) * 128**3,
        ct_inventory=sha(encode(ct)),
        logits=calls,
        section_sets=len(checked),
        records=checked,
    )
    if a.show:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        require(report == expected, "receipt mismatch")
        prefix = (
            "Replayed receipt files agree"
            if a.receipts
            else "Saved receipt index agrees"
        )
        print(
            prefix
            + " with 629 CT IDs, 216 input and output records and 24 cross-section hashes."
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release", type=Path, default=here.parent)
    p.add_argument("--receipts", type=Path)
    p.add_argument(
        "--show",
        action="store_true",
        help="Print the index derived from a complete replay",
    )
    run(p.parse_args())
