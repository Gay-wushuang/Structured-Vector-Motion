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

## Inputs and closed world

Matching requires all of:

- `temporal_identity_ids`: non-empty, unique, ordered list of existing identity
  IDs; no global scan of unlisted identities occurs;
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
observations never lose their identity, and observation IDs never migrate
between identities.

## Invariants and red lines

- **INV-REF-001 / INV-REF-002** — matching and rebinding consume only
  content-addressed accepted Artifacts; lineage stays as Artifact IDs.
- **INV-PROP-001 / INV-PROP-002** — matching reaches the Document only as a
  Proposal on one base Revision; rebinding re-verifies identity baseline and base
  staleness inside the Transaction.
- **INV-TXN-001** — matching is one Change; rebinding is one atomic Transaction.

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
- ArtifactStore, content addressing, and Revision semantics.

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
2. Accepting matching evidence appends only that Artifact to `references`; every
   other Document section is unchanged, including `temporal_identities` and
   `animation.content`.
3. A continuous reappearance produces `SUPPORTED_REBIND` for the single
   considered identity, with `new_ticks` equal to `[60, 84]`.
4. Two considered identities whose supported chains target the same reappearance
   observation produce `AMBIGUOUS` for both; explicit rebinding of either
   candidate rejects and leaves the head, Revision count, and identity set
   unchanged. Two identities whose chains target distinct reappearance
   observations are both `SUPPORTED_REBIND` and rebind independently.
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

## Explicitly unsupported in v0.1

Backward or prepend rebinding, identity merge of two existing identities,
identity split, automatic identity creation from `NOT_CONTINUOUS`, multi-object
permutation recovery, similarity-based continuous scoring, and any use of
interpolated poses as reappearance evidence. Final freeze approval of this slice
remains a separate acceptance decision.
