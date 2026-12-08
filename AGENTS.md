# AGENTS.md

This file defines repository-level instructions for contributors and coding
agents working on Structured Vector Motion (SVM).

## Project purpose

Structured Vector Motion (SVM) is a visual media engineering program. Its Core
is a deterministic, non-destructive 2D construction computation model. Its
primary artifact is a computable construction program. SVG, evaluated scenes,
and sampled frames are derived outputs. Editor state is separate.

The Core v0.1 objective is to prove this loop:

```text
Document
-> validate
-> evaluate
-> immutable content-addressed outputs
-> mutate an upstream parameter
-> invalidate only transitive dependants
-> lazy reevaluate
-> preserve entity identity
```

Do not expand the project into a general vector editor before this core loop,
transactions, revisions, and structural identity changes are well specified and
tested.

## Sources of truth

Read these files before changing core behavior:

1. `spec/01-invariants.md` — normative requirements.
2. `spec/00-svm-core-model.md` — architectural model and boundaries.
3. `spec/05-system-boundaries.md` — system roles and prohibited coupling.
4. `spec/06-operation-registry.md` — Operation semantic signatures and dispatch.
5. `spec/07-minimal-cli.md` — reference CLI contract.
6. `spec/08-svg-renderer.md` — Evaluated Scene and SVG rendering contract.
7. `spec/09-policy-enforcement.md` — supported Proposal policy subset.
8. `spec/10-svg-import-adapter.md` — deterministic external Adapter contract.
9. `spec/11-geometry-backend.md` — deterministic Geometry Backend contract.
10. `spec/12-path-to-planar-geometry.md` — PathToPolygon normative contract.
11. `spec/13-bitmap-trace-adapter.md` — deterministic bitmap tracing boundary.
12. `spec/14-structured-trace-components.md` — deterministic component decomposition.
13. `spec/15-entity-reconciliation.md` — previewable re-trace identity matching.
14. `spec/16-opencv-artifact-analysis.md` — deterministic raster analysis evidence.
15. `spec/17-component-promotion.md` — explicit evidence-to-Entity promotion.
16. `spec/18-structural-relations.md` — orthogonal evidence-backed relations.
17. `spec/19-layerpeeler-output-adapter.md` — snapshotted research-output boundary.
18. `spec/20-layerd-output-adapter.md` — raster layer evidence research boundary.
19. `spec/21-motion-semantics.md` — deterministic content-animation semantics.
20. `spec/22-motion-revisions.md` — persistent Keyframe editing and revision transition.
21. `spec/23-anchored-regeneration.md` — scoped Proposal branching from protected anchors.
22. `spec/24-motion-authoring.md` — persistent Track and Keyframe creation.
23. `spec/25-editor-anchored-regeneration.md` — real Editor branching interaction.
24. `spec/25-proposal-generator-boundary.md` — replaceable Proposal Provider boundary.
25. `spec/26-pop-output-adapter.md` — snapshotted POP token-output boundary.
26. `spec/27-pop-structure-reconciliation.md` — POP geometric topmost coverage evidence boundary.
27. `spec/28-conservative-group-candidates.md` — abstaining evidence-only group inference.
28. `spec/29-explicit-group-promotion.md` — stale-safe explicit Group promotion.
29. `spec/30-group-transform.md` — evaluation-time Group Transform composition.
30. `spec/31-group-transform-motion.md` — Group Transform Track authoring and sampling.
31. `spec/32-easing-interpolation.md` — deterministic smoothstep interpolation.
32. `spec/33-style-opacity-motion.md` — numeric opacity and discrete fill Tracks.
33. `spec/34-camera-motion.md` — outer Camera transform and Camera Tracks.
34. `spec/35-temporal-correspondence.md` — abstaining cross-frame primitive evidence.
35. `spec/36-temporal-identity-promotion.md` — explicit stable observation identity binding.
36. `spec/37-observed-translation-motion.md` — verified observation-only translation evidence.
37. `spec/38-explicit-motion-target-binding.md` — explicit Temporal Identity to Group binding.
38. `spec/39-verified-observed-translation-tracks.md` — explicit evidence-to-Track authoring.
39. `spec/40-observed-translation-track-reauthoring.md` — explicit owned Track replacement.
40. `spec/41-geometry-aware-similarity-motion.md` — conservative rotation/scale evidence.
41. `spec/42-pop-geometry-observations.md` — real POP geometry observation producer.
42. `spec/43-verified-observed-scale-tracks.md` — verified similarity scale authoring.
43. `spec/44-observed-scale-track-reauthoring.md` — explicit owned scale Track replacement.
44. `examples/001-head-basic.svm.json` — current example Document.
45. `tests/test_golden_a.py` — executable expectations.

If code and an invariant disagree, preserve the invariant or explicitly update
the specification and tests in the same change. Do not silently reinterpret an
invariant in implementation code.

## Architectural boundaries

Keep these layers separate:

```text
SVM Project
|- Document          portable artistic intent
|- Revision Store    transactions, proposals, branches
|- Runtime State     evaluation state, cache, materialized values
`- Editor State      selection, viewport, panels, temporary tools
```

Only `Document` is part of the v0.1 interchange contract. Runtime and editor
state must not define document meaning and must be safe to discard.

Do not collapse these concepts:

- Document is not the entire project state.
- Edit Log is not the Construction Program.
- Revision Graph is not Undo/Redo.
- Operation DAG order is not presentation time.
- Entity ID is not geometry identity.
- Output Slot ID is not Immutable Value ID.
- Constraint, Evaluation Policy, and Edit Permission are distinct systems.
- Semantic hierarchy, render order, and refinement stage are orthogonal.
- Construction animation and content animation are distinct.
- Artifact is external evidence; Immutable Value is an accepted evaluation
  result.
- Adapter proposes Document changes; Backend executes accepted definitions.
- Animation is a Document definition; Frame is a sampled render result.
- Numeric storage does not imply animatability in Motion v0.2; targets must be
  declared explicitly by the active Operation Definition. Motion v0.1 retains
  its recorded legacy numeric-target rule for compatibility.

## Core invariants for implementation

- Operation evaluation must be pure and must not mutate input values.
- Equivalent recorded inputs and semantics must produce equivalent outputs.
- A quality-sensitive operation must include requested quality in its evaluation
  key. PREVIEW output must not satisfy a FINAL request.
- Record randomness, quality, engine/semantics version, and external artifacts
  whenever they can affect a result.
- Accepted external resources must be content-addressed. A path or URI is only a
  locator.
- Entity identity must survive geometry, style, render-order, and evaluation
  changes.
- Structural operations that create semantic objects must allocate new Entity
  IDs. Never silently reuse an existing ID for a split result.
- Operation IDs and Output Slot IDs remain stable across reevaluation.
- Immutable Value IDs are canonical content hashes.
- Invalidating one operation must affect only that operation and its transitive
  dependants.
- A stale previous result may be displayed but must never be represented as
  current or used for final export.
- User-visible multi-record intent must eventually commit as one atomic
  transaction.
- External optimizers and AI adapters produce Proposals; they do not directly
  mutate an accepted Document.
- Proposal Change execution is closed-world: only exact Core-registered Change
  primitives may cross the acceptance boundary. `RevisionStore.commit()` is a
  trusted internal mechanism, never an Adapter acceptance API.

## Evaluation model

The current runtime states are:

```text
UNEVALUATED
CLEAN
DIRTY
EVALUATING
FAILED
BLOCKED
```

A dirty node may retain a stale last-successful value. Treat stale result
availability separately from the requirement to reevaluate.

Supported quality levels are:

```text
INTERACTIVE
PREVIEW
FINAL
```

Evaluation should be lazy. Interactive editing must not require eager full-graph
or final-quality recomputation.

## Development workflow

Use the standard library unless a dependency provides clear value required by a
current milestone. Do not add PySide6, diffvg, AI models, video tooling, or
research repositories to prove a core-model behavior.

For every core semantic change:

1. Identify the governing invariant.
2. Add or update a minimal example Document.
3. Add a focused executable test.
4. Implement the smallest behavior that satisfies it.
5. Run the full test suite.
6. Update the specification when public semantics changed.

Prefer small vertical slices over broad scaffolding. Keep the reference
evaluator readable and intentionally small; it exists to expose specification
problems, not to become a production renderer prematurely.

## Commands

Run all tests from the repository root:

```powershell
python -m unittest discover -s tests -v
```

Run formatting, lint, and type checks before completing a code change:

```powershell
python -m ruff format --check .
python -m ruff check .
python -m pyright
```

Install declared development tooling with:

```powershell
python -m pip install -e ".[dev,geometry,svg,trace,analysis]"
```

Do not weaken Ruff or Pyright configuration to hide a local error. Narrow types
or correct the implementation. Pyright checks the production `svm` package;
tests are behavior-checked by the full unittest suite.

Compile-check Python sources when appropriate:

```powershell
python -m compileall -q svm tests
```

Generated `__pycache__` and `*.pyc` files are ignored and must not be committed.

## Code conventions

- Target the Python version already available in the workspace; currently the
  code is compatible with Python 3.12.
- Use type hints for public functions and core data structures.
- Prefer dataclasses and enums for explicit runtime concepts.
- Keep serialized names stable and human-readable.
- Canonicalize serialized content before hashing it.
- Avoid global mutable evaluator state.
- Raise explicit document/validation errors instead of relying on assertions for
  user-provided data.
- Keep operation implementations deterministic and isolated.
- Do not bind core entities to UI framework objects.
- Do not introduce filesystem, network, clock, or UI reads inside operation
  evaluation.

## Testing requirements

Tests must verify externally meaningful semantics, not implementation details.
At minimum, preserve Golden Test A:

- changing `op:head_base.rx` dirties only the head-dependent chain;
- the independent shield remains clean and retains its Value ID;
- a stale head result remains available until reevaluation;
- reevaluation produces a new head Value ID;
- the Head Entity ID remains unchanged;
- repeated equivalent evaluation produces the same content hash.

Golden Test B is implemented and must remain preserved:

```text
SplitEntity(Head) -> Head parent + new Face + new Hair
```

It exercises structural identity, atomic transactions, revisions, render stack
changes, bindings, undo, and loading the old revision. Do not regress
`SplitEntity` into an in-place geometry mutation.

## Program scope and priorities

The program has three independently developed domains.

- A, Visual Structure Reconstruction, owns single-frame masks, geometry,
  layer candidates, and editable structure. A defines and validates its own
  Demo, Ground Truth, and acceptance criteria for visual reconstruction.
- B, Temporal Motion, owns cross-frame identity and motion.
- C, Video Restoration, owns authorized pixel repair and derived media output.

B and C can develop and validate their own deliverables with their own
fixtures in parallel with A. The strict A → B → C sequence applies
only during cross-domain integration. Validate A's handoff to B before
validating B's handoff to C. The historical 5–10 second authored Ground
Truth Demo remains a Motion reference.

`docs/program/SVM_PROGRAM_ROADMAP.md` is a draft. Use it for program priorities
and stage gates only after explicit approval by the planning lead. Until then,
continue to follow the existing frozen specifications and acceptance gates.
Cross-domain sequencing does not replace independent domain acceptance.

## Existing Core roadmap

This section records the v0.1 development sequence. Until the program roadmap
is approved, use the existing Core priorities unless the user explicitly
changes them.

Completed baseline:

1. `02-document-format-v0.1.md`.
2. `schema/svm-document-v0.1.schema.json`.
3. Transaction and Revision Store minimum model.
4. `SplitEntity` semantics and Golden Test B.
5. Adapter/Proposal boundary and optimistic acceptance.

Next milestones:

1. Extend Style beyond flat fill/stroke only when a concrete rendering use case
   requires it.
2. Add geometry-aware constraints such as bounds preservation through explicit
   evaluated semantics.
3. Introduce the first deterministic external Adapter without allowing its data
   model into Core. SVG Import now proves this boundary; future Adapters must
   follow the same Artifact/Proposal/Transaction pattern.
4. Introduce the first deterministic capability Backend. Shapely-backed planar
   Boolean geometry now proves accepted Operation execution without Proposal or
   Revision coupling.
5. Implement Path-to-planar conversion only through explicit `PathToPolygon`.
   Golden D now covers Bézier flattening, canonical polygon output, Boolean
   topology, tolerance invalidation, and final SVG. Future path work must retain
   its explicit Document parameters and fail-closed subset.
6. Bitmap Trace Adapter and Golden E now prove PNG Artifact -> Proposal ->
   CreatePath -> PathToPolygon -> canonical polygon_set -> stable SVG. Keep
   third-party tracing engines optional and outside Core.
7. Structured Trace Components and Golden F now split disconnected filled
   components into independent Entities while retaining nested hole contours in
   their owning Entity. Do not confuse this topology with semantic recognition.
8. Trace Entity Reconciliation and Golden G now preview and atomically apply
   unchanged, changed, added, and removed components while preserving matched
   Entity and Operation identity. The v0.2 matcher exposes IoU, centroid, area,
   contour, and composite scores; matching remains explicit and conservative.
9. OpenCV Artifact Analysis and Golden H now accept only 8-bit opaque grayscale
   PNGs and produce provenance-free content-addressed binary masks, canonical
   component statistics/digests, and structural candidates without creating
   Entities. Promotion remains a separate explicit Proposal stage.
10. Component Promotion and Golden I consume only accepted component-analysis
    v0.2 evidence and explicitly create neutral, non-rendered Region Entities.
    They must never reopen the PNG, rerun OpenCV, or imply semantic recognition.
11. Structural Relations and Golden J materialize canonical `derived-from` and
    immediate `bounds-contains` edges without changing Entity hierarchy, Render
    Stack order, construction, or animation. Document Format v0.1 remains an
    explicitly unfrozen development draft until the first public format freeze.
12. LayerPeeler Output Adapter and Golden K consume only immutable, manifest-bound
    research output Artifacts and normalize supported layer SVGs through existing
    Entity, Operation, Style, and Render Stack semantics. Core never invokes or
    depends on the research model.
13. LayerD Output Adapter and Golden L consume a distinct raster-layer evidence
    shape through the same Change authority boundary without modifying
    ProposalAcceptor. Layer order and classification remain evidence; accepted
    Entities are neutral and non-rendered.
14. Motion Semantics and Golden M define integer Timebase, numeric Operation
    parameter Tracks, stable Keyframes, linear sampling, temporal invalidation,
    cross-time static cache reuse, and deterministic SVG Frames.
15. Motion × Revision and Golden N persist Keyframe values through a registered
    Change and atomic Revision, retain only unaffected Frame cache entries, keep
    old snapshots evaluable, and restore exact sampled content through Undo.
16. Anchored Regeneration and Golden O derive exact Proposal impact from the
    closed-world Change Authority Registry, enforce protection and exact scope,
    and accept multiple candidates as sibling children of one immutable base
    Revision. Proposal generators remain outside acceptance authority.
17. Motion Authoring and Editor Vertical Slice 03 create a numeric linear Track
    and its required initial Keyframe atomically, then add further Keyframes as
    explicit accepted Revisions. Empty Tracks never enter a Document.
18. Editor Vertical Slice 04 projects Golden O into the durable Editor Shell:
    deterministic pending Proposals preview without Revision mutation and
    accepted candidates become real sibling Revisions from one immutable base.
19. POP Output Adapter and Golden P consume an immutable operation-prefix and
    raw nine-token continuation, preserve versioned token decoding and native
    half-alpha rendering semantics, and accept one editable primitive scene as
    one atomic Revision. POP remains an optional external generator.
20. POP Structure Reconciliation and Golden Q derive deterministic normal/X-Ray
    renders, full/topmost masks, and geometric topmost coverage evidence from
    the exact accepted Golden P scene. Acceptance attaches evidence only; it
    does not infer hierarchy, grouping, labels, or change Render Stack order.
21. Conservative Group Candidate Inference consumes frozen Q v0 evidence and
    emits explainable `SUPPORTED`, `UNCERTAIN`, or `REJECTED` hypotheses. Its
    acceptance remains evidence-only; Group Promotion is a later milestone.
22. Explicit Group Promotion and Golden Q v2 promote only user-selected,
    non-stale `SUPPORTED` candidates into persistent unlabeled Group Definitions.
    Group Transform remains a separate Golden Q v3 milestone.
23. Group Transform and Golden Q v3 compose translate, rotate, and uniform scale
    around a fixed origin at evaluation time without rewriting member state.
24. The Group Transform Motion Authoring Slice animates only translate x/y,
    rotation, and uniform scale through explicit Tracks while origin stays static.
    At that stage, the 5–10 second authored Ground Truth Demo was the next
    Motion milestone.
25. Easing v0 adds one versioned deterministic smoothstep `ease-in-out` curve
    after Demo 001 identified linear velocity changes as the first quality limit.
26. Style / Opacity Motion v0 adds numeric Entity opacity and discrete held fill
    Tracks as the final small authoring-quality slice before Demo 002.
27. Temporal Correspondence Evidence v0.1 consumes two frozen primitive
    observation frames and attaches abstaining cross-frame matching evidence.
    Acceptance does not create persistent Entities or Tracks and does not
    propagate edits; those remain explicit later promotion and recovery slices.
28. Explicit Temporal Identity Promotion and Golden R1 promote only selected
    `SUPPORTED` R0 evidence into stable observation bindings. Conflicting
    identities fail atomically; motion Tracks and user overrides remain later
    slices.
29. Golden S0 derives verified translation intervals from exact R0 displacement
    and R1 provenance while remaining evidence-only. Motion target binding is a
    later Golden S1 milestone.
30. Golden S1 explicitly binds one stable Temporal Identity to one existing
    transformable Group without creating Tracks or Keyframes.
31. Golden S2 explicitly authors linear Group translate.x/y Tracks from verified
    S0 evidence through an accepted S1 binding.
32. Golden S3 explicitly re-authors only trusted S2/S3 observed-translation
    Track pairs through previewed, stale-safe, atomic replacement.
33. Golden S4 derives conservative rotation and uniform-scale observations from
    frozen ordered landmark geometry without creating Tracks or changing Groups.
34. Golden S4.1 deterministically derives ordered landmarks and visual symmetry
    from exact frozen POP rectangle/ellipse geometry without using AABB corners.
35. Golden S5A explicitly authors one linear Group scale Track from independently
    supported S4 scale evidence and an explicit Motion Target Binding.
36. Golden S5B explicitly replaces only a trusted observed-scale Track from new
    accepted S4 scale evidence while preserving one Group scale target.

UI, automatic vectorization, diffvg optimization, AI adapters, and video support
come after the core computation and revision models are proven.

## Scope discipline

When a requested feature conflicts with the current model, surface the conflict
and update the specification deliberately. Do not hide architectural exceptions
behind adapters or convenience fields.

Avoid speculative abstractions. Add an operation, field, state, or subsystem only
when a documented use case or executable test requires it.
