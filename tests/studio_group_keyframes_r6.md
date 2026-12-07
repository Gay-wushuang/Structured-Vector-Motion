# R6 independent Studio acceptance

The planning line ratified sections 1–6 at
c877f0c9a28c6e357d2426cdbffc4643d14ea1bd in
85ed05f1544c162a32cf0193225c83662a44dc5b. The dispatch baseline is
c3f02a69ef3b9b16e10d3a1e7b843be54a0f83cc. R5 §7 continues to apply.

| Gate | Independent evidence |
| --- | --- |
| A1 | Real HTTP on Demo 001 and Spec 31 for all four channels. In-range and end insertion, equal-to-sample insertion, collision suffix, one Change and one child Revision. Fixed quarter- and three-quarter-interval samples distinguish linear from ease-in-out inside both new intervals and after appending a tail key. |
| A2 | Seek after preview, reject overrides and accept the locked insertion. |
| A3 | Invalid input, normal open/Schema 400, runtime Policy preview and accept 403, stale Revision and candidate 409. |
| A4 | Replace, cancel, reopen, concurrent accept, Undo/Redo, injected navigation evaluation and render failures, and an accept projection failure that can be retried. |
| A5 | Zero and negative scale and a finite-scale counterexample. The changed Demo 001 fixture renders at the insertion tick 24 and fails at tick 25. Two finite translate.x insertions on an already scaled Group render at tick 24 and fail at tick 0 or 25. Both production boundaries must reject without partial publication. Normal open rejects the invalid opening frame and reopens the original document. |
| A6 | Real Edge downloads the accepted project and FINAL SVG during preview, after cancel and after accept. A normal open of the download reproduces the same fixed-viewBox SVG bytes at each recorded tick. |
| A7 | R5 track creation and R6 insertion, anchored acceptance, independent segment tokens and acceptance, and a generated Phase 1 reference bundle. Static cubic-path Groups and Groups containing animated construction wrapped in Transform or Clip accept ordinary translation or rotation and reopen with identical FINAL samples. The existing R5, Studio and Golden suites remain part of unittest discovery. |

Only the runtime-deny fixture bypasses the public Schema while opening the
document. The preview-denial request runs real Policy. A temporary Policy
bypass prepares the pending candidate for the accept-denial request, which
runs real Policy. The scale acceptance fixture bypasses the scale check only
while preparing the candidate.

## HTTP replay

Install the repository's declared development and optional test dependencies.
Run from the candidate root:

    python -m unittest discover -s tests -p test_studio_group_keyframes_r6.py -v

To test the unchanged dispatch baseline or a separate implementation checkout,
run the same command from that root with the absolute tests directory of this
branch as the discovery start directory. Python then loads production modules
from the current checkout. Record both checkout and test source SHAs.

## Edge replay

Use Node.js, Microsoft Edge, the same Python dependencies and Playwright Core
1.58.2. The browser runs in a fresh headless context against a private loopback
Studio server. Install the driver outside the repository or set
SVM_R6_PLAYWRIGHT to the absolute driver package directory. Example PowerShell
from the exact candidate checkout:

    npm install --prefix "$env:TEMP/svm-r6-browser-driver" --no-save playwright-core@1.58.2
    $env:SVM_R6_PLAYWRIGHT = "$env:TEMP/svm-r6-browser-driver/node_modules/playwright-core"
    $env:SVM_R6_EXPECT_SHA = "<full integration checkout SHA>"
    node tests/studio_group_keyframes_r6_edge.cjs

SVM_R6_PYTHON optionally selects the interpreter and SVM_R6_REPO selects the
candidate checkout when the script lives in another worktree. The expected
SHA check requires a clean tracked tree. Reports, downloaded files, fixture
copies and screenshots go to build/r6-browser by default or to the directory
selected by SVM_R6_ARTIFACTS. Use a fresh output directory for each run.

The raw report records the checkout, browser version, actions, candidate and
Revision IDs, original project hashes, and FINAL SVG hashes before and after
reopen. Keep the machine-local server log and generated files outside tracked
source. Record GitHub Actions push HEAD and any PR test merge checkout
individually when citing the four-job matrix.
