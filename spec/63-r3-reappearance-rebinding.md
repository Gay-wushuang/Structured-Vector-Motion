# Reappearance Rebinding v0.1

Status: normative evidence-only matching plus explicit forward rebinding. It
consumes accepted R0 correspondence evidence that bridges a tracking gap and one
or more existing Temporal Identities, emits abstaining rebinding candidates, and
lets an explicit user selection extend exactly one identity atomically.

Rebinding never creates an identity, a Track, a Keyframe, or a Camera value. It
extends an existing identity's observed tick set forward and records why.

Governing precedent: `spec/28` (candidate inference abstains and grants no
authority), `spec/29` (only explicit selection promotes), `spec/36` (R1 is the
sole creator of Temporal Identities), and `spec/55` / `spec/61` (missing is not
an observation). Reappearance is the tracking analogue: evidence may suggest
continuity; only an explicit decision may extend identity.

## Status and boundary

Matching acceptance SHALL append one immutable DERIVED evidence Artifact to
`references` and SHALL NOT change `temporal_identities`, `animation`, `groups`,
`entities`, or `camera`. A Document that accepted matching evidence SHALL be
section-for-section identical to its base except `references`.

Rebinding acceptance SHALL extend exactly one existing identity's `bindings`
and SHALL NOT create or delete identities. Creating an identity from a new
appearance remains `spec/36` R1 authority.

Rebinding SHALL NOT interpolate, extrapolate, re-fit, re-run R0, or invent
geometry at any unobserved tick.

## Identity

Matching policy identity: `svm-reappearance-rebinding@0.1`.

Matching schema: `svm-reappearance-rebinding-0.1`.

Matching media:
`application/vnd.svm.reappearance-rebinding+json;version=0.1`.

Explicit rebinding authoring identity: `svm-reappearance-rebinding-authoring@0.1`.

The evidence Artifact records:

- the source Revision ID;
- the explicit ordered `temporal_identity_ids` that were considered;
- the reappearance `new_ticks`;
- the exact ordered R0 `bridge_artifact_ids` chain;
- one candidate per considered identity.

`candidate_id` is the canonical hash of the candidate content: identity ID,
identity's last observed tick, the new tick set, the bridge Artifact IDs, and the
exact `(source_observation_id, target_observation_id)` pairs the bridge proves.
State is deliberately excluded from this hash input; see INV-R3-002.

## Inputs and closed world

Matching requires all of:

- `temporal_identity_ids`: non-empty, unique, ordered list of existing identity
  IDs; candidate inference does not scan unlisted identities, but acceptance-time
  uniqueness checks still cover every Document binding;
- `new_ticks`: non-empty, strictly increasing, unique list of positive integers,
  all strictly greater than the target identity's last observed tick;
- `bridges`: an object mapping every considered identity ID to its own ordered,
  contiguous chain of accepted R0 Artifacts running from that identity's last
  observed tick through every entry of `new_ticks`.

An empty option set, a missing option, an unknown identity, an unlisted bridge
key, a listed identity without a chain, or a chain that is not contiguous
rejects before any Artifact is produced.

## Candidate states

Each considered identity receives exactly one state:

- `SUPPORTED_REBIND` — every bridge in that identity's own chain is a
  `SUPPORTED` R0 candidate whose endpoint observations are exactly the ticks
  being connected, and no other considered identity's chain targets the same
  observation at a shared new tick.
- `AMBIGUOUS` — the identity's own chain is fully supported, but at least one
  other considered identity's supported chain targets the same observation at a
  shared new tick. Two objects may legitimately reappear at once; ambiguity is
  one reappearing observation claimed twice, not two identities supported
  independently.
- `UNSUPPORTED` — the identity fails at least one bridge condition in its own
  chain.

When every considered identity is `UNSUPPORTED`, the Artifact MAY additionally
record the advisory label `NOT_CONTINUOUS`. That label states only "no listed
identity is continuous with this appearance". It grants no authority to create a
new identity; that remains R1.

Ambiguity SHALL never be resolved by score ordering, area, or any implicit
tie-break. `AMBIGUOUS` is a terminal evidence state.

## Explicit rebinding

Rebinding requires one accepted matching Artifact and one explicitly selected
`candidate_id` whose state is `SUPPORTED_REBIND`. Selecting `AMBIGUOUS`,
`UNSUPPORTED`, or a stale candidate rejects.

The recorded Change SHALL, in one atomic Transaction:

- verify the selected identity equals its captured baseline;
- verify the selected identity's supplied R0 chain still reproduces exactly;
- verify every new binding tick is absent from the identity and greater than its
  previous last observed tick (forward-only);
- verify each new `(tick, observation_id)` pair is exactly the bridge's target
  pair;
- append the new bindings in tick order without touching earlier bindings;
- leave `stable_identity_id` unchanged.

Rebinding SHALL NOT rewrite, reorder, or reassign any existing binding. Earlier
observations never lose their identity, and observation IDs SHALL remain unique
occurrence identifiers in three places:

- every `(tick, observation_id)` tuple in the full set of `temporal_identities[*].bindings`;
- every `(source_observation_id, target_observation_id)` pair recorded in a
  reappearance bridge chain;
- the candidate content `(source_observation_id, target_observation_id)` pairs
  inside the matching evidence Artifact.

An observation ID SHALL NOT appear bound at two different ticks across any
identity, SHALL NOT appear in both a bridge source and a bridge target at
different ticks in the same evidence Artifact, and SHALL NOT be reassigned to a
different identity by any rebinding Change. This triple-site uniqueness follows
directly from the occurrence identity contract in `spec/53` (the observation ID
embeds tick + shape_id + policy, so two different ticks already produce
different IDs); R3 re-enforces the contract in every section it records.

## Invariants and red lines

- **INV-REF-001 / INV-REF-002** — matching and rebinding consume only
  content-addressed accepted Artifacts; lineage stays as Artifact IDs.
- **INV-PROP-001 / INV-PROP-002** — matching reaches the Document only as a
  Proposal on one base Revision; rebinding re-verifies identity baseline and base
  staleness inside the Transaction.
- **INV-TXN-001** — matching is one Change; rebinding is one atomic Transaction.

### New acceptance invariants

**INV-R3-001 — Acceptance verifies lineage.** Matching evidence acceptance SHALL
recompute every candidate from the accepted R0 bridge Artifacts and the current
Document's temporal identities exactly as the evidence Artifact records. Any
candidate content, R0 chain, endpoint observation pair, or source Revision that
does not reproduce atomically rejects; no partial append to `references` or any
other Document section remains. This re-verification SHALL be performed by the
registered matching Change; a generic append (or any unspecified "copy to
references" operation) is insufficient and MUST fail closed even on otherwise
valid media.

**INV-R3-002 — Candidate state is derived, never authoritative.** `candidate_id`
is the canonical hash of candidate content only (identity ID, last observed
tick, `new_ticks`, bridge Artifact IDs, and `(source_observation_id,
target_observation_id)` pairs). State is NOT part of the input to `candidate_id`.
State (`SUPPORTED_REBIND` / `AMBIGUOUS` / `UNSUPPORTED`) is derived solely from
that content at compute time and at every subsequent verification:

- At evidence acceptance, state is recomputed from all considered identities'
  bridge chains and the current Document bindings, including cross-identity
  target-observation collisions (the AMBIGUOUS condition).
- At rebinding time, state is recomputed identically from the still-current
  R0 Artifacts and temporal identities. The recorded state in the evidence
  Artifact is a cache only — a mismatch between recomputed and recorded state
  MUST reject atomically. No state field may be copied verbatim from the
  evidence Artifact into the rebinding decision path.

Red lines:

1. **Evidence is not authorization.** Matching never extends an identity.
2. **Missing is not an observation.** Ticks absent from the bridge chain SHALL
   NOT receive bindings, geometry, lineage, Keyframes, or Tracks.
3. **Ambiguity is terminal.** No implicit tie-break, no "best match wins".
4. **History is immutable.** Rebinding only appends forward; earlier bindings
   are byte-identical before and after.
5. **No re-identification.** Rebinding may not move an existing observation from
   one identity to another; that is identity merge, which is out of scope.

Additionally forbidden: a parallel "continuity score" field in the Document;
rebinding driven by similarity thresholds that are not explicitly recorded;
silently skipping an unsupported bridge in the middle of the chain.

## Frozen list

This spec does not change:

- R0 correspondence, S0 translation, S4 similarity mathematics and thresholds;
- R1 identity creation and its registered Change;
- R2 multi-gap policy semantics (`spec/61`);
- keyframe candidate inference and promotion (`spec/62`);
- MotionEvaluator sampling, interpolation, and Track/Keyframe schema;
- Camera consensus and Camera Track authoring;
- ArtifactStore, content addressing, and Revision semantics;
- the occurrence identity contract of `spec/53` (observation ID embeds tick +
  shape_id + policy identity; R3 only re-enforces it in additional record sites).

This spec **does** introduce two registered Changes — matching acceptance with
full lineage recomputation and rebinding with state recomputation — both
explicitly authorized under `svm-reappearance-rebinding-authoring@0.1`. The new
INV-R3-001/002 invariants and criterion 16/17/18 verifications are enforcement
on those Changes, not an expansion of R3's authority. No registered Change
already frozen before this spec is modified or overridden.

Any change to the frozen items above requires its own versioned slice and
specification.

## Executable acceptance criteria

The following are normative and each SHALL map to at least one executable
assertion. Proposed fixture: an identity observed at ticks `0` and `24`, then
absent at `36` and `48`, then observed again at `60` and `84`; that identity's
bridge chain is the R0 Artifacts for `(24, 60)` and `(60, 84)`. The ambiguity
fixture adds a second identity whose chain targets the same tick-`60`
observation.

1. Matching emits exactly one DERIVED Artifact whose media type is the matching
   media type; candidate IDs are unique; two independent runs produce the same
   Artifact ID.
2. Accepting matching evidence SHALL first recompute every candidate from the
   accepted R0 bridge Artifacts and the current Document's temporal identities,
   comparing the recomputed candidate content (identity ID, last observed tick,
   `new_ticks`, bridge Artifact IDs, and `(source_observation_id,
   target_observation_id)` pairs) against the recorded Artifact. Any mismatch
   rejects atomically with no partial `references` write (INV-R3-001). On success,
   acceptance appends only the Artifact to `references`; every other Document
   section is unchanged, including `temporal_identities` and `animation.content`.
3. A continuous reappearance produces `SUPPORTED_REBIND` for the single
   considered identity, with `new_ticks` equal to `[60, 84]`.
4. Two considered identities whose supported chains target the same reappearance
   observation produce `AMBIGUOUS` for both; explicit rebinding of either
   candidate rejects and leaves the head, Revision count, and identity set
   unchanged. Two identities whose chains target distinct reappearance
   observations are both `SUPPORTED_REBIND` and rebind independently.

   Note on **globally-unique observation IDs**: an implementation may additionally
   enforce that every observation ID appears at most once across the whole
   Document. That check is encouraged as a defensive line (see criterion 16),
   but it does **NOT substitute** for the AMBIGUOUS rule above. Two identities
   whose supported chains target the same reappearance observation remain
   `AMBIGUOUS` regardless of whether cross-tick observation-ID reuse is also
   blocked. AMBIGUOUS answers "one reappearance, which identity continues?";
   global uniqueness answers "one occurrence, which tick?" — distinct questions.
5. A permanently unsupported bridge produces `UNSUPPORTED` for every considered
   identity and an advisory `NOT_CONTINUOUS` label; no identity may be extended.
6. Explicit rebinding of the `SUPPORTED_REBIND` candidate extends the identity to
   `[0, 24, 60, 84]` in one Revision, leaves `stable_identity_id` unchanged, and
   keeps ticks `36` and `48` absent from every binding.
7. A per-identity bridge chain with a missing internal link (e.g. only `(24, 60)` supplied for
   `new_ticks = [60, 84]`) rejects before any Artifact or Revision is produced.
8. A `new_ticks` entry not strictly greater than the identity's last observed
   tick rejects; backward or prepend rebinding is not expressible.
9. An observation ID already bound to another identity rejects at inference, and
   a rebinding Change carrying it rejects at apply time.
10. A duplicate binding tick, or a forged `(tick, observation_id)` pair that the
    bridge does not prove, rejects atomically.
11. Matching evidence built on a stale identity baseline rejects at acceptance
    with `does not match head`; head, identities, and Revision count are
    unchanged.
12. A tampered rebinding Change that bypasses the exact accepted matching
    Artifact is rejected by verification; no partial mutation remains.
13. Rebinding produces no observation, binding, lineage, Keyframe, or Track at
    any missing tick; `animation.content` is byte-identical before and after.
14. Rebinding earlier bindings remain byte-identical; the Transaction appends
    only, and `temporal_identities` ordering is stable.
15. The S10D suite (`spec/55`), R2 suite (`spec/61`), and keyframe candidate
    suite (`spec/62`) pass unchanged; the R3 reader rejects the R2 policy media
    and the R2 reader rejects the R3 matching media.
16. Observation ID uniqueness is enforced in three sites:
    (a) no `(tick, observation_id)` pair appears more than once across all
        `temporal_identities[*].bindings`, including identities not listed in
        `temporal_identity_ids`;
    (b) no bridge chain in any evidence Artifact pairs the same `target_observation_id`
        with two different tick positions, and no source observation ID appears
        as a target observation ID at a different tick within the same chain;
    (c) every candidate content pair in the evidence Artifact is drawn from the
        bridge chain exactly, with no recycled IDs inserted. Any cross-identity
        migration or cross-tick reuse of an observation ID rejects at inference,
        acceptance, and apply time.
17. Matching evidence acceptance (INV-R3-001) recomputes every candidate from the
    accepted R0 Artifacts and current Document temporal identities. Evidence
    whose candidate content, R0 chain, endpoint observation pair, or source
    Revision does not reproduce exactly rejects atomically with no partial
    state written; any Change capable of appending references — including generic
    append and scene-fragment replacement Changes — MUST fail closed for the R3
    matching media unless it performs this verification. Only the registered
    matching Change may carry that media into `references`.
18. State recomputation at acceptance and rebinding (INV-R3-002).
    (a) `candidate_id` input excludes state; a forged candidate_id constructed
        from (content + state) does not match the canonical hash and rejects.
    (b) State is recomputed at evidence acceptance from all considered
        identities' bridge chains and current Document bindings, including
        cross-identity target-observation collisions.
    (c) State is recomputed identically at rebinding time from the still-current
        R0 Artifacts and temporal identities. A mismatch between recomputed
        and recorded state rejects atomically with no identity extension.

## Explicitly unsupported in v0.1

Backward or prepend rebinding, identity merge of two existing identities,
identity split, automatic identity creation from `NOT_CONTINUOUS`, multi-object
permutation recovery, similarity-based continuous scoring, and any use of
interpolated poses as reappearance evidence. Final freeze approval of this slice
remains a separate acceptance decision.
