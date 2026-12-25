"""Independent check of all transfer counts using the original PHerc. 1447 table routine."""

import argparse
import csv
import json
import sys
from pathlib import Path
import numpy as np
from transfer import sha, digest, require, fixed, manifest, plan
from comparator import casts, replay_sources, program, index, revision

root = Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_bytes())


def recount(folder):
    config = fixed()
    control = read(folder / "control.json")
    require(
        (control["code"], control["index"], control["revision"])
        == (program, index, revision),
        "external comparator",
    )
    require(
        set(control["cases"]) == {"w058", "w060"}
        and control["source_blocks"] == 218
        and len(control["unsampled_corners"]) == 3,
        "control inputs",
    )
    for methods in control["cases"].values():
        require(
            methods["harmonic"]["prediction"] == methods["harmonic"]["expected"],
            "harmonic fit",
        )
        require(
            0 <= methods["guided"]["max_error"] <= 0.01
            and 0
            <= methods["guided"]["changed_coordinates"]
            <= methods["guided"]["coordinates"],
            "native example tolerance",
        )
    data = read(folder / "summary.json")
    expected = ["PHerc0814", "PHerc0841"]
    ids = [name + "-" + str(i).zfill(2) for name in expected for i in range(1, 13)]
    algos = ["harmonic", "plate", "initial", "repair", "guided"]
    require(data["cases"] == 24 and sorted(data["production"]) == ids, "selection")
    rows = {}
    with (folder / "counts.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            k = r["case"]
            a = r["method"]
            require(k in ids and a in algos and (k, a) not in rows, "case ID")
            require(int(r["points"]) == 4096, "points")
            require(
                0
                <= int(r["euclidean3"])
                <= int(r["within3"])
                <= 4096 - int(r["over10"])
                <= 4096,
                "geometry counts",
            )
            require(0 <= float(r["median"]) <= float(r["p95"]), "quantiles")
            rows[k, a] = r
    require(len(rows) == 120, "complete results")
    for name in expected:
        candidates = read(folder / (name + ".json"))
        registered = read(folder / (name + "-locks.json"))
        comp = read(folder / (name + "-comparison.json"))
        require(
            comp["registered"] == sha((folder / (name + "-locks.json")).read_bytes()),
            "registered M7",
        )
        require(
            candidates["plan"] == plan
            and candidates["manifest"] == manifest
            and candidates["assets"] == config["scrolls"][name]["assets"],
            "manifest",
        )
        require(
            set(comp["examples"]) == {row["id"] for row in candidates["chosen"]},
            "comparator coverage",
        )
        used = {}
        require(not comp["additional"], "unexpected supplemental blocks")
        require(
            sha((folder / (name + ".json")).read_bytes()) == registered["selection"],
            "selection file",
        )
        require(
            len(candidates["chosen"]) == 12
            and candidates["eligible"] + sum(candidates["failed"].values())
            == candidates["screened"],
            "screening",
        )
        previous = ""
        for ix, n in enumerate(candidates["chosen"], 1):
            label = name + "-" + str(ix).zfill(2)
            key = sha((name + "/%d/%d" % (n["row"], n["col"])).encode())
            require(
                previous < key == n["id"] == data["production"][label]["id"],
                "hash order",
            )
            previous = key
            e = comp["examples"][key]
            require(
                e["upstream"] == program
                and e["production"] in (casts, replay_sources)
                and e["masked"] == n["masked"],
                "same fit inputs",
            )
            for k, v in e["reads"].items():
                require(
                    v == used.setdefault(k, v) == registered["reads"][k] and v,
                    "M7 agreement",
                )
            rec = e["review"]
            require(
                rec["status"] == e["info"]["status"] == e["status"] == "proposed"
                and rec["count"] == 4096,
                "proposal",
            )
            for alg, field in (
                ("repair", "output"),
                ("initial", "initial"),
                ("plate", "plate"),
            ):
                require(e["original"][alg] == rec[field], "production output " + field)
            require(
                data["production"][label]
                == dict(
                    id=key,
                    col=n["col"],
                    row=n["row"],
                    flags=rec.get("inspect", []),
                    production=rec["status"],
                    upstream=e["status"],
                ),
                "review " + label,
            )
            for alg in algos:
                t = rows[label, alg]
                require(
                    t["winding"] == dict(PHerc0814="T040", PHerc0841="T065")[name]
                    and int(t["row"]) == n["row"]
                    and int(t["col"]) == n["col"],
                    "coordinates",
                )
        s = data["sources"][name]
        require(
            (
                s["primary"],
                s["upstream"],
                s["additional"],
                s["eligible"],
                s["screened"],
                s["selected"],
            )
            == (
                len(registered["reads"]),
                len(used),
                0,
                candidates["eligible"],
                candidates["screened"],
                len(candidates["chosen"]),
            ),
            "source counts",
        )
    for g in [*expected, "both"]:
        take = [k for k in ids if k.startswith(g) or g == "both"]
        m = data["summary"][g]
        for a in algos:
            for t in ["points", "within3", "over10", "euclidean3"]:
                require(
                    sum(int(rows[k, a][t]) for k in take) == m["methods"][a][t],
                    a + " " + t,
                )
        for a in (v for v in algos if v != "repair"):
            diff = {
                k: int(rows[k, "repair"]["within3"]) - int(rows[k, a]["within3"])
                for k in take
            }
            kept = [sum(v for k, v in diff.items() if k != leave) for leave in take]
            x = m["comparisons"][a]
            d = np.array(list(diff.values()))
            require(
                x["paired"] == len(take) and x["difference"] == int(d.sum()),
                "comparisons",
            )
            require(
                [x["wins"], x["ties"], x["losses"]]
                == [int((d > 0).sum()), int((d == 0).sum()), int((d < 0).sum())],
                "outcomes",
            )
            require(x["drop_one"] == [min(kept), max(kept)], "sensitivity")
            for key, f in [("worst", min), ("best", max)]:
                require(x[key] == [f(diff, key=diff.get), f(diff.values())], "extreme")
    require(
        data["proposed"]
        == sum(t["production"] == "proposed" for t in data["production"].values())
        and data["upstream_proposed"]
        == sum(t["upstream"] == "proposed" for t in data["production"].values()),
        "acceptances",
    )
    require(
        data["flagged"] == sum(bool(t["flags"]) for t in data["production"].values()),
        "flags",
    )
    chosen = []
    for name in expected:
        x = data["summary"][name]["comparisons"]["initial"]
        for key in [name + "-01", x["worst"][0], x["best"][0]]:
            if key not in chosen:
                chosen.append(key)
    require(data["display"] == chosen, "selection of images")
    print(
        "Checked 24 paired gaps, 120 geometry rows, all pooled counts, paired outcomes and case selection."
    )
    return data, rows


def rescore(folder, release, data, rows):
    sys.path.insert(0, str((release / "examples").resolve()))
    from benchmark import table

    joined = {}
    for name in fixed()["scrolls"]:
        details = read(folder / (name + "-comparison.json"))
        blocks = read(folder / (name + "-locks.json"))["reads"]
        observed = {}
        for ix, item in enumerate(read(folder / (name + ".json"))["chosen"], 1):
            k = name + "-%02d" % ix
            key = item["id"]
            ref = np.fromfile(folder / (key + ".f32"), dtype="<f4").reshape(72, 72, 3)
            require(digest(ref) == item["reference"], "original")
            y = ref.copy()
            y[4:68, 4:68, :] = -1
            require(digest(y) == item["masked"], "masked")
            e = details["examples"][key]
            meta = read(folder / (key + ".json"))
            for h, v in meta["reads"].items():
                require(observed.setdefault(h, v) == v == blocks[h], "M7 blocks")
            main = folder / (key + ".npz")
            require(sha(main.read_bytes()) == meta["archive"], "prediction file")
            with np.load(main, allow_pickle=False) as f:
                values = {n: f[n] for n in f}
            values["guided"] = np.fromfile(
                folder / (key + "-guided.f32"), dtype="<f4"
            ).reshape(-1, 3)
            raw = ref.astype(np.float64)
            # Central differences on the hidden interior only. All neighbors are known at scoring time.
            u = raw[4:-4, 5:-3] - raw[4:-4, 3:-5]
            v = raw[5:-3, 4:-4] - raw[3:-5, 4:-4]
            normal = np.cross(u, v).reshape(-1, 3)
            normal /= np.linalg.norm(normal, axis=-1)[:, None]
            for method, b in values.items():
                require(
                    digest(b)
                    == (e["guided"] if method == "guided" else e["original"][method]),
                    "output digest",
                )
                diff = b - raw[4:-4, 4:-4].reshape(-1, 3)
                d = np.abs((diff * normal).sum(axis=1))
                length = np.sqrt((diff**2).sum(axis=1))
                values2 = table(k, method, d, length)
                for field, n in values2.items():
                    if field not in ("case", "method"):
                        require(abs(float(rows[k, method][field]) - n) < 1e-10, field)
                for g in [name, "both"]:
                    joined.setdefault((g, method), []).append((d, length))
        require(blocks == observed, "coverage")
    for (group, method), pairs in joined.items():
        r = table(group, method, *map(np.concatenate, zip(*pairs)))
        for k, v in data["summary"][group]["methods"][method].items():
            require(abs(r[k] - v) < 1e-10, "aggregate " + k)
    print(
        "Independent differences and benchmark.py reproduced every gap and all 15 pooled method rows, including quantiles."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=root)
    parser.add_argument("--release", type=Path, default=root.parents[1])
    parser.add_argument("--arrays", action="store_true")
    a = parser.parse_args()
    doc, rows = recount(a.folder)
    if a.arrays:
        rescore(a.folder, a.release, doc, rows)
