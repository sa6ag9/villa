# villa — GROUND TRUTH

**Repo:** `sa6ag9/villa` (public fork on the personal account)
**Classification:** THIRD-PARTY REFERENCE MIRROR — not Savage code, not a Savage AI Studios product.
**Status header:** GROUND TRUTH — first edition, 2026-12-09. Written from the estate adversarial full-read of 2026-12-09 (`READ-REPORT.md`, partial source — see the caveat in §5) plus a live check on 2026-12-09 confirming `main` at `f76124709b200dd6ba411bf048378f5761795f89` and that no `GROUND_TRUTH.md` existed at the root before this filing. Where any other document, listing, or estate surface disagrees with this file about what villa is, this file wins.

## 1. What this repo is

`sa6ag9/villa` is a mirror/fork of the Vesuvius Challenge's public monorepo, upstream `ScrollPrize/villa`: the tooling to CT-scan, segment, unwrap, and ML-read the carbonised Herculaneum scrolls, plus the scrollprize.org website source.

Evidence, from the repo itself:

- `README.md` (lines 7–8): "This repository contains the source code for Vesuvius Challenge: scroll tools, libraries, our website, data processing scripts" — and its licence/stars badges resolve to `github.com/ScrollPrize/villa`, not to this account.
- `LICENSE` (line 3): "Copyright (c) 2024 Vesuvius Challenge", MIT terms.
- GitHub itself records this repository as a fork, described as "The Vesuvius Challenge monorepo".
- Named upstream contributors are credited per area in the README (for example ink-detection to Youssef Nader and Luke Farritor, spiral-fitting to Paul Henderson, thaumato-anakalyptor to Julian Schilliger). The vendored SAM2 tree under `foundation/sam2-photogrammetry/` carries "Copyright (c) Meta Platforms, Inc. and affiliates." at line 1 across its files.

## 2. Authorship — zero Savage authorship (SERIOUS #104)

A full-text sweep of the present portion of the read (see §5) for `savage`, `sa6ag9`, `nick savage`, and `ovmtruth` across every present `.py/.md/.txt/.toml/.yaml/.json` file returned **zero hits**. Copyright present in the tree belongs to the Vesuvius Challenge and to Meta Platforms (SAM2 tree).

Therefore:

- villa is **not** part of the Savage AI Studios product estate, and must never be listed, sold, or described as a Savage product or as evidence of Savage AI Studios capability in scroll reading, ML, or volume processing. The capability on display belongs to the Vesuvius Challenge team and its named contributors (and, for SAM2, Meta).
- The MIT licence permits use, copying, and modification **with the copyright notice retained** (`LICENSE`, lines 12–13). Licence permission is **not** authorship. Under the estate's clean-room building law, villa code must never be shipped into a Savage repo as Savage-original work; any reuse follows MIT terms with attribution intact.
- This classification is proven for the portion read. It is not extended by assertion to the unread remainder (see §5) — but nothing in the read portion suggests any Savage-authored area exists, and the burden for any future "ours" claim about any part of villa is a file-level authorship proof, not presence in this account.

## 3. Consumer risk — pickle deserialisation in live pipelines (SERIOUS #102)

Savage's risk here is as a **consumer** of upstream code, not as its author. The fix in upstream code is upstream's to make; this file records the standing consumer mitigation.

**Proven in the present portion:** live (non-deprecated) pipelines call `pickle.loads` on stored data, including:

- `spiral-fitting/tracks.py:428` and `:1214` — unpickling entries loaded from dbm/SQLite track stores; also `spiral-fitting/grow_track_grids.py:172,357`, `spiral-fitting/tracks_to_ome_zarr.py:115`, and `spiral-fitting/visualization.py:47`.
- `gpu_manager/src/villa_gpu_manager/cohort.py:54` — `pickle.loads(memory.buf[:self.size])` on bytes from shared memory.

Pickle deserialisation is arbitrary code execution for anyone who can write the store. The track stores are pipeline intermediates that community tooling exchanges between challenge participants, so a poisoned store handed between participants executes on load. The gpu_manager case is bounded by same-host shared memory (an attacker already needs local access); the spiral-fitting case is not — its inputs are files.

**Standing consumer mitigation (binding on any estate use):**

- Only load track stores and other pickle-serialised stores that were **produced locally** by a run you control.
- **Never** load a store received from another challenge participant, a download, or any other external source.
- This mitigation stands until upstream replaces pickle with a typed serialisation (the stores already carry numpy arrays; `.npy`/zarr or a schema'd format suffices) or signs stores and verifies signatures before load. Do not treat an upstream version bump alone as closing this risk — verify the serialisation change in the code first.

No estate code was changed by this filing, and no upstream code was changed. Nothing in villa was executed to produce this file.

## 4. Deprecated area — thaumato-anakalyptor revival conditions (SERIOUS #103)

`deprecated/thaumato-anakalyptor/` is explicitly deprecated and superseded. It is a minefield only if someone revives it. **Proven in the present portion:**

- Unsafe YAML load: `deprecated/thaumato-anakalyptor/ThaumatoAnakalyptor/mask3d/datasets/semseg.py:703` and `thaumato_dataset.py:721` call `yaml.load(f)` with the safe Loader line commented out directly above — unsafe deserialisation of config files.
- Shell-outs with interpolated paths: `os.system(f"cp {path} {output} ")`-style calls throughout, including `finalize_mesh.py:19,26`, `mesh_merger.py:30`, `mesh_quality.py:34`, `instances_to_graph.py:1218`, and `grid_to_pointcloud.py:778`, plus constant-string `os.system("rm -rf …")` in `graph_problem/graph_solve.py:101–102,139–140,224–225`.
- Extensive `pickle.load` on pipeline files (for example `graph_to_mesh.py:100,1332,1430,1717`), and a real `eval()` on file lines in deprecated `grid_to_pointcloud.py:495`.

**Revival conditions (all required before any code in this directory is run again):**

1. Replace every `yaml.load` with `yaml.safe_load`.
2. Replace `os.system` copy/remove calls with `shutil.copy` / equivalent library calls — no shell at all for file operations.
3. Any remaining external command runs through `subprocess` with an argv list — never an interpolated shell string.
4. The pickle loads are subject to the same rule as §3: locally produced files only, never untrusted inputs.

Standing rule until then: do not run `deprecated/` code on untrusted inputs.

Related minor notes from the same read, recorded so they are not rediscovered as alarms: `deprecated/` contains committed `.DS_Store` files and `__pycache__/*.pyc` (hygiene only); `deprecated/ink-detection/tifxyz_dataset/example_creds.json:4` holds a password field whose value is the literal placeholder word for a password — an example file, not a credential; and Meta's vendored SAM2 demo backend (`foundation/sam2-photogrammetry/demo/backend/server/app.py:140`) binds `0.0.0.0:5000` if run — do not expose it beyond localhost.

## 5. Partial-read caveat — what this file does not claim

The estate read that grounds §§2–4 was **partial**, and this file does not overclaim the remainder:

- The live `main` tree contained **6,763 blobs (~928 MB)**. The read covered **3,455 files (51.1%, ~330 MB)** present on disk; fetching stopped on a GitHub HTTP 403 secondary rate limit on 2026-12-09. The exact head SHA at read time was not captured.
- Coverage is biased by fetch order (roughly tree order; later paths likelier missing). Concretely, the top-level `volume-cartographer/` tree (VC3D) is absent from the read portion, as is most of `vesuvius/` and the >2 MB media class. This file makes **no claim** about those areas — including no secrets clearance for them.
- What is proven is proven for the present portion, with file:line evidence in §§2–4. The secrets hunt on that portion was clean (no committed secret values; only CI secret *references* by name, environment-variable lookups, and the placeholder example in §4). That clearance does **not** extend to the ~3,308 unfetched blobs, to commit history, or to any branch other than `main`.
- If the remainder is ever fully read, this file should be updated and the caveat narrowed or removed with the new coverage numbers stated.

## 6. How to verify

- Read `LICENSE` line 3 and `README.md` lines 7–8 and its badge URLs: copyright and identity are the Vesuvius Challenge's, upstream `ScrollPrize/villa`.
- Check the repository's fork status and description via the GitHub API (`GET /repos/sa6ag9/villa`): recorded as a fork, "The Vesuvius Challenge monorepo".
- Re-run the authorship sweep of §2 over the present text/code/config files: zero hits for the four search terms.
- Open the cited lines in §3 and §4 and confirm the `pickle.loads`, `yaml.load`, and `os.system` calls as written.
- Confirm this file is the only estate-authored addition: the filing that landed it changed no upstream file.

## 7. What is NOT true

- **villa is not a Savage product, and none of the code read is Savage-authored.** Presence in the `sa6ag9` account does not make it part of the Savage product estate.
- **MIT permission is not authorship.** Reuse is allowed under MIT terms with attribution intact; representing reused code as Savage-original is not.
- **This repo is not fully read.** 48.9% of blobs were never fetched (see §5); claims about `volume-cartographer/`, the `vesuvius/` library proper, commit history, and the unread remainder's secrets state are unverifiable from the estate read.
- **The consumer risks in §§3–4 are not fixed by this file.** They are documented, with binding consumer mitigations and revival conditions. The code-level fixes belong to upstream.
- **Nothing in villa was executed, built, or installed** to produce this classification, and this filing adds no dependencies of any kind.
