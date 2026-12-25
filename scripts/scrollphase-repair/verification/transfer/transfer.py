"""Transfer of Scrollphase Repair to public charts on PHerc. 814 and 841."""

import argparse
import collections
import csv
import hashlib
import io
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import numpy as np
import requests
import tifffile
from scrollphase_repair import fit, volume
from scrollphase_repair.volume import sha, digest

here = Path(__file__).resolve().parent
aws = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/"
plan = "09f3c043265316c4efd23d89d1ebda6507e237185e5065c8516c9ca2b4a87fc7"
manifest = "9e8554c757e7a14af883562082967a5b1d4c32a3f7626560ccb2bb890bc92b5b"
source = {
    "fit": "d5c95b5f690dafbafe1d6e9308232d22068ea814db70ac2367aa4604ca6a49b7",
    "volume": "753ab12477b90b2a7059139243a8c82d3d4b27ac339a9c555bc14866d248b321",
}
mask = np.zeros((72, 72), bool)
mask[4:-4, 4:-4] = True


def require(ok, why):
    if not ok:
        raise ValueError(why)


def encode(entry):
    return (
        json.dumps(entry, indent=1, sort_keys=True, allow_nan=False) + "\n"
    ).encode()


def save(p, data):
    if p.exists():
        require(
            not p.is_symlink() and p.read_bytes() == data, "Output changed " + p.name
        )
    else:
        with p.open("xb") as f:
            f.write(data)


def fixed():
    require(sha((here / "PLAN.md").read_bytes()) == plan, "protocol")
    data = (here / "inputs.json").read_bytes()
    require(sha(data) == manifest, "manifest")
    for module in (fit, volume):
        p = Path(module.__file__)
        require(sha(p.read_bytes()) == source[p.stem], "method revision")
    return json.loads(data)


def fetch(url, limit, empty=False):
    attempts = int(os.environ.get("SCROLL_RETRIES", "6"))
    require(1 <= attempts <= 30, "expected 1 to 30 attempts")
    for i in range(attempts):
        try:
            with requests.get(url, stream=True, timeout=(15, 80)) as r:
                if r.status_code == 404 and empty:
                    return None
                r.raise_for_status()
                if not r.url.startswith("https://"):
                    raise ValueError("redirect")
                b = io.BytesIO()
                for piece in r.iter_content(131072):
                    if len(piece) + b.tell() > limit:
                        raise ValueError("oversize")
                    b.write(piece)
                return b.getvalue()
        except requests.RequestException as e:
            status = getattr(e.response, "status_code", None)
            if i + 1 == attempts or status not in (None, 408, 429, 500, 502, 503, 504):
                raise
            print("retry", status, i + 1, flush=True)
            time.sleep(min(90, 5 * 2**i))


def asset(root, entry):
    name = entry["rfilename"]
    b = fetch(root + name, entry["size"])
    require(len(b) == entry["size"], "asset length " + name)
    if "lfs" in entry:
        require(sha(b) == entry["lfs"]["sha256"], "asset hash " + name)
    else:
        # This is the public Git blob identifier supplied by the dataset.
        require(
            hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()
            == entry["blobId"],
            "asset id " + name,
        )
    return b


def select(q, scroll):
    h, w, _ = q.shape
    order = []
    failed = collections.Counter()
    for row in range(0, h - 71, 80):
        for col in range(0, w - 71, 80):
            patch = q[row : row + 72, col : col + 72].astype("d")
            if not np.isfinite(patch).all() or patch.min() < 0:
                failed["support"] += 1
                continue
            if any(
                (d < 1).any() or (d > 10).any()
                for d in (
                    np.linalg.norm(np.diff(patch, axis=a), axis=-1) for a in (0, 1)
                )
            ):
                failed["spacing"] += 1
                continue
            y, x = np.gradient(patch, axis=(0, 1))
            if (np.linalg.norm(np.cross(x, y), axis=-1) <= 1).any():
                failed["area"] += 1
                continue
            token = sha(f"{scroll}/{row}/{col}".encode())
            order.append((token, row, col))
    order.sort()
    return order, dict(failed)


def acquire(folder, book, scroll):
    config = book["scrolls"][scroll]
    base = (
        "https://huggingface.co/datasets/"
        + book["repo"]
        + "/resolve/"
        + book["revision"]
        + "/"
    )
    meta = asset(base, config["assets"]["meta.json"])
    info = json.loads(meta)
    print(
        scroll,
        info.get("scale"),
        info.get("volume_id"),
        info.get("target_volume"),
        flush=True,
    )
    require(info["scale"] == [0.25, 0.25], "scale")
    require(
        sha((here / "PAIRING.md").read_bytes())
        == "862083784aa03e885e75c9565ec0471f3029cb4bda30b08c91cd6ebc93939dba",
        "winding labels",
    )
    raw = (here / "refs.json").read_bytes()
    require(
        sha(raw) == "dee4440ad599c9b79e77fae5050811a91a5961136a99848380d19a4656c3060c",
        "scan manifest",
    )
    refs = json.loads(raw)
    repo, chart_name, _ = config["assets"]["meta.json"]["rfilename"].split("/")
    author = asset(base, refs["README.md"]).decode()
    (line,) = [x for x in author.splitlines() if x.startswith("| `" + repo + "/`")]
    require(
        "`" + scroll + "/volumes/" + config["scan"] + "-" in line
        and "/" + config["scan"] + "-surface-" in config["m7"],
        "scan pairing",
    )
    inventory = csv.DictReader(
        asset(base, refs[repo + "/windings.csv"]).decode().splitlines()
    )
    (registered,) = [x for x in inventory if x["folder"] == chart_name]
    require(
        registered["winding"] == {"PHerc0814": "T040", "PHerc0841": "T065"}[scroll],
        "winding index",
    )
    print("scan", config["scan"], registered["winding"], flush=True)
    parts = []
    for k in "xyz":
        b = asset(base, config["assets"][k + ".tif"])
        with tifffile.TiffFile(io.BytesIO(b)) as image:
            t = image.pages[0]
            require(
                len(image.pages) == 1
                and t.dtype == np.float32
                and len(t.shape) == 2
                and t.size < 25000000,
                "plane",
            )
            parts.append(t.asarray())
        print(scroll, k, parts[-1].shape, flush=True)
    q = np.stack(parts, 2)
    items, failed = select(q, scroll)
    chosen = []
    for token, y, x in items[:12]:
        target = q[y : y + 72, x : x + 72].copy()
        patch = target.copy()
        patch[mask] = -1
        chosen.append(
            dict(id=token, row=y, col=x, masked=digest(patch), reference=digest(target))
        )
        save(folder / (token + ".f32"), target.astype("<f4").tobytes())
    record = dict(
        plan=plan,
        manifest=manifest,
        assets=config["assets"],
        shape=q.shape,
        mesh=digest(q),
        meta=sha(meta),
        screened=len(items) + sum(failed.values()),
        eligible=len(items),
        failed=failed,
        chosen=chosen,
    )
    save(folder / (scroll + ".json"), encode(record))
    print(scroll, "selected", len(chosen), "of", len(items), "eligible", flush=True)


def checked_input(folder, scroll):
    items = json.loads((folder / (scroll + ".json")).read_bytes())
    require(
        items["plan"] == plan and items["manifest"] == manifest, "registered selection"
    )
    require(
        len(items["chosen"]) == min(12, items["eligible"])
        and all(
            s["id"] == sha(f"{scroll}/{s['row']}/{s['col']}".encode())
            for s in items["chosen"]
        ),
        "selection ids",
    )
    return items


def chart(folder, item):
    q = np.frombuffer((folder / (item["id"] + ".f32")).read_bytes(), "<f4").reshape(
        72, 72, 3
    )
    require(digest(q) == item["reference"], "reference")
    return q


class Remote(volume.Volume):
    """Fetch only the chunks reached by rays of the installed volume sampler."""

    def __init__(self, url, metadata, locks):
        with TemporaryDirectory() as d:
            Path(d, ".zarray").write_bytes(metadata)
            super().__init__(d)
        require(self.chunks == (192, 192, 192), "chunk limit")
        self.url = url
        self.locks = locks
        self.cache = collections.OrderedDict()
        self.each = {}

    def load(self, key):
        require(
            len(key.split(self.sep)) == 3
            and all(k.isdecimal() for k in key.split(self.sep)),
            "chunk name",
        )
        b = fetch(self.url + key, 2 * math.prod(self.chunks) + 65536, True)
        if b is None:
            return None, None
        code = sha(b)
        raw = self.codec.decode(b) if self.codec is not None else b
        require(len(raw) == math.prod(self.chunks), "wrong chunk length")
        return code, np.frombuffer(raw, "u1").reshape(self.chunks)

    def chunk(self, key):
        if key not in self.cache:
            while len(self.cache) >= 128:
                self.cache.popitem(last=False)
            self.cache[key] = self.load(key)
        code, value = self.cache[key]
        require(
            self.locks is None or (key in self.locks and code == self.locks[key]),
            "prediction source " + key,
        )
        require(self.reads.setdefault(key, code) == code, "inconsistent source")
        self.each[key] = code
        return value

    def read(self, low, high):
        # Fetch in small batches before the reference reader assembles the crop.
        lo, hi = low // self.chunks, (high - 1) // self.chunks + 1
        import itertools

        keys = [
            self.sep.join(map(str, p))
            for p in itertools.product(*(range(i, j) for i, j in zip(lo, hi)))
        ]
        require(len(keys) <= 128, "large region")
        pending = [k for k in keys if k not in self.cache]
        for k in keys:
            if k in self.cache:
                self.cache.move_to_end(k)
        with ThreadPoolExecutor(2) as workers:
            for k, value in zip(pending, workers.map(self.load, pending)):
                if len(self.cache) >= 128:
                    self.cache.popitem(last=False)
                self.cache[k] = value
        return super().read(low, high)


def predict(measured, vol):
    require(np.all(measured[mask] == -1), "hidden input")
    harmonic = fit.forecast(measured, mask, degree=1).astype("f")
    result, plate, initial, shift = fit.offsets(measured, mask, vol)
    preds = dict(harmonic=harmonic, plate=plate, initial=initial, repair=result)
    for k, q in preds.items():
        require(
            np.array_equal(q[~mask], measured[~mask]) and np.isfinite(q).all(),
            "invalid " + k,
        )
    return preds


def trial(folder, book, scroll, ref):
    config = book["scrolls"][scroll]
    base = aws + config["m7"]
    meta = fetch(base + ".zarray", 65536)
    selection = checked_input(folder, scroll)
    pins = None
    if ref:
        x = json.loads((ref / (scroll + "-locks.json")).read_bytes())
        require(x["header"] == sha(meta), "M7 metadata")
        pins = x["reads"]
    vol = Remote(base, meta, pins)
    for j, item in enumerate(selection["chosen"]):
        prefix = item["id"]
        record = folder / (prefix + ".json")
        if record.exists():
            # A full rerun uses an empty directory. Resume validates every output.
            q = json.loads(record.read_bytes())
            require(
                q["masked"] == item["masked"]
                and q["header"] == sha(meta)
                and q["source"] == source,
                "old fit",
            )
            for k, v in q["reads"].items():
                require(
                    vol.reads.setdefault(k, v) == v
                    and (pins is None or (k in pins and pins[k] == v)),
                    "old source",
                )
            if q["status"] == "ok":
                require(
                    sha((folder / (prefix + ".npz")).read_bytes()) == q["archive"],
                    "old fit archive",
                )
            print(scroll, j + 1, "resume", flush=True)
            continue
        patch = chart(folder, item).copy()
        patch[mask] = -1
        require(digest(patch) == item["masked"], "masked input")
        vol.each = {}
        log = dict(
            source=source, header=sha(meta), masked=item["masked"], reads=vol.each
        )
        try:
            preds = predict(patch, vol)
        except ValueError as e:
            if str(e) not in (
                "a required volume chunk is missing",
                "no M7 signal in the gap",
                "ray outside volume",
                "voxel request out of bounds or too large",
            ):
                raise
            log.update(status="rejected", reason=str(e))
        else:
            data = io.BytesIO()
            np.savez_compressed(data, **{k: v[mask] for k, v in preds.items()})
            save(folder / (prefix + ".npz"), data.getvalue())
            log.update(
                status="ok",
                hashes={k: digest(v[mask]) for k, v in preds.items()},
                archive=sha(data.getvalue()),
            )
        save(record, encode(log))
        print(scroll, j + 1, log["status"], len(vol.reads), flush=True)
    inspection = dict(
        header=sha(meta),
        reads=vol.reads,
        selection=sha((folder / (scroll + ".json")).read_bytes()),
    )
    if ref:
        require(
            json.loads((ref / (scroll + "-locks.json")).read_bytes()) == inspection,
            "replay source set",
        )
    save(folder / (scroll + "-locks.json"), encode(inspection))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["select", "fit"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--scroll", choices=["PHerc0814", "PHerc0841"])
    parser.add_argument(
        "--reference", type=Path, help="Require every M7 read to match published hashes"
    )
    parser.add_argument("--fetch", action="store_true", required=True)
    a = parser.parse_args()
    a.folder.mkdir(exist_ok=True, parents=True)
    book = fixed()
    if a.step == "fit":
        for key in book["scrolls"]:
            checked_input(a.folder, key)
    for key in book["scrolls"]:
        if a.scroll and a.scroll != key:
            continue
        if a.step == "select":
            acquire(a.folder, book, key)
        else:
            trial(a.folder, book, key, a.reference)
