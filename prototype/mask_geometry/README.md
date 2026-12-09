# A-domain manifest admission: review candidate

This draft isolates A-013.1 from PR #17. It does not add production admission,
real photographs, external annotations, A-014 experiments, B/C, or Core changes.

## Machine check vs. human authorization

`VERIFIED` and CLI exit 0 mean the machine checks passed, not that the
rights holder is authenticated or the material is approved. This validator
does not set `admission_ready` to true. Record the authorization decision
separately, against the same material and its intended use. Keep real
photographs, restricted derivatives, and approval credentials outside Git.

## First supported raster profile

Use read-only input roots under the operator's control. Originals are
single-frame L/RGB PNG or JPEG, with no EXIF rotation. The canonical gray
pixels are OpenCV grayscale decode without orientation. Derived grayscale
and masks are lossless single-channel 8-bit PNG. Gray must match the original
decode pixel for pixel. Foreground is 255 for dark pixels `<= threshold`
or light pixels `> threshold`; other pixels are 0. The prototype limits
each read to 16 MiB and each raster to 4,000,000 pixels. Do not use this
prototype as a sandbox for arbitrary untrusted files. Finite simple polygon
rings are required; holes must be strictly inside the exterior.

## Tests and promotion

Install `.[analysis,trace,geometry]`, then from the repository root run:
`python -m unittest discover -s prototype/mask_geometry/tests -v`.

The CI matrix runs these generated fixtures on Windows and Ubuntu. Before
marking the PR ready, verify the runs for the same SHA and obtain a separate
redacted real-material positive record from the authorization owner. Passing
the fixture suite never replaces that record or independent review.
