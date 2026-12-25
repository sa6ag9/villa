# Does the same repair work on two more scrolls?

**On these 24 artificial gaps, yes for geometric agreement.** Repair placed 81,352 of 98,304 hidden positions within three voxels along the reference normal. The published M7 method placed 48,359 within tolerance. Repair had a higher count on all 24 gaps. The stronger geometry-only baseline beat Repair twice.

![All 24 paired results. Repair lost to bounded geometry on PHerc. 814 gap 11 and PHerc. 841 gap 12.](paired.svg)

## Paired results

Each row contains twelve 64 × 64 gaps on a single chart. Both algorithms use the same M7 source on each scroll. Three voxels span about 28 µm on these scans.

| Chart | Repair within 3 | Published M7 within 3 | Bounded geometry within 3 | Repair over 10 | Published M7 over 10 |
|---|---:|---:|---:|---:|---:|
| PHerc. 814 T040 | 41,216 | 21,565 | 34,181 | 274 | 1,655 |
| PHerc. 841 T065 | 40,136 | 26,794 | 34,737 | 74 | 1,549 |
| Both | 81,352 | 48,359 | 68,918 | 348 | 3,204 |

These counts use the absolute projection of the displacement vector onto the unit normal at each intact knot. A displacement parallel to the sheet can have a small projection. Under a stricter test of three-dimensional Euclidean distance at most three voxels, the totals were 51,779 for Repair, 24,263 for the published method and 47,044 for bounded geometry. The median absolute normal errors were 1.098, 3.079 and 1.476 voxels respectively. The corresponding 95th percentiles were 4.906, 9.312 and 8.416.

- The difference against the published M7 fit was 32,993 of 98,304 positions. Leave out any one gap and the gain ranges from 30,054 to 32,625 of 94,208 positions.
- Against bounded continuation the difference was 12,434 of 98,304. Repair lost 615 positions on PHerc0814-11 and 96 on PHerc0841-12. We retained both. Production proposed all 24 repairs. Its inspection step flagged PHerc0814-08 and PHerc0814-09 for exceeding 12 voxels of displacement from the plate fit. Check these manually before use.
- [All 120 gap and method rows](counts.csv) and [pooled scores](summary.json) also include the harmonic and clamped plate controls. The published M7 method is called `guided` in the files. Bounded continuation is `initial`.

## What these data can establish

We removed known positions on two intact meshes. The references may themselves depend on surface predictions. Nearby knots share structure. This comparison covers one chart per scroll and cannot establish accuracy on a natural tear, fidelity to the physical sheet, or improved reading. The original [PHerc. 1447 ink test](../../INK.md) remains separate.

We fixed [four methods and a sampling rule](PLAN.md), [corrected a winding name](PAIRING.md) before the first coordinate read, and recorded a [supplementary comparator](COMPARISON.md) after the four fits and before scoring. These are local experiment records. The PHerc. 841 name T040 is batch-local. Its global winding is T065. We kept the same file. The [public loader fix](https://github.com/sa6ag9/villa/commit/97ade23d0c90ea0e2bbb42ab8754ae3186762f4e) adds rejection of separate mask files. The comparison checks both loader hashes and accepts only that change in the historical record. Prediction arrays, M7 reads and scores must still match.

The PHerc. 814 chart had 24 qualifying squares out of 350, and the PHerc. 841 chart had 131 out of 768. We selected the first 12 on each chart after sorting the SHA-256 digests of their locations. Each fit received a four-knot collar around a masked center. No other known coordinates were supplied. No ink reader or annotations entered fitting or scoring. See [814 origins](PHerc0814.json), [841 origins](PHerc0841.json), [814 prediction blocks](PHerc0814-locks.json), [841 prediction blocks](PHerc0841-locks.json) and the two production records for [814](PHerc0814-comparison.json) and [841](PHerc0841-comparison.json).

## Check the arithmetic offline

Run from `scripts/scrollphase-repair` on the verifier branch. Use Python 3.12 and a fresh virtual environment. The offline command checks case identities, inputs, production records, geometry counts and the effect of dropping any case. The individual measurements and pooled quantiles require the array replay below.

```sh
python -m pip install . requests
d=verification/transfer
python "$d/audit.py"
python "$d/test_resume.py" -v
python "$d/chart.py"
```

## Regenerate all fits

The [PHerc. 1447 calibration controls](../../METHOD.md#repeat-the-geometry-test) need both the fitting inputs and the comparison meshes. Run both benchmark stages. Begin with an empty transfer directory. The preparation step verifies or retrieves the pinned upstream file and the two harmonic example meshes. Inspect the file before the subsequent run. The comparison loads only five named numerical functions and their SciPy imports after checking the SHA-256. The original [upstream implementation](https://github.com/salasana7/papyrus-repair/blob/bae01dea0e894d54e7e5ff9cf4f21455c4dad67d/fill.py) stays with its authors.

```sh
run=$(mktemp -d)
data="$run/pinned-data"
python examples/benchmark.py fit "$data" "$run/fits" --m7 "$run/m7" --fetch
python examples/benchmark.py score "$data" "$run/fits" --fetch
t="$run/transfer"
python "$d/comparator.py" "$t" "$run/fill.py" "$data" "$run/m7" --prepare
# Inspect "$run/fill.py" before running the remaining commands.
python "$d/transfer.py" select "$t" --fetch
python "$d/transfer.py" fit "$t" --reference "$d" --fetch
python "$d/comparator.py" "$t" "$run/fill.py" "$data" "$run/m7" --reference "$d" --fetch
python "$d/score.py" "$t" --reference "$d"
python "$d/audit.py" --folder "$t" --arrays
```

If a network request interrupts the comparison, run the same `comparator.py` command again with the same directory and reference. On resume, the checker verifies each saved fit archive and guided output. It restores the blocks read by both methods before checking coverage. Repair used 33 blocks on PHerc. 814 and 41 on PHerc. 841 that the published method did not read. Use a new empty directory for an independent rerun.

On the two [PHerc. 1447 controls](control.json) the harmonic coordinates reproduced exactly. Of 663,552 guided coordinate components, 199 differed, with a maximum change of 0.0009765625 voxel. The tolerance fixed in advance was 0.01 voxel. The sparse control volume had three implicit blocks in the bounding boxes. All trilinear samples that crossed block boundaries used measured corners. The new M7 runs read 172 and 219 distinct blocks. The published method used 139 and 178 of those respectively. All production arrays agreed with the original fit. The independent rescore used the original benchmark table routine and the stored proposal arrays to check all 120 rows and 15 pooled method rows.

## Sources

The [mesh dataset by GreenTomato5](https://huggingface.co/datasets/GreenTomato5/herculaneum-winding-meshes/tree/04b7eab94d59c24b09968c7c84757c7d7e54de23) is marked [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). We cropped known surfaces, removed 64 × 64 squares and measured the regenerated coordinates. The [source list](inputs.json) and [registration metadata](refs.json) identify the exact files and Vesuvius Challenge scans. Consult the [data terms](https://scrollprize.org/data) and applicable source terms before redistribution. This directory contains no full CT volumes, upstream source file or original mesh arrays.
