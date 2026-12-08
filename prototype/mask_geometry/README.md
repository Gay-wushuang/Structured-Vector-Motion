# A-domain manifest admission: review candidate

This draft factors the photo-manifest validator and its minimum mask-geometry dependency out of upstream PR #17 (`ece07f6938198ee6f102b25ff80a862d19a70287`), on top of upstream `c44cb390e395b66571355897ed32d26b0a0a73a3`.

It does not add real photographs, external annotations, A-014 experiments, B/C code, public interfaces or CI workflow changes. This is isolated prototype code, not production data admission approval. Existing review findings and source-authorization requirements must be rechecked on this exact candidate before promotion.

Run the benign smoke check from the repository root with:
`python -m unittest discover -s prototype/mask_geometry/tests -v`.

Before marking ready: add approved positive evidence, verify the independent admission suite against this exact SHA on Windows and Ubuntu, and record any deferred cases explicitly.
