"""Inspect where changing surface geometry changes a Reader V3 decision.

Use pinned masks and calls from ink.py. No numerical libraries or CT downloads.
"""
import argparse
import csv
import io
from pathlib import Path
from zipfile import ZipFile

import ink


def cells(label, certain, candidate, control):
    """Count matched, gained, lost and jointly missed calls on the same pixels."""
    result = []
    for region in (label & certain, ~label & certain):
        result.extend((region & choice).bit_count() for choice in (
            candidate & control, candidate & ~control,
            ~candidate & control, ~candidate & ~control,
        ))
    return result


def compare(inputs, fetch):
    raw = ink.sealed(ink.ROOT / "calls.npz", ink.SEAL["calls.npz"])
    receipt = ink.json.loads(ink.sealed(ink.ROOT / "ink-receipt.json", ink.SEAL["ink-receipt.json"]))
    gaps = ink.rows("ink-by-gap.csv", receipt, ("case", "method", "gap"))
    totals = []
    with ZipFile(io.BytesIO(raw)) as z:
        for case in ink.LABELS:
            with ZipFile(io.BytesIO(ink.labels(case, inputs, fetch))) as ref:
                truth, known = [list(map(ink.bits, ink.squares(ink.payload(
                    ref, key, "|b1", (1152,1536))))) for key in ("ink","certainty")]
            calls = {m: ink.payload(z, case + "_" + m, "|u1", (12,256,32))
                     for m in ("transport", "guided", "villa")}
            for i in range(12):
                predictions = {m: int.from_bytes(b[8192*i:8192*(i+1)], "big")
                               for m, b in calls.items()}
                for control in ("guided", "villa"):
                    a = cells(truth[i], known[i], predictions["transport"], predictions[control])
                    one, gain, loss, _, false, added, removed, _ = a
                    for method, hit, fp in (("transport", one+gain, false+added),
                                            (control, one+loss, false+removed)):
                        key = (case, method, str(i+1))
                        ink.compare(gaps[key], (sum(a[:4]), sum(a[4:]), hit, fp), key)
                    totals.append((case, i+1, control, *a))
    return totals


def report(rows):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["case", "gap", "control", "common_hits", "repair_only_hits",
                     "control_only_hits", "both_missed", "common_false", "repair_only_false",
                     "control_only_false", "both_reject", "delta_hits", "delta_false"])
    for row in rows:
        writer.writerow([*row, row[4] - row[5], row[8] - row[9]])
    for case in (*ink.LABELS, "both"):
        for control in ("guided","villa"):
            selected = [r[3:] for r in rows if r[2] == control and case in ("both", r[0])]
            total = list(map(sum, zip(*selected)))
            shared, gain, loss, missed, false, added, removed, reject = total
            ink.check(added == removed, "background budget " + case)
            writer.writerow([case, "all", control, *total, gain-loss, added-removed])
            print(f"{case:4} vs {control:6}  +{gain:,} hits  -{loss:,} hits"
                  f"  net {gain-loss:+,}  swapped {added:,} false calls each way")
    return f.getvalue().encode("utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path, nargs="?", default=Path("pinned-data"))
    p.add_argument("--fetch", action="store_true", help="Read missing labels in memory")
    p.add_argument("--write", type=Path, help="Write a new CSV instead of verifying paired.csv")
    args = p.parse_args()
    data = report(compare(args.inputs, args.fetch))
    if args.write:
        with args.write.open("xb") as f:
            f.write(data)
    else:
        ink.check(data == Path(__file__).with_suffix(".csv").read_bytes(), "changed paired table")
        print("PASS  48 paired comparisons and six totals")
