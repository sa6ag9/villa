"""Re-run the locked PHerc. 1447 inputs in memory. No labels, caches or saved scans required."""

import argparse
import json
from functools import lru_cache
from itertools import product
from pathlib import Path
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError

import numpy as np
import raw


def source_keys(r, meshes, sl, ct):
    """Compute both CT boxes even on resume. Cross-sections have a wider margin."""
    part = {k: meshes[k] for k in ("villa", "guided", "transport", "published")}

    def keys(geom, extra, allowed):
        lo, hi = r.bounds(geom, sl, extra)
        names = (
            "0/%d/%d/%d" % p
            for p in product(*(range(x, y + 1) for x, y in zip(lo, hi)))
        )
        return [k for k in names if k in allowed]

    first = keys(meshes, 11, ct[0])
    combined = sorted(set(first) | set(keys(part, 12, ct[1])))
    return first, combined


def run(a):
    source = a.release.resolve() / "examples"
    sys.path.insert(0, str(source))
    import ink_replay as r

    if Path(r.__file__).resolve() != source / "ink_replay.py":
        raise ValueError("wrong replay code")
    receipt, locks = r.registered()
    r.examples(a.inputs, False, True)
    section_file = r.REFERENCE / "sections.json"
    if (
        r.file_sha(section_file)
        != "5ebd33dfa663670cdca204e8e22d049351b95dec438fe4c55dc1485e0232009e"
    ):
        raise ValueError("section registry")
    sec = json.loads(section_file.read_bytes())
    ct = {**receipt["ct"], **sec["extra"]}
    if (locks, sec, ct) != raw.registries(a.release):
        raise ValueError("unique CT sources")
    if a.receipts.is_symlink():
        raise ValueError("unsafe directory")
    a.receipts.mkdir(exist_ok=True, parents=True)
    net = r.Reader(a.vendor, a.weights)
    used = set()

    @lru_cache(256)
    def block(key):
        # retrieve() checks the exact payload length and SHA-256 on every read.
        for j in range(10):
            try:
                data = r.retrieve(key, ct[key], None, True)
                used.add(key)
                return data
            except (HTTPError, URLError, TimeoutError) as exc:
                if j == 9 or getattr(exc, "code", None) not in (
                    None,
                    408,
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    raise
                print("retry", key, j + 1, flush=True)
                time.sleep(min(180, 8 * 2**j))

    passed = 0
    for c in r.cases:
        meshes = r.fields(a.inputs, a.fits, c, r.FULL)
        norms = {k: r.normal(x.astype("d")) for k, x in meshes.items()}
        for i in range(12):
            tag = f"{c}-{i:02d}"
            rec = locks[tag]
            target = a.receipts / (tag + ".json")
            if any(r.digest(q) != rec["models"][k]["mesh"] for k, q in meshes.items()):
                raise ValueError("fitted mesh " + tag)
            y, x = divmod(i, 4)
            sl = np.s_[y * 96 : y * 96 + 96, x * 96 : x * 96 + 96]
            main_keys, all_keys = source_keys(r, meshes, sl, (receipt["ct"], ct))
            if main_keys != rec["blocks"]:
                raise ValueError("unexpected source list")
            expected_item = raw.entry(tag, rec, sec, all_keys)
            if target.exists():
                if not a.resume:
                    raise ValueError("use an empty results directory or --resume")
                raw.check_receipt(a.receipts, tag, expected_item)
                used.update(all_keys)
                passed += len(rec["models"])
                print("resuming after", tag, flush=True)
                continue
            lo, hi = r.bounds(meshes, sl)
            print("fetch", tag, len(rec["blocks"]), flush=True)
            vol, origin, inside, keys = r.region(lo, hi, receipt["ct"], block)
            if keys != rec["blocks"]:
                raise ValueError("object sequence")
            models = {}
            for k, q in meshes.items():
                match = rec["models"][k]
                stack, valid = r.sample(q, norms[k], sl, vol, origin, inside)
                if (
                    not valid[64:-64, 64:-64].all()
                    or r.digest(stack) != match["stack"]
                    or r.digest(stack[8]) != match["layer12"]
                    or int(valid.sum()) != match["valid"]
                ):
                    raise ValueError(f"{tag} {k} slice mismatch")
                logits, scale = r.infer(net, stack)
                if r.digest(logits) != match["logits"] or scale != match["scale"]:
                    raise ValueError(f"{tag} {k} logits or normalization mismatch")
                import io

                buf = io.BytesIO()
                np.savez_compressed(buf, logits=logits, layer12=stack[8])
                if r.sha(buf.getvalue()) != match["sha"]:
                    raise ValueError(f"{tag} {k} ZIP encoding mismatch")
                models[k] = match
                print(tag, k, "verified", len(used), flush=True)
            del vol
            with tempfile.TemporaryDirectory(dir=a.receipts) as tmp:
                folder = Path(tmp)
                r.sections(folder, tag, meshes, norms, sl, ct, block)
                checksum = r.file_sha(folder / "plates" / (tag + ".npz"))
                if checksum != sec["plates"][tag]["hash"]:
                    raise ValueError("CT cross-sections " + tag)
                extra = json.loads((folder / "plates" / (tag + ".json")).read_bytes())
                sources = sorted(set(keys) | set(extra["blocks"]))
            item = dict(
                tag=tag,
                registration=r.file_sha(r.REFERENCE / "tile-locks.json"),
                sources=sources,
                models=models,
                sections=checksum,
            )
            if item != expected_item:
                raise ValueError("registered source, section or model mismatch")
            with target.open("xb") as f:
                f.write(r.encode(item))
            passed += len(models)
            print("checked", tag, passed, len(used), flush=True)
    if passed != 216 or set(ct) != used:
        raise ValueError("incomplete raw replay")
    print(
        "Verified",
        len(used),
        "distinct CT objects,",
        passed,
        "logit arrays and 24 sets of sections.",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("inputs", "fits", "vendor", "weights", "receipts"):
        cli.add_argument(arg, type=Path)
    cli.add_argument(
        "--release", type=Path, default=Path(__file__).resolve().parents[1]
    )
    cli.add_argument("--resume", action="store_true")
    run(cli.parse_args())
