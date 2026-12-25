"""Render a paired plot from the verified 120 rows, with both losses in place."""

import argparse
from pathlib import Path
from xml.etree import ElementTree as ET
from html import escape
from audit import recount
from transfer import require, save

root = Path(__file__).resolve().parent
ink = "#132f3c"
steel = "#506876"
azure = "#115982"
teal = "#00675b"
rust = "#a63915"
grid = "#d2dfdf"


def plot():
    meta, data = recount(root)
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1216" height="1280" viewBox="0 0 1216 1280" role="img" aria-labelledby="title desc">',
        '<title id="title">Surface recovery on two additional scrolls</title>',
        '<desc id="desc">Each row measures the count of hidden mesh positions within three normal voxels of the reference. Repair beat the published M7 fit on all 24 gaps and lost to the bounded baseline on two. Both quality flags are marked.</desc>',
        '<rect width="1216" height="1280" fill="#fbfcfa"/>',
        '<g font-family="DejaVu Sans, sans-serif" font-variant-numeric="tabular-nums">',
    ]

    def text(x, y, msg, size=17, color=ink, anchor="start", weight=400):
        lines.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(msg))}</text>'
        )

    def rule(x0, x1, y, color=grid, width=1):
        lines.append(
            f'<line x1="{x0}" x2="{x1}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="{width}"/>'
        )

    def point(x, y, k):
        if k == "guided":
            lines.append(
                f'<rect x="{x - 5}" y="{y - 5}" width="10" height="10" fill="{azure}"/>'
            )
        elif k == "initial":
            lines.append(
                f'<path d="M{x},{y - 7} l7,7 -7,7 -7,-7 Z" fill="white" stroke="{steel}" stroke-width="2.2"/>'
            )
        else:
            lines.append(
                f'<circle cx="{x}" cy="{y}" r="6" fill="{teal}" stroke="#fff" stroke-width="1"/>'
            )

    def delta(x):
        return format(x, "+,").replace("-", "−")

    def pos(n):
        return round(136 + 532 * n / 4096, 2)

    def n(k, m):
        return int(data[k, m]["within3"])

    text(38, 41, "SCROLLPHASE REPAIR     /     CONTROLLED GAPS", 16, teal, weight=700)
    text(38, 88, "Where the fit held up across two more scrolls", 34, weight=700)
    text(
        38,
        123,
        "Each row is a separate gap. The points show how many of 4,096 hidden knots were within three normal voxels.",
        18,
        steel,
    )
    for x, method, label in [
        (46, "guided", "Published M7"),
        (265, "initial", "Bounded geometry"),
        (540, "repair", "Repair"),
    ]:
        point(x, 164, method)
        text(x + 16, 170, label, 17, weight=700)
    text(1167, 170, "Δ counts compare Repair with each alternative.", 16, steel, "end")
    rule(38, 1178, 193)
    for i, (scroll, header) in enumerate(
        [
            ("PHerc0814", "PHerc. 814     /     T040"),
            ("PHerc0841", "PHerc. 841     /     T065"),
        ]
    ):
        top = 226 + i * 464
        text(38, top, header, 21, weight=700)
        text(1178, top, "Count within tolerance", 16, steel, "end")
        for q in [0, 1024, 2048, 3072, 4096]:
            x = pos(q)
            text(x, top + 34, f"{q:,}", 15, steel, "middle")
            lines.append(
                f'<line x1="{x}" x2="{x}" y1="{top + 44}" y2="{top + 421}" stroke="{grid}"/>'
            )
        text(38, top + 34, "Gap", 15, steel)
        for x, s in [(809, "Repair"), (986, "Δ vs. M7"), (1178, "Δ vs. bounded")]:
            text(x, top + 34, s, 16, steel, "end", 700)
        for j in range(12):
            key = f"{scroll}-{j + 1:02d}"
            y = top + 59 + j * 31
            a, b, c = [n(key, m) for m in ("guided", "initial", "repair")]
            if c < b:
                lines.append(
                    f'<rect x="27" y="{y - 14}" width="1162" height="28" rx="3" fill="#fce9dd" fill-opacity="0.88"/>'
                )
            flag = meta["production"][key]["flags"]
            text(
                39,
                y + 6,
                f"{j + 1:02d}" + (" *" if flag else ""),
                17,
                ink,
                weight=700 if flag else 400,
            )
            rule(pos(min(a, b, c)), pos(max(a, b, c)), y, "#aebec4", 3)
            point(pos(a), y, "guided")
            point(pos(b), y - 3 if abs(c - b) < 110 else y, "initial")
            point(pos(c), y + 3 if abs(c - b) < 110 else y, "repair")
            text(809, y + 6, f"{c:,}", 17, ink, "end", 700)
            text(986, y + 6, delta(c - a), 17, teal, "end")
            text(
                1178,
                y + 6,
                delta(c - b),
                17,
                teal if c >= b else rust,
                "end",
                700 if c < b else 400,
            )
        rule(38, 1178, top + 424)
    m = meta["summary"]["both"]["methods"]
    total = m["repair"]["within3"]
    text(38, 1160, "Across 24 gaps", 20, ink, weight=700)
    text(809, 1160, f"{total:,}", 20, ink, "end", 700)
    for x, alg in [(986, "guided"), (1178, "initial")]:
        text(x, 1160, delta(total - m[alg]["within3"]), 20, teal, "end", 700)
    text(
        38,
        1205,
        "*   Production flagged two fits that moved more than 12 voxels from the plate. Both remain in the totals.",
        16,
        steel,
    )
    text(
        38,
        1235,
        "Shaded rows show the losses against bounded geometry. These measurements concern surface position only.",
        16,
        steel,
    )
    lines.extend(["</g>", "</svg>", ""])
    b = "\n".join(lines).encode()
    ET.fromstring(b)
    return b


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    b = plot()
    if a.output:
        save(a.output, b)
    else:
        require((root / "paired.svg").read_bytes() == b, "plot mismatch")
    print("Checked transfer plot", len(b))
