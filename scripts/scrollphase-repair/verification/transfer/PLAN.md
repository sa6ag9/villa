# Can the unchanged Repair fit transfer to another scroll?

Written before loading either T040 coordinate file or performing a fit on them. The public file index and prediction folder names are known. This is a geometry test. Surface predictions may have helped produce these meshes. They are references for recovery of a missing patch, not independent truth about the underlying papyrus.

## Fixed cases

Use the winding 40 four-voxel charts for PHerc. 814 and PHerc. 841 in GreenTomato5/herculaneum-winding-meshes at 04b7eab94d59c24b09968c7c84757c7d7e54de23. Use the level-zero M7 volumes for scans 20250804134230 and 20250821151531 respectively. Confirm each mesh and scan pairing. Verify mesh asset hashes against the index and record every prediction block read. Stop on a mismatch or unsupported scale. Do not use ink labels.

Place disjoint 72 by 72 squares on the chart from the top left at a step of 80. A square qualifies only when all its original coordinates are finite and nonnegative, its local neighboring distances are between 1 and 10 voxels and every local surface area element exceeds 1 square voxel. Sort qualifying squares by the hex SHA-256 of the UTF-8 string consisting of scroll ID (PHerc0814 or PHerc0841), row and column in decimal joined by slashes, with no trailing newline. Use the first 12 for each scroll, or all if fewer. Record the full list of chosen origins and masked input hashes before fitting. Do not replace cases. Report every rejection and unavailable case.

Hide the central 64 by 64 knots of each selection with -1 before fitting. Keep only the four-knot collar. No other intact observations are visible to the methods. Use the installed Scrollphase Repair 1.0.0 from revision 935a5c5c7a5ca4679ae35e197744dc5d9fe25ba5 without changing its settings. Fit the harmonic baseline (degree one), the clamped plate, the bounded curvature continuation and the full M7 fit. If the volumetric method cannot propose a result, record why. Incomplete runs cannot be called completed.

## Scoring after fitting

Use the same definitions as the PHerc. 1447 study. Compute the absolute displacement along the intact reference normal and the 3D Euclidean error on hidden knots. Report the count within three normal voxels, the count over ten normal voxels, Euclidean agreement within three voxels, median and 95th percentile normal errors, separately by scroll and method. Count paired improvements, ties and losses against the clamped plate and bounded continuation by the number of knots within three normal voxels. Show the worst and best differences against the bounded continuation. Do not transfer claims about the published PHerc. 1447 M7 implementation to this exercise. It is not run here. Results measure selected intact geometry on one winding per source. Minimize download volume and retain exact numerical records.
