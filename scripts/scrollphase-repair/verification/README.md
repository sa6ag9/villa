# Scrollphase Repair · independent ink verification

**The geometry improved. The ink result depends on the comparison.** On 24 artificial gaps in PHerc. 1447, the released fit recovered **44,434 more** annotated ink pixels than VC3D inpaint and **2,286 fewer** than the published M7 repair. Each made 53,818 false calls.

[Public tool review](https://github.com/ScrollPrize/villa/pull/3135) · [Method](../METHOD.md) · [Study](../INK.md) · [Verifier source](ink.py) · [Other scrolls](transfer/README.md)

## Fast check with standard Python

The verifier lives on its own branch of the public fork. [ink.py](ink.py) reads the original masks and the included, bit-packed predictions with the Python standard library. It imports no model, Repair code or scoring routines. Use Python 3.10 or later. The first three commands fetch a sparse checkout. Skip them if you already have this branch.

```sh
git clone --filter=blob:none --sparse --single-branch --branch scrollphase-repair-verifier-1.0.0 https://github.com/sa6ag9/villa.git repair-check
cd repair-check
git sparse-checkout set scripts/scrollphase-repair
cd scripts/scrollphase-repair
sha256sum -c verification/SHA256SUMS
python -I -S verification/ink.py --fetch
```

The last command downloads only two public label files, 44,849 bytes in total. It keeps them in memory. Successful output includes `PASS  216 gap rows, 27 summaries, 18 winding budgets from binary calls`. For a local copy of the [pinned benchmark](https://github.com/salasana7/papyrus-repair/tree/bae01dea0e894d54e7e5ff9cf4f21455c4dad67d) with `examples/w058/labels.npz` and `examples/w060/labels.npz`, supply its root instead of `--fetch`. The [w058](https://github.com/salasana7/papyrus-repair/blob/bae01dea0e894d54e7e5ff9cf4f21455c4dad67d/examples/w058/labels.npz) and [w060](https://github.com/salasana7/papyrus-repair/blob/bae01dea0e894d54e7e5ff9cf4f21455c4dad67d/examples/w060/labels.npz) files must match the registered hashes exactly. Keep all commands below in `scripts/scrollphase-repair`.

| Primary surface | Name in records | Ink hits | False calls | Recall |
| --- | --- | ---: | ---: | ---: |
| VC3D inpaint | villa | 89,933 | 53,818 | 23.982% |
| Published M7 repair | guided | 136,653 | 53,818 | 36.440% |
| Scrollphase Repair 1.0.0 | transport | 134,367 | 53,818 | 35.831% |
| Intact reference | published | 148,270 | 53,818 | 39.538% |

The denominator is 375,004 labeled positives and 1,076,383 labeled background pixels. A method can change which pixels it calls while matching the false-call total. The recount checks every case with a known label. It ignores unknowns.

### Exactly what changed

```sh
python -S verification/paired.py --fetch
python -I -S verification/gaps.py
python -I -S verification/raw.py
```

- [paired.py](paired.py) intersects predictions on the same certain pixels in the two masks. Compared with M7, Repair alone detected 21,139 labeled ink pixels, M7 alone detected 23,425 and both detected 113,228. The net difference splits into +1,781 on w058 and −4,067 on w060. [All 48 comparisons and six totals](paired.csv) include common, exclusive and missed positives and the corresponding counts for background.
- [gaps.py](gaps.py) joins the geometric and ink scores by winding and one-based gap number. Open the [underlying table](gaps.csv) or regenerate the figure with `--out` and an empty directory. Against M7, **20** gaps improved geometry. Of those, **5** gained hits, **5** lost hits and **10** were unchanged. Four gaps had no annotated ink, including w060 gap 9 with no certain pixels at all.
- [raw.py](raw.py) reconciles the [receipt index](raw.json) with the original inputs, detector records and section hashes. Anyone with the hashes can reconstruct the index. Directly testing the detector requires the CT replay below.

![All 24 gap differences against the published M7 repair. Geometry increases by 19,543 and annotated hits decrease by 2,286.](gaps.svg)

## What each check establishes

| Input | Test | Limit |
| --- | --- | --- |
| [Frozen decisions](../results/ink/calls.npz) and original published labels | Recount the pixels and verify all [per-gap](../results/ink/ink-by-gap.csv) and [pooled](../results/ink/ink-summary.csv) counts | A binary map alone cannot prove how its cutoff was chosen. |
| Continuous detector outputs | Match every logit hash, derive all cutoffs and masks, check average precision by gap and winding | Requires local outputs from the registered reader or a retained run. |
| Individual meshes, public CT and Reader V3 | Rebuild the input planes, normalization constants, logits and section hashes | Tests these sources and this experiment. Natural tears and letter identification are outside its scope. |

The [decision archive](../results/ink/calls.npz) has SHA-256 `8d5efb54a0e4b541e2a38ca9b7057c0e3d59012206e590281066fb81cd6a7b1e`. Each array has shape `12 × 256 × 32` bytes, with the leftmost pixel in the high bit of each byte. Winding images have 3 × 4 tiles of 384 × 384 pixels. Only the central 256 × 256 pixels of each tile are scored. The per-winding threshold takes complete score ties up to 5% of certain background. These are retrospective comparisons at a shared budget. A deployment cutoff would require separate calibration.

## Replay from detector outputs

Use the [detector replay](../INK.md#detector-replay-with-the-original-records) to generate outputs. The four primary surfaces need no additional solver. For all nine, the same instructions pin the optional solver revision. The binary checks still cover nine surfaces when the continuous replay covers four.

```sh
python -m pip install .
python verification/test_verifier.py -v
python verification/ink.py pinned-data --layers ../reader-output --primary
# For the nine-surface replay, use the next command instead of the preceding one.
python verification/ink.py pinned-data --layers ../full-output
```

The four-surface check verifies 96 logit arrays and eight thresholds. The full check verifies 216 arrays and 18 thresholds. It reconstructs the entire winding before Gaussian smoothing, groups equal scores with NumPy, then recomputes average precision and checks the binary mask bit for bit. The check fails on a changed logit hash. Numerical libraries and CPU versions can affect exact replay. [Ten small tests](test_verifier.py) cover packing, scoring, ties, empty classes, source verification and invalid inputs.

## Compare decisions across CPUs

The [Villa review](https://github.com/ScrollPrize/villa/pull/3135#issuecomment-8057267225) reproduced the primary masks on a CPU where the raw scores differed. Keep the strict check above. If it rejects a logit hash, [decisions.py](decisions.py) answers a separate question. After recalibrating each threshold at the original background budget, did any pixel change its classification?

Run the following from the same checkout, with the two local label files and a **completed** retained-output directory. Use an empty directory for a new hardware or library configuration. A resumed run will reuse completed tiles.

```sh
python verification/test_decisions.py -v
python verification/decisions.py pinned-data ../reader-output
# For all nine methods, use the next command instead.
python verification/decisions.py pinned-data ../full-output --full
```

The checker validates the registered inputs, including the CT inventory, mesh, stack, Reader V3 weights and normalization records. It checks each requested array against the replay's own receipt before comparing its hash with the original. It then rebuilds both windings, smooths them, and recalculates cutoffs using whole score ties. It compares all 256 × 256 center pixels in each gap, including pixels without certain labels. It reports changes to annotated hits and false calls separately. The primary comparison covers **6,291,456 decisions** across four methods. The full comparison covers **14,155,776** across nine.

The JSON report lists every changed-pixel count, the recorded and recalibrated thresholds, exact hash counts and absolute changes in average precision (AP). It uses no tolerance for a changed decision. A nonzero pixel count produces a nonzero exit status even if the total ink hits match. Zero changed decisions establishes equality of the masks at this budget only. The underlying floating-point scores, AP, or rendered images can still differ. The diagnostic checks retained records. It does not authenticate a run or fetch CT.

### Reproducing the CPU comparison

On an AMD EPYC 9V74 with PyTorch 2.8.0+cpu and one thread, limiting oneDNN to AVX2 changed **96 of 96** primary logit hashes. The strict check correctly failed. After recalibration, **0 of 6,291,456** decisions changed across the eight winding and method combinations. The largest absolute change in AP was 3.60 × 10⁻⁸ or less per winding and 5.10 × 10⁻⁷ or less per gap. These figures describe this run. Other environments may give different results.

After the [primary replay](../INK.md#detector-replay-with-the-original-records), use a fresh output directory. This limit only affects a CPU and library build that would otherwise use newer instructions.

```sh
ONEDNN_MAX_CPU_ISA=AVX2 python examples/ink_replay.py pinned-data fits ../reader-avx2 \
  --vendor ../reader-inputs/vendor --weights ../reader-inputs/v3.pth \
  --ct-cache ../ct-cache --fetch
python verification/ink.py pinned-data --layers ../reader-avx2 --primary
# Run separately, even if the strict check above failed on a logit hash.
python verification/decisions.py pinned-data ../reader-avx2
```

## Replay directly from CT with limited disk

For this optional route, complete the [nine-surface geometry preparation](../INK.md#detector-replay-with-the-original-records) through `--full --geometry-only --fetch`. Prepare the pinned reader in `../reader-inputs` as documented there. Review the downloaded source before inference. Start with an empty receipt directory. This command reads 627 native CT objects for the reader plus two for the cross-sections, 1,319,108,608 unique bytes. A cache eviction can require another read.

```sh
python verification/stream_check.py pinned-data fits ../reader-inputs/vendor ../reader-inputs/v3.pth ../replay-receipts
python -I -S verification/raw.py --receipts ../replay-receipts
```

This route checks nine methods on all 24 tiles in memory. The reader sees the measured CT and mesh coordinates. It does not read the scored ink labels. To resume a transfer interruption, add `--resume` to the first command. Previously completed receipts are compared with the expected mesh, CT and detector records before being reused. Use a fresh directory to rerun every inference. To inspect or rescore continuous outputs, use the retained-output workflow above.

For a visual check after a retained run with `--sections`, the [plate generator](../examples/ink_plates.py) makes 24 local comparison figures. Verify them with the absolute manifest path below. Font and rendering versions can change the PNG bytes.

```sh
manifest="$PWD/verification/plates.sha256"
(cd ../plates && sha256sum -c "$manifest")
```

See the [separate geometry check on PHerc. 814 and 841](transfer/README.md) for the paired counts, including both losses to bounded geometry. All external materials retain their [source terms and credits](../INK.md#detector-replay-with-the-original-records). This branch supplies software and numerical records. Retrieve benchmark labels, CT, models and comparator code from their respective providers.
