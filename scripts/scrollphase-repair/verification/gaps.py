"""Build a review table and a static chart from the paired gap records."""

import argparse
import csv
from html import escape
from pathlib import Path
import io
import xml.etree.ElementTree as ET

here = Path(__file__).resolve().parent


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(f, label, methods):
    out = {}
    with f.open(newline="") as f:
        for r in csv.DictReader(f):
            tag = f"{r['case']}-{int(r[label]):02d}"
            group = out.setdefault(tag, {})
            check(r["method"] not in group, "duplicate " + tag)
            group[r["method"]] = r
    check(all(set(methods) <= v.keys() for v in out.values()), "incomplete pairs")
    return out


def data(release):
    root = release / "results/ink"
    g = read(root / "geometry-per-region.csv", "id", ["repair", "guided"])
    h = read(root / "ink-by-gap.csv", "gap", ["transport", "guided"])
    check(
        set(g)
        == set(h)
        == {f"{w}-{i:02d}" for w in ["w058", "w060"] for i in range(1, 13)},
        "support",
    )
    pairs = []
    for tag in sorted(g):
        counts = {int(v["points"]) for v in g[tag].values()}
        pos = {int(v["ink"]) for v in h[tag].values()}
        check(counts == {4096} and len(pos) == 1, "gap size")

        def delta(table, field, k):
            return int(table[tag][k][field]) - int(table[tag]["guided"][field])

        pairs.append(
            dict(
                gap=tag,
                geometry=delta(g, "within3", "repair"),
                positive_pixels=pos.pop(),
                hits=delta(h, "hits", "transport"),
                false_calls=delta(h, "false", "transport"),
            )
        )
    return pairs


def report(pairs):
    out = io.StringIO(newline="")
    dest = csv.DictWriter(out, fieldnames=list(pairs[0]), lineterminator="\n")
    dest.writeheader()
    dest.writerows(pairs)
    for w in ["w058", "w060"]:
        test = [p for p in pairs if p["gap"].startswith(w)]
        check(sum(p["false_calls"] for p in test) == 0, "different budget")
    check(
        sum(p["geometry"] for p in pairs)
        == 87757 - 68214,
        "geometry counts",
    )
    check(
        sum(p["hits"] for p in pairs) == 134367 - 136653,
        "ink counts",
    )
    return out.getvalue()


def graphic(pairs):
    fg = "#122e39"
    mid = "#49616c"
    paper = "#fbfaf6"
    gain = "#086d71"
    loss = "#a74420"
    nup = sum(r["geometry"] > 0 for r in pairs)
    both = sum(r["geometry"] > 0 and r["hits"] > 0 for r in pairs)
    missing = sum(r["positive_pixels"] == 0 for r in pairs)
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1140 1200" role="img" aria-labelledby="title desc">',
        '<title id="title">Where surface repair helped the reader on PHerc. 1447</title>',
        f'<desc id="desc">Repair improved geometry in {nup} of 24 gaps. Gains in both geometry and ink hits occurred in {both}. The underlying quantities for all gaps are available in gaps.csv.</desc>',
    ]

    def rect(x, y, w, h, fill):
        lines.append(
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}"/>'
        )

    def text(x, y, s, size=16, c=fg, anchor="start", bold=400):
        lines.append(
            f'<text x="{x}" y="{y}" font-family="DejaVu Sans, sans-serif" font-size="{size}" font-weight="{bold}" fill="{c}" text-anchor="{anchor}">{escape(str(s))}</text>'
        )

    def num(x):
        return f"{x:+,}".replace("-", "−") if x else "0"

    rect(0, 0, 1140, 1200, paper)
    text(
        36,
        41,
        "PHERC. 1447     /     TWO WINDINGS     /     24 PAIRED GAPS",
        15,
        gain,
        bold=700,
    )
    text(36, 92, "What changed when the surface moved?", 37, bold=700)
    text(
        36,
        133,
        f"Geometry improved in {nup} gaps. In {both} of those, the reader also recovered more annotated ink pixels.",
        20,
    )
    text(
        36,
        169,
        "Each bar shows Scrollphase Repair minus the published M7 fit. Numbers at right give the exact difference.",
        17,
        mid,
    )
    for x, label in [
        (36, "Gap"),
        (160, "Knots within three voxels"),
        (630, "Annotated ink hits"),
    ]:
        text(x, 222, label, 20, bold=700)
    for x, left, right in [(240, "−500", "+3,000"), (790, "−8,000", "+13,000")]:
        width = 47 if x == 240 else 152
        end = 282 if x == 240 else 247
        text(x - width, 255, left, 14, mid, "middle")
        text(x, 255, "0", 14, mid, "middle")
        text(x + end, 255, right, 14, mid, "middle")
    for w in range(2):
        top = 266 + 404 * w
        rect(25, top, 1090, 32, "#e2ebe8")
        text(36, top + 22, ("w058", "w060")[w], 17, bold=700)
        for row in range(12):
            r = pairs[w * 12 + row]
            y = top + 36 + 30 * row
            if row % 2:
                rect(25, y, 1090, 30, "#f0f1ed")
            text(37, y + 21, r["gap"][-2:], 16)
            for key, x, scale, end in [
                ("geometry", 240, 0.094, 600),
                ("hits", 790, 0.019, 1102),
            ]:
                value = r[key]
                check(
                    (key == "geometry" and -500 <= value <= 3000)
                    or (key == "hits" and -8000 <= value <= 13000),
                    "plot scale",
                )
                color = gain if value > 0 else loss if value < 0 else mid
                rect(x - 0.6, y, 1.2, 30, "#809294")
                width = abs(value) * scale
                if value:
                    rect(x if value > 0 else x - width, y + 7, width, 16, color)
                if key == "hits" and not r["positive_pixels"]:
                    text(x + 12, y + 21, "No labeled ink", 14, mid)
                text(end, y + 21, num(value), 16, color, "end", 700 if value else 400)
    rect(25, 1076, 1090, 43, fg)
    text(37, 1104, "Total", 17, paper, bold=700)
    text(600, 1104, num(sum(p["geometry"] for p in pairs)), 18, paper, "end", 700)
    text(1102, 1104, num(sum(p["hits"] for p in pairs)), 18, paper, "end", 700)
    text(
        36,
        1150,
        f"Each gap contains 4,096 hidden knots. {missing} gaps contain no labeled ink. Differences in false calls sum to zero per winding.",
        16,
        mid,
    )
    text(
        36,
        1179,
        "The per-winding thresholds use the same false-positive budget. Individual gaps can have different false-call counts.",
        16,
        mid,
    )
    lines.append("</svg>")
    svg = "\n".join(lines) + "\n"
    ET.fromstring(svg)
    return svg


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release", type=Path, default=here.parent)
    p.add_argument(
        "--out",
        type=Path,
        help="Generate files in an empty directory instead of verifying them",
    )
    a = p.parse_args()
    pairs = data(a.release)
    files = {
        "gaps.csv": report(pairs),
        "gaps.svg": graphic(pairs),
    }
    for name, part in files.items():
        if a.out:
            a.out.mkdir(exist_ok=True, parents=True)
            with (a.out / name).open("xb") as f:
                f.write(part.encode())
        else:
            check(part.encode() == (here / name).read_bytes(), name)
    print(
        "24 paired differences, two matched false-call totals and the plot verified."
        if not a.out
        else "Wrote both comparisons."
    )
