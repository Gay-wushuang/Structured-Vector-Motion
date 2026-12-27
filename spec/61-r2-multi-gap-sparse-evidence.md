# Multi-Gap Sparse Observation / Sparse Evidence v0 (R2)

Status: normative, explicit configured-N multi-gap recovery subset. This spec
generalizes the frozen S10D one-internal-missing-occurrence policy
(`svm-one-internal-missing-occurrence@0.1`, `spec/55`) to an explicitly
configured number of missing schedule occurrences. It changes no frozen
contract of S10D, R0, R1, Camera consensus, or any authoring adapter.

## Existing support and actual blockers

The frozen S10D policy hardcodes `max_missing_occurrences = 1` and validates it
literally in `read_policy`. A schedule with two skipped occurrences, or one
merged two-occurrence gap, rejects today. This is a deliberate policy constant,
not a mathematical limit.

Two blockers prevented simply raising the constant:

1. `_compensated_payloads()` requires the Camera, target translation, and
   target similarity interval tick sets to be identical. A gapped identity has
   no interval whose endpoints are missing ticks, so a full-schedule Camera
   segmentation can never satisfy this equality for a sparse target.
2. Geometry-aware similarity evidence and the geometry-translation reader
   verify compensation against a complete Camera chain over the same
   segmentation, which a gapped target cannot provide.

S10D solved this for one gap with a versioned endpoint-span input.
R2 keeps the same mathematics and removes only the count limit: the
compensation segment requirement is defined over the **planned observation
tick set** (the explicit schedule minus the explicitly declared missing
occurrences), not over the full schedule. The Camera chain itself must still
cover the full declared schedule, because anchors are always visible; only the
target is sparse.

The governing invariants are explicit temporal identity/binding/authoring,
INV-REF-001/002, INV-PROP-001/002, INV-TXN-001 and INV-TIME-003/010/011.
Missing is not an observation, evidence is not authoring authority, and runtime
interpolation is not observed evidence.

## Explicit multi-gap policy

`MultiGapTemporalIdentityPromotionAdapter` takes one accepted R0 observation
Artifact, one explicit inference ID per declared gap, `expected_tick_schedule`,
and `missing_ticks`. The
schedule must be a strictly increasing list of non-negative integer ticks with
at least three entries. `missing_ticks` must be a non-empty, sorted list of
distinct internal members (never the first or last schedule entry).
`max_missing_occurrences` is an explicit configured integer `N >= 1` supplied
by the caller; no production constant encodes a fixture value.

Definitions:

- *Missing set* `M = missing_ticks`, declared explicitly by the caller. The
  policy does not discover visibility or infer why a shape is absent.
- *Gap*: a maximal run of consecutive schedule entries in `M`. Adjacent
  missing occurrences merge into one gap. The number of missing occurrences
  merged into any single gap SHALL NOT exceed `N`.
- `|M| <= N`.
- *Observed ticks* `observed_ticks = schedule − M`, with at least two entries.
- Distinct gaps are separated by construction; they never share a missing
  tick, and each gap's bridge is `(predecessor observed tick, successor
  observed tick)`.

Policy identity: `svm-multi-gap-observation@0.2`.

Schema: `svm-multi-gap-observation-policy-0.2`.

Media: `application/vnd.svm.sparse-observation-policy+json;version=0.2`.

The recorded Artifact contains the explicit schedule, the full `missing_ticks`
list, `max_missing_occurrences = N`, planned observed ticks, Temporal Identity,
one per-gap record (bridge endpoints, endpoint observation IDs, exact
R0/inference and observation Artifact IDs), and the merged-run lengths. It is a
policy record, not a missing-frame observation or invented geometry.

For every gap, the formal R0 inference is reproduced from the recorded
observation Artifact; only a SUPPORTED candidate connecting that gap's bridge
endpoints may be promoted. Every other candidate must also reproduce exactly —
a mismatch rejects. The existing R1 adapter creates/extends the ordinary
identity. Promotion, per-gap R0/inference record, and policy attachment commit atomically
through registered Changes (INV-TXN-001). If any gap is UNCERTAIN or REJECTED,
the entire promotion rejects; no partial multi-gap identity exists. Missing
first/last observations, a merged gap longer than `N`, `|M| > N`, a duplicate
policy for the same identity, or an attempt to attach a second gap policy to
one identity all reject. This duplicate-policy rule is enforced in both
cross-version directions: the v0.1 sparse attach Change (`spec/55`) also
rejects an identity that already holds a v0.2 policy, and this v0.2 attach
Change rejects an identity that already holds a v0.1 policy. The guard changes
no frozen v0.1 policy artifact, schema, media type, or compensated output.
No threshold is relaxed and no parallel
occluded-identity type exists.

"Short" remains defined only relative to the explicit schedule, never
wall-clock duration. A SUPPORTED long-span bridge does not itself establish a
short gap; it establishes only what the recorded evidence supports, over the
recorded bridge, under the declared `N`.

The frozen S10D `svm-one-internal-missing-occurrence@0.1` policy, its schema,
its media type, and its `0.2` compensated outputs remain valid and unchanged.
R2 rejects v0.1 policy media and v0.1 readers reject v0.2 media; no cross-read
is permitted in either direction.

## Sparse S0/S4 evidence over the planned observation set

Sparse translation and similarity evidence MAY hold on the planned observation
tick set of the gapped identity. Their intervals are exactly the consecutive
pairs of `observed_ticks`:

- A pair bridging a gap carries that gap's exact R0 inference ID,
  correspondence Artifact ID, and geometry Artifact ID lineage. It is evidence
  of the bridge correspondence only, never of the missing occurrences inside
  it.
- A pair of schedule-adjacent observed ticks is an ordinary observed interval
  with ordinary observed provenance.

Endpoint observation IDs and R1 provenance must match the current Temporal
Identity. No binding, observation ID, keyframe, or lineage may exist for any
missing tick. Identity bindings are exactly `observed_ticks`; more or fewer
bindings reject.

## Dense Camera and sparse Target compensation

`MultiGapCameraCompensatedMotionAdapter` requires the same four already
accepted Artifacts as S10D: complete consensus Camera evidence, target S0,
target S4, and the multi-gap policy — with the policy at v0.2 media. Anchor
selection and target Temporal Identity remain explicit. All consensus anchors
are rechecked using the existing static-anchor subset. The Change captures the
current identity, anchors, Groups, animation and presentation for atomic stale
rejection. It grants evidence attachment authority only.

The complete Camera chain must still cover the full declared schedule;
`camera_view_state_by_tick()` continues to read only exact absolute endpoints
and rejects any missing Camera tick. Camera consensus itself remains complete
and unchanged.

Compensation segments are required to cover the **planned observation set**,
not the full schedule. For each consecutive pair of `observed_ticks`
`(s, t)`, record one Camera endpoint span containing:

* source/target ticks and exact `V_s`, `V_t`;
* relative transform `V_t × inverse(V_s)`;
* the original consensus Artifact ID and every covered Camera interval ID,
  including intervals that cross a missing run;
* a deterministic `camera-endpoint-span:` hash and multi-gap policy identity.

Spans are derived Camera inputs, not target observations and not replacement
Camera consensus intervals. No Camera state is interpolated, fitted, averaged,
or obtained by adding interval translations. Because both the span list and the
target evidence are keyed on the same planned observation pair set, the frozen
`_compensated_payloads()` tick-pair equality holds without modification: the
spans are passed as the Camera segmentation. The compensated segment set is
exactly the planned observation pair set — one compensated translation and one
compensated similarity interval per pair, no interval touching a missing tick.

The spans feed the unchanged `_compensated_payloads()` math:

```text
world_relative = inverse(V_t) × observed_target_relative × V_s
```

R2 outputs are explicitly versioned:

* `svm-camera-compensated-translation-motion-0.3`
* `svm-camera-compensated-similarity-motion-0.3`

Their existing media names carry `version=0.3`; identities carry `@0.3`.
Policy is `svm-multi-gap-camera-similarity-compensation@0.1`. They retain
original source IDs and target interval IDs, and add
`sparse_observation_policy_artifact_id` and the complete `camera_spans`. Each
gap-bridging output interval additionally carries its gap's R0/inference/
geometry lineage. Acceptance reproduces payloads and provenance from the exact
accepted source Artifacts. Legacy v0.1 non-sparse, exact-segmentation
compensation and S10D v0.2 sparse outputs are unchanged and remain the only
inputs their existing readers accept.

## Explicit authoring and interpolation

`GeometryTranslationTracksAdapter` resolves the new versioned inputs and
recomputes the same Camera endpoint spans before its frozen Group similarity
accumulation and fixed-origin decomposition. It does not author from S0 bounds
displacement. Existing rotation/scale CREATE adapters read the new verified
similarity version. Camera Track authoring continues to consume the original
full consensus, producing Camera keyframes at every schedule tick including
missing-target ticks.

Track provenance leads through the explicit binding and compensated evidence
to the multi-gap policy, per-gap correspondences, actual occurrences, S0/S4
and full consensus Camera. No lineage claims a target observation at any
missing tick. At a missing tick the Target pose is linear runtime interpolation
between recovered endpoints. It has no observation ID, identity binding,
keyframe, or observation provenance, and the authored Document does not infer a
visibility Track. Evaluating it may render this interpolated Target; that is
not a recovered observation of the occluded pose.

## Invariants and red lines

R2 is governed by, and preserves:

- **INV-REF-001 / INV-REF-002** — every consumed external and derived Artifact
  is content-addressed; paths and URIs are locators only. Gap lineage is
  recorded as Artifact IDs, never as file references.
- **INV-PROP-001 / INV-PROP-002** — multi-gap recovery reaches the Document
  only as a Proposal on a base revision; acceptance re-verifies constraints,
  anchors, identity, and base-revision staleness before any Change applies.
- **INV-TXN-001** — promotion, every gap record, policy attachment, and
  evidence attachment are one atomic user-visible intent; any gap failure
  rejects the whole transaction.
- **INV-TIME-003** — integer Timebase, explicit schedule, and deterministic
  sampling are unchanged; equivalent inputs produce equivalent sampled Frames.
- **INV-TIME-010** — Camera remains one outer world-to-view transform;
  compensation never rewrites Entity, Group, or construction state.
- **INV-TIME-011** — the bridge correspondence is a hypothesis; it becomes a
  stable identity only through explicit promotion with exact evidence
  provenance, never merging conflicting identities and never creating
  animation by itself.

Red lines, restated:

1. **Missing is not an observation.** No observation, binding, keyframe,
   lineage, or Entity state may exist at a missing tick.
2. **Evidence is not authorization.** Accepted gap evidence grants attachment
   authority only; it never authorizes geometry, style, hierarchy, or
   presentation changes.
3. **Runtime interpolation is not observation evidence.** An interpolated pose
   at a missing tick is a render-time sample with no observation provenance
   and must never be recorded, exported, or re-imported as evidence.

Additionally forbidden: inventing geometry for missing occurrences; introducing
a parallel occluded-identity Entity or identity type; relaxing any R0
threshold, scoring rule, or SUPPORTED criterion.

## Frozen list

This spec explicitly does not change:

- R0 correspondence thresholds, candidate scoring, or SUPPORTED/UNCERTAIN/
  REJECTED criteria;
- the Temporal Identity schema, the R1 promotion Change, or generic R1
  promotion semantics;
- ArtifactStore behavior, content addressing, or Artifact kinds;
- Camera consensus semantics (S10C/S11B), anchor selection, or measured-policy
  adapters;
- MotionEvaluator interpolation (linear, per-Track, integer Timebase);
- geometry-correct translation mathematics: `_compensated_payloads()`,
  fixed-origin decomposition, and frozen Group similarity accumulation;
- the S10D v0.1 policy, its artifacts, and S10D v0.2 outputs;
- SVG occurrence producers, Document Format v0.1, or any authoring Change
  authority.

Any change to the above requires its own versioned slice and specification.

## Executable proof and acceptance criteria

The R2 example freezes an explicit schedule with two isolated missing
occurrences (`SCHEDULE = (0, 12, 24, 36, 48)`, `MISSING = (12, 36)`, `N = 2`),
always-visible anchors, and pan/rotation/uniform-scale Camera motion, mirroring
the S10D fixture structure. The merged two-occurrence gap shape
(`missing = (12, 24)`) is exercised by its own dedicated single-purpose
scenarios. Ground Truth generates the input SVGs and final assertions and is
never a recovery input. Each criterion below is directly translatable into a
test assertion.

1. With `N = 2`, two isolated missing occurrences promote atomically into one
   identity whose bindings are exactly the observed ticks, ordered.
2. One merged two-occurrence gap promotes atomically with a single bridge
   correspondence spanning both missing occurrences and carrying exact
   R0/inference/geometry lineage.
3. A merged gap of `N + 1` consecutive missing occurrences rejects.
4. A missing set with `|M| = N + 1` rejects.
5. A missing first or last schedule occurrence rejects.
6. `N < 1`, a non-integer `N`, an empty missing set, or a missing tick not in
   the schedule each reject.
7. Any gap evaluating to UNCERTAIN or REJECTED rejects the whole proposal; no
   identity, no policy Artifact, and no evidence Artifact survives.
8. Every recorded gap candidate reproduces the formal R0 inference exactly from
   its recorded observation Artifact; a tampered candidate, inference ID, or
   geometry Artifact ID rejects.
9. Attaching a second gap policy, or a different gap policy, to the same
   identity rejects.
10. Compensation succeeds with spans covering exactly the planned observation
    pair set; the compensated output interval tick sets equal the planned
    observation pair set and touch no missing tick; running the recovery twice
    produces byte-identical Artifacts.
11. A Camera chain missing any schedule tick, or a Camera chain whose tick set
    differs from the schedule, rejects before any span is built.
12. No observation, binding, keyframe, or lineage exists at any missing tick.
13. The rendered missing-tick pose is runtime interpolation only.
14. Authored Group Tracks have keyframes only at observed ticks; Camera Tracks
    still have keyframes at every schedule tick from the full consensus.
15. The S10D suite (`tests/test_sparse_observation_recovery.py`) passes
    unchanged, and v0.1 policy media is rejected by the R2 reader and vice
    versa.

Explicitly unsupported, as in S10D: unbounded or discovered gaps, automatic
visibility detection, automatic association, deformation, perspective, noise
recovery, and relabeling an arbitrary long jump as a gap. Final freeze approval
remains a separate acceptance decision.
