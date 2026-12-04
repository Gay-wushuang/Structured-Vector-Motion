# AGENTS.md 更新提案

SVM-DOC-002 · 策划验收草案 · 基点 `aae591d3b67c8dd8452e7305398a52b5e9a4d400`。本页的 Diff 供项目负责人审议，对仓库实际 [AGENTS.md](../../AGENTS.md) 无执行效力。

## 建议改动

| 条目 | 建议 |
| --- | --- |
| Project Purpose 与 A/B/C | 写入多领域范围、交付和归属，保留可计算构造、惰性求值及身份不变的核心循环。保留编辑与媒体流程受系统边界约束的要求。 |
| 路线与优先级 | [项目路线](SVM_PROGRAM_ROADMAP.md)获批后成为优先级来源；旧 Near-term Roadmap 整段保留并标记为历史，5–10 秒作者 Demo 归于历史 Motion 里程碑。 |
| Core 与授权 | 原 Core Invariants、Artifact / Proposal / Revision 边界、架构和求值模型逐字保留。 |
| 测试与编码 | Commands、Code conventions、Testing requirements、Golden A/B 和 Scope discipline 逐字保留。 |
| Schema | 保留格式草案政策，显式补录 schema、spec、fixtures、tests 原子更新与兼容边界。依据 [README](../../README.md)、[格式](../../spec/02-document-format-v0.1.md)和[当前 Schema](../../schema/svm-document-v0.1.schema.json)。 |

策划同时审议新路线与此差异，确认后在独立变更中应用，并在[决策日志](SVM_DECISION_LOG.md)登记。以下为可核对的统一差异。

````diff
diff --git a/AGENTS.md b/AGENTS.md
--- a/AGENTS.md
+++ b/AGENTS.md
@@ -5,11 +5,23 @@
 
 ## Project purpose
 
-SVM is a deterministic, non-destructive 2D construction computation model.
-Its primary artifact is a computable construction program, not an SVG, scene
-graph, editor UI, or animation timeline.
-
-The v0.1 objective is to prove this loop:
+Structured Vector Motion (SVM) is a visual media engineering program built
+around a deterministic, non-destructive 2D construction computation model.
+The Core primarily records a computable construction program. SVG, evaluated
+scenes, sampled frames, and external media are separate outputs or evidence.
+
+The program has three independently developed and testable domains:
+
+- A, Visual Structure Reconstruction, owns single-frame masks, geometry,
+  layer candidates, and editable structure.
+- B, Temporal Motion, owns cross-frame identity, correspondence, motion
+  evidence, Track and Keyframe candidates, and tracking failure intervals.
+- C, Video Restoration, owns authorized pixel repair, rendering, and media
+  export. Restoration outputs are separate from immutable source media.
+
+See `docs/program/SVM_PROGRAM_CHARTER.md` for scope and
+`docs/program/CROSS_DOMAIN_INTERFACE_CONTRACT.md` for shared data ownership
+and integration boundaries. The v0.1 Core reference loop remains:
 
 ```text
 Document
@@ -25,6 +37,8 @@
 Do not expand the project into a general vector editor before this core loop,
 transactions, revisions, and structural identity changes are well specified and
 tested.
+Place media and editor workflows at the relevant system boundary and use
+explicit, registered acceptance for Document changes.
 
 ## Sources of truth
 
@@ -80,6 +94,14 @@
 the specification and tests in the same change. Do not silently reinterpret an
 invariant in implementation code.
 
+## Schema changes
+
+The Document Format v0.1 remains a development draft until a public format
+freeze. Change its schema, normative specification, affected fixtures,
+and tests together. Respect recorded semantics and define compatibility
+explicitly. Cross-domain exchange drafts do not extend the Document Schema
+or public APIs without a separately approved change.
+
 ## Architectural boundaries
 
 Keep these layers separate:
@@ -260,9 +282,18 @@
 changes, bindings, undo, and loading the old revision. Do not regress
 `SplitEntity` into an in-place geometry mutation.
 
-## Near-term roadmap
-
-Work in this order unless the user explicitly changes priorities:
+## Program priorities
+
+Use `docs/program/SVM_PROGRAM_ROADMAP.md` for current project priorities
+and `docs/program/SVM_QUALITY_GATES.md` for program-level acceptance.
+The former 5–10 second authored Ground Truth Demo was a historical
+Motion milestone. Each domain defines its own Demo, Ground Truth, and
+acceptance criteria. The Core invariants and golden tests still apply.
+
+## Historical Core roadmap
+
+The following records the earlier v0.1 development sequence and its
+milestones for reference.
 
 Completed baseline:
 
````
