"""Compare a pinned public implementation and the installed production pipeline."""

import argparse
import ast
import json
from pathlib import Path
import numpy as np
from scrollphase_repair import mesh, pipeline, volume
from transfer import (
    Remote,
    aws,
    fetch,
    fixed,
    chart,
    checked_input,
    digest,
    encode,
    mask,
    require,
    save,
    sha,
    source,
)

revision = "bae01dea0e894d54e7e5ff9cf4f21455c4dad67d"
url = (
    "https://raw.githubusercontent.com/salasana7/papyrus-repair/"
    + revision
    + "/fill.py"
)
program = "b7bf07a94b5152917954d551d6e1b6b06ed6bd30007638b59c4a8b6d6d0869a8"
index = "ba6968ad1448cefa83e814412b07a621442f2c00a5a7f5bca7653ff7c3065488"
casts = {
    "mesh": "eb6548f12b30b7e3c731eb4214e980fbb6059775c25c47c13034324ba54ffa57",
    "pipeline": "eac30adada4b0c6c6650dde5df35769943426a50cdc50a0b6bbe26417245a303",
}


# The archived receipts identify the unmodified 1.0.0 loader. The public
# branch added rejection of mask.tif. These trials use arrays in memory.
replay_sources = dict(casts, mesh="906aee6e5d04a5c415cda9dc1aa0105fb2467527ed25d1044d9ce61488002076")


def prepare(code, data):
    """Fetch only pinned extra inputs. This step does not run the downloaded code."""
    checksums = (data / "checksums.sha256").read_bytes()
    require(sha(checksums) == index, "PHerc. 1447 index")
    pins = {line[66:]: line[:64] for line in checksums.decode().splitlines()}
    for case in ("w058", "w060"):
        for file in ("x.tif", "y.tif", "z.tif", "meta.json"):
            key = f"examples/{case}/harmonic/{file}"
            p = data / key
            require(
                p.resolve().is_relative_to(data.resolve()) and not p.is_symlink(),
                "path",
            )
            b = (
                p.read_bytes()
                if p.exists()
                else fetch(url.removesuffix("fill.py") + key, 2000000)
            )
            require(sha(b) == pins[key], key)
            p.parent.mkdir(parents=True, exist_ok=True)
            save(p, b)
    b = code.read_bytes() if code.exists() else fetch(url, 1000000)
    require(sha(b) == program, "external code")
    save(code, b)
    print("Verified harmonic examples and", str(code), program)


def upstream(p):
    """Only load the reviewed numerical functions and the two scientific libraries they use."""
    b = p.read_bytes()
    require(sha(b) == program, "external source changed")
    unit = ast.parse(b, filename=str(p))
    chosen = ["solve", "harmonic", "sample", "guided", "repair"]
    body = []
    for t in unit.body:
        if isinstance(t, ast.FunctionDef) and t.name in chosen:
            body.append(t)
        if isinstance(t, ast.ImportFrom) and t.module in ("scipy.ndimage", "scipy.fft"):
            body.append(t)
    require(
        [t.name for t in body if isinstance(t, ast.FunctionDef)] == chosen,
        "upstream methods",
    )
    env = {"np": np}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(p), "exec"), env)
    return env["repair"]


class ControlVolume(volume.Volume):
    """The upstream sparse Zarr group stores some bounding-box corners implicitly."""

    def __init__(self, root, pins):
        header = json.loads((root / ".zarray").read_bytes())
        require(header["fill_value"] == 0, "sparse fill value")
        super().__init__(root)
        self.pins = pins
        self.implicit = set()

    def chunk(self, key):
        name = "0/" + key
        if name not in self.pins:
            self.implicit.add(name)
            return None
        value = super().chunk(key)
        require(
            value is not None and self.reads[key] == self.pins[name], "pinned block"
        )
        return value


class Grid:
    def __init__(self, v):
        self.v = v
        self.shape = v.shape

    def __getitem__(self, sl):
        require(
            len(sl) == 3 and all(isinstance(x, slice) and x.step is None for x in sl),
            "slice",
        )
        lo = np.array([x.start for x in sl])
        hi = np.array([x.stop for x in sl])
        b, missing = self.v.read(lo, hi)
        require(
            (missing is None or isinstance(self.v, ControlVolume))
            and b.shape == tuple(hi - lo)
            and b.dtype == np.uint8,
            "incomplete source",
        )
        if missing is not None:
            self.sparse_region = b
            self.support = missing
        return b


def gate(code, data, m7):
    idx = (data / "checksums.sha256").read_bytes()
    require(sha(idx) == index, "PHerc. 1447 index")
    labels = {r[66:]: r[:64] for r in idx.decode().splitlines()}

    def read(k):
        p = data / k
        raw = p.read_bytes()
        require(sha(raw) == labels[k], k)
        return raw

    pins = json.loads(read("data/m7-hashes.json"))
    require(sha((m7 / "0/.zarray").read_bytes()) == pins["0/.zarray"], "Zarr metadata")
    v = ControlVolume(m7 / "0", pins)
    grid = Grid(v)
    repair = upstream(code)
    # Observe interpolation support in the upstream PHerc. 1447 example only.
    # The wrapped call passes the original data and arguments unchanged.
    interpolator = repair.__globals__["mc"]

    def checked_sample(array, coords, **kwargs):
        if array is getattr(grid, "sparse_region", None):
            lo = np.floor(coords).astype(np.int64)
            for direction in np.ndindex(2, 2, 2):
                corner = tuple(lo[k] + direction[k] for k in range(3))
                require(
                    grid.support[corner].all(),
                    "implicit voxel touches an upstream sample",
                )
            grid.sparse_region = None
            grid.support = None
        return interpolator(array, coords, **kwargs)

    repair.__globals__["mc"] = checked_sample
    doc = {"revision": revision, "code": program, "index": index, "cases": {}}
    for w in ("w058", "w060"):

        def load(method):
            name = "examples/" + w + "/" + method
            for k in ["x.tif", "y.tif", "z.tif", "meta.json"]:
                read(name + "/" + k)
            return mesh.load(data / name)[0]

        patch = load("masked")
        a, b, rows = repair(patch, grid)
        require(getattr(grid, "sparse_region", None) is None, "unchecked sample")
        require(
            len(rows) == 12 and all(r["status"] == "proposed" for r in rows),
            "native example output",
        )
        result = {}
        for alg, guess in [("harmonic", b), ("guided", a)]:
            expected = load(alg)
            d = np.abs(guess.astype("d") - expected)
            require(
                np.isfinite(d).all() and d.max() <= 0.01,
                "upstream replay " + w + " " + alg,
            )
            result[alg] = dict(
                prediction=digest(guess),
                expected=digest(expected),
                max_error=float(d.max()),
                changed_coordinates=int(np.count_nonzero(d)),
                coordinates=d.size,
            )
            print(w, alg, d.max(), np.count_nonzero(d), flush=True)
        doc["cases"][w] = result
    require(
        all(pins["0/" + k] == sig for k, sig in v.reads.items()),
        "PHerc. 1447 volume changed",
    )
    doc["source_blocks"] = len(v.reads)
    doc["unsampled_corners"] = sorted(v.implicit)
    return doc


def restore_reads(seen, fit_reads, guided_reads, primary, pins):
    """Restore both footprints. A guided fit can use fewer chunks than Repair."""
    for reads, allowed in ((fit_reads, primary), (guided_reads, pins)):
        for key, value in reads.items():
            require(
                allowed is None or (key in allowed and allowed[key] == value),
                "source on resume",
            )
            require(seen.setdefault(key, value) == value, "inconsistent source on resume")


def trial(folder, book, scroll, code, ref):
    require(
        [sha(Path(x.__file__).read_bytes()) for x in (mesh, pipeline)]
        == list(replay_sources.values()),
        "production sources",
    )
    ext = upstream(code)
    select = checked_input(folder, scroll)
    base = aws + book["scrolls"][scroll]["m7"]
    data = fetch(base + ".zarray", 65536)
    lock = json.loads((folder / (scroll + "-locks.json")).read_bytes())
    require(
        lock["header"] == sha(data)
        and lock["selection"] == sha((folder / (scroll + ".json")).read_bytes()),
        "M7 pairing",
    )
    primary = lock["reads"]
    extra = {}
    if ref:
        extra = json.loads((ref / (scroll + "-comparison.json")).read_bytes())[
            "additional"
        ]
    pins = {**primary, **extra}
    v = Remote(base, data, pins if ref else None)
    rows = {}
    for j, item in enumerate(select["chosen"], 1):
        token = item["id"]
        d = folder / (token + "-comparison.json")
        p = folder / (token + "-guided.f32")
        parent = json.loads((folder / (token + ".json")).read_bytes())
        require(
            parent["source"] == source
            and parent["header"] == sha(data)
            and parent["masked"] == item["masked"]
            and parent["status"] == "ok",
            "original fitting",
        )
        patch = chart(folder, item).copy()
        patch[mask] = -1
        require(digest(patch) == item["masked"], "identical masking")
        if d.exists():
            rec = json.loads(d.read_bytes())
            require(
                rec["masked"] == item["masked"]
                and rec["upstream"] == program
                and rec["production"] == replay_sources
                and rec["original"] == parent["hashes"],
                "inconsistent resume",
            )
            if rec["status"] == "proposed":
                require(sha(p.read_bytes()) == rec["guided"], "wrong result on resume")
            require(
                sha((folder / (token + ".npz")).read_bytes()) == parent["archive"],
                "fit archive on resume",
            )
            restore_reads(
                v.reads, parent["reads"], rec["reads"], primary, pins if ref else None
            )
            print(scroll, j, "resume", flush=True)
        else:
            v.each = {}
            proposed, production = pipeline.run(patch.copy(), v, None)
            require(
                v.each == parent["reads"] and len(production) == 1,
                "different footprint",
            )
            row = production[0]
            if row["status"] == "proposed":
                for algo, key in [
                    ("repair", "output"),
                    ("plate", "plate"),
                    ("initial", "initial"),
                ]:
                    require(row[key] == parent["hashes"][algo], "production fit " + key)
                require(digest(proposed[mask]) == row["output"], "production result")
            else:
                require(
                    row["status"] == "skipped" and np.array_equal(proposed, patch),
                    "unexpected skip",
                )
            v.each = {}
            guided, harmonic, records = ext(patch.copy(), Grid(v))
            require(
                len(records) == 1 and np.array_equal(guided[~mask], patch[~mask]),
                "upstream footprint",
            )
            rec = dict(
                upstream=program,
                production=replay_sources,
                original=parent["hashes"],
                masked=item["masked"],
                reads=v.each,
                review=row,
                info=records[0],
                status=records[0]["status"],
                harmonic=digest(harmonic[mask]),
            )
            nt = folder / (token + ".npz")
            require(sha(nt.read_bytes()) == parent["archive"], "fit archive")
            with np.load(nt, allow_pickle=False) as z:
                max_difference = float(np.max(np.abs(z["harmonic"] - harmonic[mask])))
            require(max_difference < 0.01, "harmonic implementation mismatch")
            rec["harmonic_max_difference"] = max_difference
            if rec["status"] == "proposed":
                require(
                    np.isfinite(guided).all()
                    and (guided >= 0).all()
                    and (guided < np.asarray(v.shape[::-1])).all(),
                    "invalid guided",
                )
                rec["guided"] = digest(guided[mask])
                save(p, guided[mask].astype("<f4").tobytes())
            require(
                all(v.reads[k] == primary[k] for k in v.reads.keys() & primary.keys()),
                "prediction block changed",
            )
            save(d, encode(rec))
            print(scroll, j, row["status"], rec["status"], len(v.reads), flush=True)
        rows[token] = rec
    require(all(v.reads.get(k) == s for k, s in primary.items()), "M7 coverage")
    new = {k: s for k, s in v.reads.items() if k not in primary}
    doc = dict(registered=sha(encode(lock)), additional=new, examples=rows)
    name = scroll + "-comparison.json"
    save(folder / name, encode(doc))
    if ref:
        expected = json.loads((ref / name).read_bytes())
        for e in expected["examples"].values():
            require(e["production"] == casts, "archived loader")
            e["production"] = replay_sources
        require(encode(expected) == encode(doc), "comparator outputs changed")
    print(scroll, len(rows), len(primary), len(new), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("code", type=Path, help="Locally reviewed upstream fill.py")
    parser.add_argument(
        "data", type=Path, help="PHerc. 1447 benchmark example directory"
    )
    parser.add_argument("m7", type=Path, help="PHerc. 1447 M7 Zarr group")
    parser.add_argument("--reference", type=Path)
    parser.add_argument(
        "--prepare",
        action="store_true",
        help="Verify or retrieve the comparator and harmonic controls, then exit",
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Continue with the two new M7 arrays after source verification",
    )
    a = parser.parse_args()
    book = fixed()
    if a.prepare:
        require(not a.fetch, "use --prepare before --fetch")
        prepare(a.code, a.data)
        raise SystemExit(0)
    a.folder.mkdir(exist_ok=True, parents=True)
    control = gate(a.code, a.data, a.m7)
    save(a.folder / "control.json", encode(control))
    if a.reference:
        require(
            (a.reference / "control.json").read_bytes() == encode(control),
            "control replay",
        )
    if a.fetch:
        for s in book["scrolls"]:
            trial(a.folder, book, s, a.code, a.reference)
