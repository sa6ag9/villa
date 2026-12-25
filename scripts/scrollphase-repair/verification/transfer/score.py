"""Score the frozen transfer fits and separately compare the original M7 implementation."""

import argparse
import csv
import io
import json
from pathlib import Path

import numpy as np
from comparator import casts, replay_sources, program
from scrollphase_repair import mesh
from transfer import (
    chart,
    checked_input,
    digest,
    encode,
    fit,
    fixed,
    mask,
    require,
    save,
    sha,
    source,
)

methods = ("harmonic", "plate", "initial", "repair", "guided")
controls = ("harmonic", "plate", "initial", "guided")
targets = {"PHerc0814": "T040", "PHerc0841": "T065"}


def load(path):
    return json.loads(path.read_bytes())


def score_arrays(reference, proposal):
    r = reference.astype("d")
    delta = proposal.astype("d") - r[mask]
    n = fit.normal(r)[mask]
    normal_error = np.abs(np.sum(n * delta, axis=1))
    radial = np.linalg.norm(delta, axis=1)
    require(
        np.all(np.isfinite(radial)) and np.all(normal_error <= radial + 1e-9),
        "invalid displacement",
    )
    return normal_error, radial


def stats(d, n):
    return dict(
        points=len(d),
        within3=int((d <= 3).sum()),
        over10=int((d > 10).sum()),
        euclidean3=int((n <= 3).sum()),
        median=float(np.median(d)),
        p95=float(np.percentile(d, 95)),
    )


def fits(path, scroll):
    selection = checked_input(path, scroll)
    pins = load(path / (scroll + "-locks.json"))
    comp = load(path / (scroll + "-comparison.json"))
    require(
        pins["selection"] == sha(encode(selection))
        and comp["registered"] == sha(encode(pins)),
        "frozen pairing",
    )
    chosen = selection["chosen"]
    keys = [s["id"] for s in chosen]
    require(
        keys == sorted(set(keys)) and set(keys) == set(comp["examples"]), "case list"
    )
    used = {}
    measured = {}
    for i, s in enumerate(chosen, 1):
        key = s["id"]
        label = scroll + "-" + str(i).zfill(2)
        q = chart(path, s)
        input_ = q.copy()
        input_[mask] = -1
        rec = load(path / (key + ".json"))
        cmp = comp["examples"][key]
        require(
            rec["masked"] == cmp["masked"] == s["masked"] == digest(input_)
            and rec["source"] == source
            and rec["header"] == pins["header"]
            and cmp["production"] in (casts, replay_sources)
            and cmp["upstream"] == program,
            "input or code changed",
        )
        for k, v in rec["reads"].items():
            require(
                v and used.setdefault(k, v) == v and pins["reads"][k] == v, "source M7"
            )
        for k, v in cmp["reads"].items():
            require(
                v
                and measured.setdefault(k, v) == v
                and pins["reads"].get(k, comp["additional"].get(k)) == v,
                "external M7",
            )
        require(
            rec["status"] == "ok" and rec["hashes"] == cmp["original"],
            "full primary comparison unavailable",
        )
        data = path / (key + ".npz")
        require(sha(data.read_bytes()) == rec["archive"], "archive")
        preds = {}
        with np.load(data, allow_pickle=False) as z:
            require(set(z.files) == set(methods[:-1]), "method list")
            for k in z:
                a = z[k]
                require(
                    a.shape == (4096, 3)
                    and a.dtype == np.float32
                    and digest(a) == rec["hashes"][k],
                    k,
                )
                preds[k] = a
        if cmp["status"] == "proposed":
            guided = np.frombuffer(
                (path / (key + "-guided.f32")).read_bytes(), "<f4"
            ).reshape(4096, 3)
            require(digest(guided) == cmp["guided"], "upstream prediction")
            preds["guided"] = guided
        row = cmp["review"]
        require(row["count"] == 4096 and row["box"] == [4, 4, 64, 64], "region")
        if row["status"] == "proposed":
            require(
                row["output"] == rec["hashes"]["repair"]
                and row["initial"] == rec["hashes"]["initial"]
                and row["plate"] == rec["hashes"]["plate"],
                "production mismatch",
            )
            models = []
            for method in ("plate", "repair"):
                grid = q.copy()
                grid[mask] = preds[method]
                models.append(grid)
            require(mesh.change(*models, mask) == row["qc"], "production QC")
        yield label, s, q, preds, cmp
    require(
        used == pins["reads"]
        and {k: s for k, s in measured.items() if k not in used} == comp["additional"],
        "block inventory",
    )


def compare(rows, method):
    differences = []
    for label, row in rows.items():
        if method in row:
            differences.append(
                (label, row["repair"]["within3"] - row[method]["within3"])
            )
    if not differences:
        return {"paired": 0}
    ds = [d for _, d in differences]
    omit = [sum(ds) - d for d in ds]
    return dict(
        paired=len(ds),
        wins=sum(d > 0 for d in ds),
        ties=ds.count(0),
        losses=sum(d < 0 for d in ds),
        difference=sum(ds),
        worst=list(min(differences, key=lambda v: v[1])),
        best=list(max(differences, key=lambda v: v[1])),
        drop_one=[min(omit), max(omit)],
    )


def summary(folder):
    lines = []
    cases = {}
    per = {}
    source_sets = {}
    total = {}
    selected = []
    for scroll, turn in targets.items():
        rows = {}
        values = {}
        comparison = load(folder / (scroll + "-comparison.json"))
        selection = checked_input(folder, scroll)
        pins = load(folder / (scroll + "-locks.json"))
        require(selection["assets"] == fixed()["scrolls"][scroll]["assets"], "assets")
        source_sets[scroll] = dict(
            winding=turn,
            screened=selection["screened"],
            eligible=selection["eligible"],
            selected=len(selection["chosen"]),
            primary=len(pins["reads"]),
            upstream=len(
                {k for t in comparison["examples"].values() for k in t["reads"]}
            ),
            additional=len(comparison["additional"]),
        )
        for label, s, reference, pred, cmp in fits(folder, scroll):
            meta = dict(
                row=s["row"],
                col=s["col"],
                id=s["id"],
                production=cmp["review"]["status"],
                upstream=cmp["status"],
                flags=cmp["review"].get("inspect", []),
            )
            if meta["production"] != "proposed":
                meta["reason"] = cmp["review"]["reason"]
            cases[label] = meta
            rows[label] = {}
            for method, y in pred.items():
                d, r = score_arrays(reference, y)
                values.setdefault(method, []).append((d, r))
                total.setdefault(method, []).append((d, r))
                stats_row = stats(d, r)
                rows[label][method] = stats_row
                lines.append(
                    dict(
                        case=label,
                        winding=turn,
                        row=s["row"],
                        col=s["col"],
                        method=method,
                        **stats_row,
                    )
                )
        per[scroll] = dict(
            methods={
                m: stats(*map(np.concatenate, zip(*vals))) for m, vals in values.items()
            },
            comparisons={m: compare(rows, m) for m in controls},
        )
        ext = per[scroll]["comparisons"]["initial"]
        selected.extend(
            dict.fromkeys([next(iter(rows)), ext["worst"][0], ext["best"][0]])
        )
        for k in rows:
            cases[k]["counts"] = rows[k]
    grouping = {k: v["counts"] for k, v in cases.items()}
    per["both"] = dict(
        methods={
            m: stats(*map(np.concatenate, zip(*vals))) for m, vals in total.items()
        },
        comparisons={m: compare(grouping, m) for m in controls},
    )
    out = dict(
        sources=source_sets,
        summary=per,
        display=selected,
        production={
            k: {x: y for x, y in v.items() if x != "counts"} for k, v in cases.items()
        },
        cases=len(cases),
        proposed=sum(v["production"] == "proposed" for v in cases.values()),
        upstream_proposed=sum(v["upstream"] == "proposed" for v in cases.values()),
        flagged=sum(bool(v["flags"]) for v in cases.values()),
    )
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(lines[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(lines)
    return {"summary.json": encode(out), "counts.csv": buf.getvalue().encode()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--reference", type=Path)
    a = parser.parse_args()
    docs = summary(a.folder)
    for name, b in docs.items():
        if a.reference:
            require((a.reference / name).read_bytes() == b, "disagreement " + name)
        save(a.folder / name, b)
    info = json.loads(docs["summary.json"])
    for k in (
        "sources",
        "cases",
        "proposed",
        "upstream_proposed",
        "flagged",
        "display",
    ):
        print(k, info[k])
    for group, x in info["summary"].items():
        print(
            group,
            {
                k: (v["within3"], v["over10"], v["euclidean3"])
                for k, v in x["methods"].items()
            },
        )
        print(
            group,
            {
                k: (v["wins"], v["ties"], v["losses"], v["difference"])
                for k, v in x["comparisons"].items()
            },
        )
