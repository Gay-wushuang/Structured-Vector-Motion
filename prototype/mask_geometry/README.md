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
single-frame 8-bit L/RGB PNG or JPEG, with no EXIF rotation. The source
declarations are `color_space: "gray"` for L or `"rgb"` for RGB and
`bit_depth: 8` per channel. They must match the encoded raster before
grayscale conversion. The canonical gray pixels are OpenCV grayscale
decode without orientation. Derived grayscale
and masks are lossless single-channel 8-bit PNG. Gray8, binary masks and
visible masks all require PNG IHDR bit depth 8 and color type 0 before
decoding. A decoder's conversion to an 8-bit array cannot establish the
encoded bit depth. Gray must match the original
decode pixel for pixel. Foreground is 255 for dark pixels `<= threshold`
or light pixels `> threshold`; other pixels are 0. The prototype limits
each read to 16 MiB and each raster to 4,000,000 pixels. Do not use this
prototype as a sandbox for arbitrary untrusted files. Finite simple polygon
rings are required; holes must be strictly inside the exterior. Each 255
visible-mask pixel must be global foreground and its center
`(column + 0.5, row + 0.5)` must be inside that object's filled polygon.
Centers on either an exterior or a hole boundary are rejected.

## Tests and promotion

Install `.[analysis,trace,geometry]`, then from the repository root run:
`python -m unittest discover -s prototype/mask_geometry/tests -v`.

The CI matrix runs these generated fixtures on Windows and Ubuntu. Before
marking the PR ready, verify the runs for the same SHA and obtain a separate
redacted real-material positive record from the authorization owner. Passing
the fixture suite never replaces that record or independent review.

 
## Strict malformed-input handling

Malformed enum values are rejected as structured validation errors rather than
raising an uncaught type error. The CLI also rejects duplicate JSON object keys
and non-standard numeric tokens such as `NaN` and `Infinity`; it returns the
same structured `MANIFEST_INVALID` refusal for ambiguous or invalid JSON.

## R2 input and access boundary

Full manifests must declare `schema` as `svm-a011-real-photo-manifest-0.1`.
Unknown fields in the manifest or its records produce a structured rejection.
The standalone repository-policy check accepts partial records and verifies a
schema version when supplied. A visible mask requires its own SHA-256.

The operator provisions local read-only material roots and controls their
parents, mount configuration, contents and permissions. Fixture roots contain
only generated test files. The external root must be a separate absolute
directory outside Git. The CLI manifest path is an operator-selected input.
This checkout has no trusted approval record. Real admission stops before any
material read with `AUTHORIZATION_NOT_REVIEWED`. Its machine validation can be
exercised in fixture mode. A genuine approval needs an independent record
binding the material and its intended use.

Each fixture validation pins separate repository and external directory
handles until all files have been checked. Resolution, reading and final
validation compare the directory binding with its initial identity.
Windows compares the full volume serial and 128-bit directory ID from
FILE_ID_INFO. POSIX uses the pinned directory descriptor and device/inode
pair for relative no-follow opens. A change or an unavailable identity
blocks validation, even when the leaf files retain their original IDs.

The reader rejects link components, reparse points, device names and ADS.
POSIX opens each component relative to a directory descriptor with no-follow
flags. Windows accepts ordinary local long paths and 8.3 aliases after
checking the original and canonical components for reparse points and
verifying they identify the same object. It checks the final handle path
against the canonical long path before reading. File identity,
size and modification time are checked across resolution, open and read.
Hashing and decoding use the same bounded byte snapshot. Filesystem controls
remain a deployment responsibility. Hard links, hostile mounts, a writable
parent or an attacker controlling the host fall outside this threat model.
The limits apply per file and per raster. A service processing arbitrary input
would also need operation-wide resource limits and process isolation.

### R5 local synthetic experiment

The test-only decision harness binds an independently supplied synthetic decision to the exact fixture manifest bytes (including asset roles and digests), purpose, candidate and environment. Only the generated-fixture suite imports it. The CLI and admission path have no grant provider. A synthetic approval can start fixture machine checks only. Each material digest is checked on the bounded read snapshot before decoding; a mismatch ends the material walk.
