# PLANNING-008 · P1 接口冻结与 P3 就绪决策准备

| 项目 | 内容 |
| --- | --- |
| 状态 | **DRAFT · 决策准备 · 未批准 · 非规范** |
| 日期 | 2026-12-02 |
| 工作线 | PROJECT PLANNING |
| 任务基线 | `0ac8b65eff684a494211ae2d0c7e0d19d87ff9aa` |
| 输入材料 | DOC-003A、DOC-003B、DOC-003C、DOC-003D、跨域接口契约、集成测试计划、决策日志、质量门禁 |
| 结论用途 | 供策划线逐项表决、记录批准范围与阻塞解除顺序；不修改 Schema、Core、公共 API 或跨域契约，不宣布 P1/P3 通过 |

本文件只准备决策，不代替策划负责人批准。文中“推荐方案”均为**待表决候选**，不是冻结条款；推荐方案内部的“必须/不得”只描述该候选方案的约束，不构成现行 `MUST`。任何正式接口、字段、媒体类型、公共 API 或阈值都必须另立规范/实施任务，并按仓库既有流程评审。

## 0. 使用说明与结论摘要

### 0.1 本文件回答什么

1. **任务一**：A 领域 Mask → Geometry 与 Frame Occurrence 的六项接口决策。
2. **任务二**：B → C 的 `DQ-B2C-01` 至 `DQ-B2C-13` 共十三项决策。
3. **任务三**：基于 DOC-003C 的共源帧 Profile 六项决策。
4. **任务四**：按 DOC-003D 区分已冻结门槛、候选门槛、待 V 校准门槛和无可靠依据指标，并明确**不得直接冻结候选阈值**。

### 0.2 当前状态词汇

| 状态 | 含义 |
| --- | --- |
| `已规范` | 有现行 spec 或测试约束，行为可回归。 |
| `部分规范` | 某条既有路径有规范，但目标接口没有完整覆盖。 |
| `冲突` | 多个 producer 或文档采用不一致规则，尚无可复用统一语义。 |
| `缺口` | 规范与实现均未覆盖，或只有提案。 |
| `DRAFT 提案` | DOC-003 系列或 C/B 专题草案中的建议，未批准。 |
| `研究/实现证据` | 有可执行原型或研究报告，但不是正式契约。 |

### 0.3 决策统计与总体判断

| 分组 | 数量 | P1 前必须决定或明确排除 | P3 核心阻塞 | P3-H（可选 Hint 扩展）阻塞 |
| --- | ---: | ---: | ---: | ---: |
| A 领域（A-01…A-06） | 6 | 6 | 6 | 6 |
| B→C（DQ-B2C-01…13） | 13 | 12（其中 2 项条件） | 1（DQ-B2C-01） | 12 |
| 共源帧 Profile（CS-01…CS-06） | 6 | 6 | 6 | 6 |
| 验收门禁（G-01…G-07） | 7 | 1（G-01 形式确认） | 7 | 7 |
| **合计** | **32** | **25** | **20** | **31** |

说明：

- 上表按本文推荐方案计算。若策划决定把 Motion Hint 纳入 P3 核心，则 `DQ-B2C-02` 至 `DQ-B2C-13` 全部升级为 P3 核心阻塞项。
- 表中的“阻塞”指阻断对应阶段的**签收或冻结**，不阻断开发、受控实验或只读复核。
- “P1 前必须决定或明确排除”不等于“P1 已通过”。P1 的正式通过仍需策划线确认首期 profile、各领域验收样本和分工，并另行记录。
- **当前 readiness：P1 尚不具备接口冻结条件；P3 尚不具备签收条件。** 是否进入下一阶段由策划线在逐项批准后另作决定。

### 0.4 基线增量说明

DOC-003A/B/C/D 撰写于 `f4365ffe3f677f88f326d811168e4e6d2779d852`。本任务基线 `0ac8b65` 在该基线之后增加了两份领域实现报告与相应代码：

| 增量 | 与本文的关系 |
| --- | --- |
| [b-temporal-motion-task6-report.md](../reviews/b-temporal-motion-task6-report.md) · [svm/temporal_evidence.py](../../svm/temporal_evidence.py) | B 已有**内部**遮挡/失败区间纯记录，但未持久化、无媒体类型/Change、未进入跨域正式记录。影响 DQ-B2C-07 的“当前状态”。 |
| [c7-video-restoration-task7-report.md](../reviews/c7-video-restoration-task7-report.md) · [prototype/video_restoration/c7/](../../prototype/video_restoration/c7/) | C 已有受控 mock Hint sidecar 与“只做减法”的实现证据，但明确不是 B 公共接口。影响 DQ-B2C-02/03/05/06/10/11/12/13 的“当前状态”。 |

这些增量是**实现证据**，不是正式契约；它们不改变本文“未批准”的性质，也不构成 P3 集成通过。

补充：当前工作区还存在未跟踪的 `prototype/mask_geometry/` 原型（不在基线 `0ac8b65` 中）。该原型采用像素边界 `pixel-edge` 且只产出证据、不创建 Entity/Proposal，方向上与 A-01/A-03 的推荐一致；但它不是正式规范、未被本文件计为“现有规范”，也不改变 A-01 的 `缺口` 判定。若后续要纳入仓库，应另立实现/测试任务。

## 1. 引用与基线

### 1.1 任务指定输入

| 材料 | 链接 |
| --- | --- |
| DOC-003A · Mask → Geometry → Motion Observation | [DOC-003A](../visual-reconstruction/DOC-003A-mask-geometry-motion-observation.md) |
| DOC-003B · Motion Hint → Video Restoration | [DOC-003B](../reviews/DOC-003B-motion-hint-video-restoration.md) |
| DOC-003C · Gray8 / RGB8 共源帧映射 | [DOC-003C](DOC-003C-gray8-rgb8-common-frame-mapping.md) |
| DOC-003D · Ground Truth、留出集与验收阈值 | [DOC-003D](../program/DOC-003D-ground-truth-holdout-acceptance-thresholds.md) |
| 跨域接口契约 | [CROSS_DOMAIN_INTERFACE_CONTRACT.md](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md) |
| 集成测试计划 | [INTEGRATION_TEST_PLAN.md](../program/INTEGRATION_TEST_PLAN.md) |
| 决策日志 | [SVM_DECISION_LOG.md](../program/SVM_DECISION_LOG.md) |
| 质量门禁 | [SVM_QUALITY_GATES.md](../program/SVM_QUALITY_GATES.md) |

### 1.2 规范与角色缩写

| 缩写 | 文档 |
| --- | --- |
| S01 | [spec/01-invariants.md](../../spec/01-invariants.md) |
| S02 | [spec/02-document-format-v0.1.md](../../spec/02-document-format-v0.1.md) |
| S05 | [spec/05-system-boundaries.md](../../spec/05-system-boundaries.md) |
| S08 | [spec/08-svg-renderer.md](../../spec/08-svg-renderer.md) |
| S12 | [spec/12-path-to-planar-geometry.md](../../spec/12-path-to-planar-geometry.md) |
| S13 | [spec/13-bitmap-trace-adapter.md](../../spec/13-bitmap-trace-adapter.md) |
| S14 | [spec/14-structured-trace-components.md](../../spec/14-structured-trace-components.md) |
| S16 | [spec/16-opencv-artifact-analysis.md](../../spec/16-opencv-artifact-analysis.md) |
| S17 | [spec/17-component-promotion.md](../../spec/17-component-promotion.md) |
| S18 | [spec/18-structural-relations.md](../../spec/18-structural-relations.md) |
| S21 | [spec/21-motion-semantics.md](../../spec/21-motion-semantics.md) |
| S22 | [spec/22-motion-revisions.md](../../spec/22-motion-revisions.md) |
| S27 | [spec/27-pop-structure-reconciliation.md](../../spec/27-pop-structure-reconciliation.md) |
| S35 | [spec/35-temporal-correspondence.md](../../spec/35-temporal-correspondence.md) |
| S36 | [spec/36-temporal-identity-promotion.md](../../spec/36-temporal-identity-promotion.md) |
| S37 | [spec/37-observed-translation-motion.md](../../spec/37-observed-translation-motion.md) |
| S41 | [spec/41-geometry-aware-similarity-motion.md](../../spec/41-geometry-aware-similarity-motion.md) |
| S42 | [spec/42-pop-geometry-observations.md](../../spec/42-pop-geometry-observations.md) |
| S45 | [spec/45-svg-geometry-observations.md](../../spec/45-svg-geometry-observations.md) |
| S49 | [spec/49-synthetic-camera-compensation.md](../../spec/49-synthetic-camera-compensation.md) |
| S53 | [spec/53-repeated-frame-observation-occurrences.md](../../spec/53-repeated-frame-observation-occurrences.md) |
| S55 | [spec/55-conservative-sparse-observations.md](../../spec/55-conservative-sparse-observations.md) |
| S56 | [spec/56-controlled-raster-observations.md](../../spec/56-controlled-raster-observations.md) |
| S58 | [spec/58-explicit-multi-object-raster-recovery.md](../../spec/58-explicit-multi-object-raster-recovery.md) |
| S59 | [spec/59-deterministic-video-frame-ingestion.md](../../spec/59-deterministic-video-frame-ingestion.md) |
| S61 | [spec/61-r2-multi-gap-sparse-evidence.md](../../spec/61-r2-multi-gap-sparse-evidence.md) |
| S62 | [spec/62-keyframe-candidate-inference.md](../../spec/62-keyframe-candidate-inference.md) |
| CDC | [CROSS_DOMAIN_INTERFACE_CONTRACT.md](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md) |
| ITP | [INTEGRATION_TEST_PLAN.md](../program/INTEGRATION_TEST_PLAN.md) |
| QG | [SVM_QUALITY_GATES.md](../program/SVM_QUALITY_GATES.md) |
| DL | [SVM_DECISION_LOG.md](../program/SVM_DECISION_LOG.md) |
| RACI | [OWNERSHIP_AND_RACI.md](../program/OWNERSHIP_AND_RACI.md) |
| D3A | [DOC-003A](../visual-reconstruction/DOC-003A-mask-geometry-motion-observation.md) |
| D3B | [DOC-003B](../reviews/DOC-003B-motion-hint-video-restoration.md) |
| D3C | [DOC-003C](DOC-003C-gray8-rgb8-common-frame-mapping.md) |
| D3D | [DOC-003D](../program/DOC-003D-ground-truth-holdout-acceptance-thresholds.md) |
| B6R | [B 领域任务 6 报告](../reviews/b-temporal-motion-task6-report.md) |
| C7R | [C 领域任务 7 报告](../reviews/c7-video-restoration-task7-report.md) |
| C-REQ | [C 需求](../c-video-repair/requirements-v0.1.md) |
| C-PIPE | [C 管线契约](../c-video-repair/pipeline-contract-v0.1.md) |
| C-INT | [C 接入边界](../c-video-repair/integration-boundary.md) |
| C-ACC | [C 验收标准](../c-video-repair/acceptance-criteria-v0.1.md) |

### 1.3 批准角色缩写

| 缩写 | 角色 |
| --- | --- |
| `P` | PROJECT PLANNING 策划负责人（接口/范围最终批准） |
| `DA` | A 领域负责人 |
| `DB` | B 领域负责人 |
| `DC` | C 领域负责人 |
| `DOC` | DOCUMENTATION 负责人 |
| `CI` | CI_TEST 负责人 |
| `REV` | REVIEW 负责人 |

RACI 依据：[OWNERSHIP_AND_RACI.md](../program/OWNERSHIP_AND_RACI.md)。具体人员名单待确认；本文只写角色。

## 2. 任务一：A 领域接口决策

### 2.1 决策矩阵

| Decision ID | 当前状态 | 现有规范 | 可选方案 | 推荐方案 | 影响范围 | 依赖任务 | 阻塞 P1 | 阻塞 P3 | 需要批准 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **A-01** Mask → Geometry 是否两阶段 | `缺口`：无通用 Mask→Geometry 契约；Trace 直通 Document，OpenCV 无几何，受控光栅仅地标 | S05（Artifact 不得升为 Runtime Value）、S12、S13、S14、S16、S17（证据→显式提升先例）、S56、D3A-Q1 | (a) 两阶段：几何证据 Artifact → 显式提升；(b) 单阶段 Adapter 直接 Proposal 创建 `CreatePath` + `PathToPolygon`；(c) Core Operation 直接消费 Mask | (a)。证据接受只附加 Artifact/引用，不创建 Entity、Track 或 Render Stack；提升走独立显式 Change；默认不进入 Render Stack | A 输出、A→B 观测、C 可选 Mask 建议、Artifact 媒体类型、提升 Change；不改 Core/Schema | A-02、A-03、A-04、A-05、A-06；DL-DOC-005；CDC 记录 12 | 是 | 是（若 P3 需要 Mask 派生几何或统一 A 几何交付） | `P` + `DA` + `REV` + `DOC` |
| **A-02** 转换属于 Adapter 还是 Artifact Processor | `缺口`：术语与职责未定义；现有代码把纯派生与 Document 写入都叫 Adapter；“Artifact Processor”只见于 C 文档 | S05（Adapter 提 Proposal；Backend 执行；Artifact 外部证据）、C-INT、D3A-Q1 | (a) 全部归 Adapter；(b) 纯派生归 Artifact Processor，显式提升归 Adapter/Change；(c) Core Operation | (b)。纯派生负责确定性地生成几何证据；Adapter 负责在已接受证据上发起显式提升；不新增 Core 层 | 模块边界、provenance、写入权限、测试组织 | A-01；S05；DL-DOC-005 | 是 | 条件（P3 若使用 Mask→Geometry 证据） | `P` + `DA` + `REV` + `DOC` |
| **A-03** pixel-edge 与 pixel-center 规则 | `冲突`：Trace 用像素边界；OpenCV 用像素中心；POP 覆盖用像素中心；analysis bounds 半开；无 `sample_convention`/`bounds_basis` | S13、S16、S27、S56、D3A-Q2/Q3、D3C §4 | (a) Document 填充几何用 `pixel-edge`；观测可用 `pixel-center` 但必须声明；(b) 全部 `pixel-center`；(c) 全部 `pixel-edge`；(d) 两者并存但不声明 | (a) + 强制声明。Mask 派生 Document 填充几何采用 `pixel-edge`（前景像素为 `[x,x+1]×[y,y+1]`）；观测保留 producer 约定并记录 `sample_convention`/`bounds_basis`；同一比较不得混用；旧工件不重解释 | polygon 坐标、bounds 比较、S4 地标、C ROI、P3 坐标校验 | A-01、A-04；CS-05；S56；D3C | 是（首期 profile 必须写明） | 是（跨域坐标一致性） | `P` + `DA` + `DB` + `DC` + `CI` |
| **A-04** 孔洞、嵌套岛、断开轮廓策略 | `部分规范`：Trace 有明确拓扑语义；Mask→Geometry 无；受控光栅拒绝孔洞/多轮廓 | S12、S14（Golden F/F.1）、S16、S17、S56 | (a) 沿用 S14：顶层 contour 根 = 一个 compound，孔洞与嵌套岛保留；断开根各自独立；确定性排序；原子接受；(b) 每轮廓独立 Entity；(c) 首期拒绝孔洞/多轮廓；(d) 按 profile 配置 | (a) 作为 Document 填充几何策略；`fill_rule` 必须显式；受控光栅的“仅无孔单轮廓”保留为观测 producer 闭集，不上升为通用策略 | 几何 payload、Entity 分配、渲染、Golden F 扩展、C Mask 几何 | A-01、A-02、A-03；S12/S14；Golden F | 是 | 条件（P3 若需要孔洞几何） | `DA` + `P` + `REV` + `CI` |
| **A-05** 触边/裁剪成分处理 | `缺口`：现有实现既不拒绝也不标记；无 `clipped` 状态 | S13、S16、S56、D3A-Q2、D3D（A-B-02、M-G-05） | (a) 拒绝；(b) 标记 `clipped` 并降级；(c) 静默保留；(d) 按 profile 配置 | (b)。标记 `clipped`，禁止用于旋转/缩放证据；若 profile 无法表达 `clipped` 则拒绝；不得静默产出“闭合”几何；C 不得把该证据当作授权 ROI | A 证据状态、B S4、C 对齐、P3 负例 | A-03、A-04；B 状态词汇；D3D | 是（状态词汇与 profile） | 是 | `P` + `DA` + `DB` + `DC` + `CI` |
| **A-06** Frame Occurrence ID 统一规则 | `冲突`：Raster/SVG@0.2 含 tick；POP/SVG@0.1 不含；同一 Blob 不能作两个 tick 来源；无统一 `FrameOccurrence`；观测为两帧批量 | S53、S56、S59、S42、S45、CDC 记录 2/3/5、D3A-Q4 | (a) 统一 occurrence ID 含 tick + selector + producer policy；(b) 保持 producer 私有 + crosswalk；(c) 只按 source artifact + tick | 两级身份（与 CS-03 一致）：`source_occurrence_id = H(source_asset_id, stream_id, frame_index)`；`observation_occurrence_id = H(source_occurrence_id, tick, local_selector, producer_policy_id)`；旧 ID 不重解释，新开 policy 版本并保留 crosswalk | A/B/C 联接、observation ID、视频摄取、重复帧、P3 | CS-03、CS-04；S53/S56/S59；B R0/R1 | 是（跨域联接键） | 是 | `P` + `DA` + `DB` + `DC` + `DOC` + `CI` |

### 2.2 关键说明

**A-01/A-02：为什么建议两阶段且不放进 Core。** 现行 [S05](../../spec/05-system-boundaries.md) 把 Artifact 当外部证据，Operation 消费已接受定义与 Runtime Value；Evaluator 不应读取 Artifact Store。若把 Mask→Geometry 做成 Core Operation，就必须扩张“Artifact-backed Value”或让 Evaluator 访问 Artifact Store，这会改变现有模型。两阶段与现有 OpenCV→Region、Group Candidate→Group 的“证据→显式提升”先例一致，也避免把 Bitmap Trace“接受即渲染”的默认行为复制到 Mask 路径。

**A-03：不要用一个规则覆盖所有层。** 像素边界（pixel-edge）与像素中心（pixel-center）描述的是不同量：前者是覆盖区域，后者是采样位置。Trace 与 Mask 覆盖需要 pixel-edge；OpenCV 轮廓、POP coverage、受控光栅地标使用 pixel-center。推荐不是“二选一”，而是“分层 + 强制声明 + 禁止混用”。首期 Document 填充几何采用 pixel-edge；运动观测可以继续 pixel-center，但必须在 policy identity 中声明。

**A-04：保留孔洞不是“支持所有拓扑”。** S14 的 compound 语义只解决“一个顶层根及其后代属于同一 Entity”，不证明语义识别，也不把孔洞提升为独立对象。受控光栅的“无孔单轮廓”是 S4 地标 producer 的闭集，不是通用 Mask 策略。

**A-05：触边不是小问题。** 触边成分的轮廓被画布裁剪，闭合几何会制造不存在的边界；若用于旋转/缩放或身份匹配，会产生静默错误。建议标记并降级，而不是静默接受。

**A-06 与 CS-03 的关系。** D3A 提议的 occurrence ID 把 tick、selector、producer policy 放进同一个键；D3C 提议的 source occurrence 只用 `(asset, stream, frame_index)`。两者不是矛盾，而是两个层级：**源帧 occurrence** 不随采样时基变化，**观测 occurrence** 必须含 tick。本文建议同时保留两级，避免把“同一源帧的不同采样”误并或误分。

### 2.3 本任务不单独表决的关联项

以下 DOC-003A 条目与上述六项相关，但本任务不单独展开表决；它们应随 A-01/A-06 或 DOC-005 一并处理：

| 关联项 | 处理建议 |
| --- | --- |
| D-A6 像素→Document 映射记录位置 | 并入 CS-05；先放版本化 provenance/Artifact，不改 Document Schema。 |
| D-A8 B 是否消费 Mask | 并入 DQ-B2C-03；B 只消费几何观测，Mask 仅可选来源引用。 |
| D-A9 对象级 Mask 是否纳入首期 | 建议先以 `(analysis, candidate)` 作为对象引用；对象级 Mask 另立项。 |
| D-A10 Layer Candidate 统一记录与 Render Stack 条件 | 另立 A 接口切片；不接受自动进入 Render Stack。 |
| D-A11 单帧 Object Identity 持久化 | 不进入 Document；仅在 A 侧 occurrence/证据中局部有效。 |
| D-A12 观测状态词汇 | 并入 A-05/CS-06；统一映射，不新增第二套状态机。 |

## 3. 任务二：B → C 决策

### 3.1 决策矩阵（范围与载体：DQ-B2C-01…03）

| Decision ID | 当前状态 | 现有规范 | 可选方案 | 推荐方案 | 影响范围 | 依赖任务 | 阻塞 P1 | 阻塞 P3 | 需要批准 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **DQ-B2C-01** Motion Hint 是否进入 P3，覆盖哪个 C profile | `DRAFT 提案`；C 契约无 Hint 输入；现有 C Motion 样本使用 Document→FINAL，不是合法同源 Hint；C7 只有 mock sidecar | D3B §1/§10、C-REQ §3、ITP INT-03、CDC B→C 行、C7R §11 | (a) P3 核心排除 Hint，另立 P3-H 可选子门禁；(b) P3 首期以 OPTIONAL 纳入固定相机 profile；(c) REQUIRED | (a)。先完成 C 无 Hint 独立验收和 B 在同一退化 RGB8 上的观测生产者；P3-H 单独签收；REQUIRED 不批准 | P3 范围、C profile、B 导出、CI job | DQ-B2C-02…13、CS-01…06 | 是（首期 profile 必须写明 B→C 是否在范围内） | 是（定义 P3 核心边界） | `P` + `DB` + `DC` + `CI` + `REV` |
| **DQ-B2C-02** 独立 Bundle 还是 Document 引用 | `DRAFT 提案`；C 无 Hint 输入；C7 mock sidecar 自包含但不是 B 接口 | D3B §4.1、CDC 记录 2/5/13、C7R §4.2 | (a) 独立、不可变、自包含 Bundle；(b) C 读 Document/ArtifactStore；(c) 两者并存 | (a)。Bundle 携带数值、ID、摘要、版本、时间/坐标；不携带像素、干净帧、GT、掩码或授权；C 不读 B 工作区；不新增 Core Artifact kind，除非 B 另立规范 | B 导出、C 摄取、审计、复现 | DQ-B2C-05/10/13、CS-03 | 是 | 是（P3-H） | `P` + `DB` + `DC` + `DOC` |
| **DQ-B2C-03** 哪些 B 证据可以消费 | `DRAFT 提案`；C 明确禁止真实运动/干净参考；C7 只消费 mock 观测 sidecar | C-REQ §3、D3B §2.3/§5.1、S35/S36/S37/S41/S49/S55/S61/S62、C7R §3 | (a) 仅同源观测证据；(b) 包含作者化 Track；(c) 任意 B 输出 | (a)。`lineage` 必须为 `SAME_DEGRADED_INPUT`（C7 mock 的 `MOCK_DEGRADED_INPUT` 不可冒充）；R0/R1 仅作身份与来源；S0/S4/Camera 作区间证据；compensated 必须与 Camera 同 tick 组合；Track、Keyframe Candidate、Document 动画、干净渲染运动禁止 | C 真值隔离、B 导出过滤、P3 负例 | DQ-B2C-01/09、CS-06 | 是（允许清单） | 是（P3-H） | `P` + `DB` + `DC` + `REV` |

### 3.2 决策矩阵（映射与置信：DQ-B2C-04…06）

| Decision ID | 当前状态 | 现有规范 | 可选方案 | 推荐方案 | 影响范围 | 依赖任务 | 阻塞 P1 | 阻塞 P3 | 需要批准 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **DQ-B2C-04** 坐标、变换与原点如何冻结；compensated similarity 缺 world origin | `DRAFT 提案` + `数据缺口`：S4 origin 为源地标质心；compensated similarity 无单独 world origin；C 固定相机 | S37、S41、S49、D3B §3-Q4/§5.3、CDC 记录 6 | (a) 显式 `frame_of_reference`/`transform_semantics`/origin/系数；v0 不做 warp；(b) 隐式 origin；(c) 只允许平移 | (a)。缺 origin、不可逆或尺寸不符即拒绝；compensated 必须补 world origin；固定相机 profile 遇到非恒等 Camera Hint 则弃权/失败 | B 导出、C planner、坐标记录、P3 | DQ-B2C-05/06、CS-05 | 是 | 是（P3-H） | `DB` + `DC` + `P` + `REV` |
| **DQ-B2C-05** tick、frame、PTS、occurrence 联接 | `DRAFT 提案`；S11D 有精确时间；C 有 12 ticks/s；B 可 24 ticks/s；重复帧按 occurrence | S59、C-PIPE §3、D3B §5.3、CDC 记录 2–5 | (a) 精确有理时间 + 整数 tick；不整除拒绝；重复 occurrence 分开；端点必须对应 C 帧；长区间只作端点证据；(b) 取整/最近帧；(c) 按像素摘要匹配 | (a)。缺口 tick 为 `UNAVAILABLE_GAP`；不细分长区间；不合并重复像素；不把 DTS/估算时间当权威 | P3 联接、B 导出、C 摄取、测试 | A-06、CS-03/04 | 是 | 是 | `P` + `DB` + `DC` + `CI` |
| **DQ-B2C-06** 状态与置信门槛归谁 | `DRAFT 提案`；B 有分项状态/阈值；C 有自身护栏；无统一 confidence；C7 使用 C 自有阈值 | S35（0.75/0.08/0.35）、S41、D3B §3-Q5/§5.2、C7R §4.2 | (a) 只接受所需分量 `SUPPORTED`；C 可更严不可更松；无统一标量；(b) 统一 confidence；(c) C 可下调 B 阈值 | (a)。整体 `REJECTED` 优先于分项 `SUPPORTED`；不平均弱区间；拒绝原因枚举；B 阈值归 B，C 验收阈值归 C G1 | C 准入、P3 负例 | DQ-B2C-03/07/13 | 是（状态映射） | 是（P3-H） | `DB` + `DC` + `P` + `CI` |

### 3.3 决策矩阵（遮挡、身份与禁止项：DQ-B2C-07…09）

| Decision ID | 当前状态 | 现有规范 | 可选方案 | 推荐方案 | 影响范围 | 依赖任务 | 阻塞 P1 | 阻塞 P3 | 需要批准 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **DQ-B2C-07** 是否正式化 Occlusion Evidence / Tracking Failure Interval | `研究/实现证据`：生产 B 只有显式缺口政策；B6R 已有内部纯记录（含端点失败区间、显式遮挡声明），但未持久化、无跨域 schema | S55、S61、CDC 记录 15/16、D3B §3-Q3、B6R §3/§7 | (a) 正式化两条 B 证据记录并明确端点语义；(b) 首期只用显式缺口政策；(c) C 自行推断遮挡 | (b) 为首期 P3 核心；若 P1 决定冻结 CDC 记录 15/16，则采用 (a) 的语义、实现另立切片。端点规则必须在 profile 写明；C 只消费可用性，不要求自动遮挡分类 | B 接口、C 可用性、GT、P3 负例 | DQ-B2C-03/08/13、B6R | 是（若 P1 冻结记录 15/16）；否（若首期只用缺口政策） | 否（首期缺口政策足够）；是（若 P3 声称覆盖正式遮挡/失败区间） | `P` + `DB` + `DC` + `CI` |
| **DQ-B2C-08** 身份重新出现时同一/新 identity 如何处理 | `DRAFT 提案`；R1 显式提升；研究有人工重锚；无自动 re-ID；B6R 明确缺失不是遮挡 | S36、S53、D3B §3-Q3、B6R §5 | (a) 同一 identity 在新观测 tick 恢复；缺口仍不可用；新 identity 视为新对象；人工重锚需审核；(b) 自动重识别；(c) 禁止重现 | (a)。不得按外观/位置/Mask 合并；C 不延续旧供体规则；缺口内不生成姿态 | B 身份、C 主体处理、测试 | DQ-B2C-03/07/09 | 是 | 是（P3-H） | `DB` + `DC` + `P` |
| **DQ-B2C-09** Motion Track / Keyframe Candidate 是否可用于 C | `DRAFT 提案`；Track 已实现；Keyframe Candidate 部分实现；C 禁止真实运动；C7 明确不读 Document/Track | S21、S22、S62、C-REQ §3、D3B §5.1、C7R §3 | (a) 禁止 repair 消费，只留离线生成/评分；(b) 允许带 lineage 标记；(c) 只允许 Keyframe Candidate | (a)。Track/Keyframe Candidate 不得进入 repair；若 provenance 是观测，C 必须回到 S0/S4 原始证据；B2C-16 作为硬反例 | C 隔离、B 导出 | DQ-B2C-01/03 | 是（禁止清单） | 是（P3-H） | `P` + `DB` + `DC` + `REV` |

### 3.4 决策矩阵（授权、运行身份与评估：DQ-B2C-10…13）

| Decision ID | 当前状态 | 现有规范 | 可选方案 | 推荐方案 | 影响范围 | 依赖任务 | 阻塞 P1 | 阻塞 P3 | 需要批准 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **DQ-B2C-10** Hint 摘要是否进入 C run identity | `DRAFT 提案`；正式 C 契约未纳入；C7 `run_id` 已含 Hint digest/状态 | C-PIPE §6、D3B §8.1、C7R §10 | (a) 若 Hint 影响像素或决策，digest + usage 进入 run identity；(b) 总是；(c) 从不 | (a)。具体字段由 C G1 决定；仅审计不入语义摘要的例外必须显式批准并记录 | C 复现、审计、P3-H | DQ-B2C-01/02/13、C G1 | 否（若 P3 核心无 Hint）；是（若 P3-H 纳入） | 是（P3-H） | `DC` + `DB` + `CI` + `REV` |
| **DQ-B2C-11** Hint 是 OPTIONAL 还是 REQUIRED | `DRAFT 提案`；正式 C 无 Hint 模式；C7 只支持 `off`/`optional`，无 Hint 独立运行已通过 | C-REQ §3、D3B §3-Q7/§6.6、C7R §5 | (a) OFF 默认，OPTIONAL 允许，REQUIRED 不批准；(b) OPTIONAL 默认；(c) REQUIRED | (a)。无 Hint 独立验收必须通过；缺失为 `ABSENT`；不可用回退 OFF；REQUIRED 需单独批准 | C 验收、P3、CI | DQ-B2C-01/10、CS-06 | 是 | 是 | `P` + `DC` + `DB` + `CI` |
| **DQ-B2C-12** 移动相机支持范围 | `DRAFT 提案` + `能力缺口`；C 只支持固定相机同坐标供体；C7 只支持整数 VIEW_SPACE 全局平移；B 有 Camera/compensated 证据 | C-REQ、C-INT、S49、S57、D3B §3-Q4、C7R §11 | (a) 固定相机首期 profile；Camera Hint 只触发弃权/失败；配准另立项；(b) Camera Hint 用于候选筛选但不 warp；(c) P3 实现移动相机配准 | (a)。Camera 证据为恒等时可继续；非恒等即 out-of-profile；compensated 不能直接作像素位移；配准由 DOC-007 另立 | C profile、P3 范围、B 相机导出 | DQ-B2C-04/05/06 | 是（支持范围） | 是（范围） | `P` + `DC` + `DB` + `REV` |
| **DQ-B2C-13** 如何评估 Hint 收益/危害 | `DRAFT 提案`；ITP INT-03 要求 hint-off 对照；C7 有 6 例对照矩阵，但无正式指标/阈值 | ITP INT-03/INT-05、D3B §9、D3D §5、C7R §8 | (a) hint-off/on 对照 + 决策审计 + 像素/护栏；阈值归 C G1；(b) 只检查是否收到 Hint；(c) 要求 Hint 必须改善 | (a)。v0 不设“Hint 必须提升”的独立通过门槛；任何回归或护栏失败即失败；E2/E3 阈值先校准 | P3-H 测试、C 验收、CI 证据 | DQ-B2C-01/06/10、CS-06 | 否 | 是（仅 P3-H；P3 核心否） | `CI` + `DC` + `DB` + `P` |

### 3.5 关键说明

**为什么把 Hint 排除在 P3 核心之外。** C 的现有 Motion 样本是 Document → FINAL → 干净 RGB8 → 退化 → repair；B 的运动来自作者化 Document，属于 C 的离线真值，不是同源观测。把它改名为 Hint 会破坏 C 的真值隔离。要合法接通 B→C，至少需要 B 在同一退化 RGB8 上运行观测链，并产出可核验的 R0/R1/S0/S4/Camera 证据。该前提尚未完成，因此 P3 核心不应把 Hint 作为通过条件；P3-H 作为可选扩展单独签收。

**C7 的地位。** C7 证明 C 侧的“只做减法”可执行：Hint 不参与授权、越权字段整段拒绝、缺 Hint 可独立运行、遮挡 Hint 只会增加 `UNRESOLVED`。但 C7 的 Hint 是 `svm-c-mock-motion-hints@0.1`，`lineage=MOCK_DEGRADED_INPUT`，不是 B 公共接口，不能作为 B→C 集成已完成的证据。

**P3 核心与 P3-H 的区别。** P3 核心 = 同一获准源帧上的 A→B→C 联接、C 独立修复与授权、来源/时间/坐标/失败传播检查；P3-H = 额外启用 B 观测 Hint。两者必须分别签收；P3-H 失败不得回退否定 C 的独立验收，P3 核心也不得用 Hint 的收益替代。

**对 ITP 的影响。** 现行 [ITP](../program/INTEGRATION_TEST_PLAN.md) 的 INT-03 在 C 正常交接中包含“有效提示和独立授权 ROI”。若 DQ-B2C-01 采纳推荐方案 (a)，INT-03 需要拆分为 P3 核心（无 Hint）与 P3-H（可选 Hint）两个用例；这属于跨域测试计划的修订，须另行批准，本文不直接修改 ITP。

## 4. 任务三：共源帧 Profile 决策

### 4.1 决策矩阵

| Decision ID | 当前状态 | 现有规范 | 可选方案 | 推荐方案 | 影响范围 | 依赖任务 | 阻塞 P1 | 阻塞 P3 | 需要批准 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **CS-01** RGB8 无损帧包还是二值 FFV1 | `DRAFT 提案`；S11D 严格二值 FFV1；C 原型直接读 RGB8 PNG；无共同 profile | S59、C-PIPE §3/§7、D3C“建议决策”、ITP 首个端到端夹具 | (a) 受控 RGB8 无损帧包为主；(b) 二值 FFV1 为主；(c) 单一有色视频容器；(d) 独立双摄取 | (a)。FFV1 作为派生回归；Gray8 由 RGB8 确定性派生；独立双摄取只允许在有可重放同源证明时使用。首期固定画布/方向/尺寸；具体尺寸、帧数、时长待策划试跑后另行冻结 | 全 P3、A/B 派生、C 输入、CI 夹具 | CS-02…06、DQ-B2C-05 | 是 | 是 | `P` + `DA` + `DB` + `DC` + `CI` + `DOC` |
| **CS-02** Gray8 转换公式 | `DRAFT 提案`；OpenCV 只接受 gray8；无 RGB→Gray 规则 | S16、D3C“转换和时间检查”3 | (a) 定点 BT.709：`g = (2126R + 7152G + 722B + 5000) // 10000`；(b) 浮点 BT.709；(c) 平均或最大值；(d) 每个 Adapter 自定 | (a)。在编码 sRGB 码值上计算，使用足够宽整数；记录 policy identity；阈值/极性显式；二值 255 表示前景；旧 D1 深色前景另声明角色/极性 | A 分析、B 光栅观测、二值派生、P3 | CS-01/04/05、S16 | 是 | 是 | `DA` + `DB` + `P` + `CI` + `DOC` |
| **CS-03** Frame Occurrence 唯一标识 | `冲突`：S11D occurrence 含采样 tick/timebase/PNG；raster occurrence 含 tick；D3A 提议 occurrence 含 tick；D3C 提议 source occurrence 用 `(asset, stream, frame_index)` | S53、S56、S59、D3A-Q4、D3C“四类等价关系”/逻辑字段映射、CDC 记录 2/3/5 | (a) 两级：source occurrence 与 observation occurrence；(b) 单一 occurrence 含 tick；(c) 单一 occurrence 不含 tick | (a)。`source_occurrence_id = H(source_asset_id, stream_id, frame_index)`；`observation_occurrence_id = H(source_occurrence_id, tick, local_selector, producer_policy_id)`。相同内容不同 frame index = 不同 source occurrence；同一 source occurrence 可有多个派生工件；旧 ID 建立 crosswalk | 跨域联接、观测 ID、重复帧、P3 | A-06、CS-04、S53/S56/S59 | 是 | 是 | `P` + `DA` + `DB` + `DC` + `DOC` + `CI` |
| **CS-04** 时间基与 tick 映射 | `DRAFT 提案`；首期建议 24 ticks/s、12/1 fps、索引 `i → 2i`；C 本地 12 ticks/s；精确有理时间 | S59、C-PIPE §3、D3C“转换和时间检查”2、ITP 首个夹具 | (a) 共同源时钟 + 多展示时基；精确有理；不整除拒绝；(b) 单一全局时基；(c) 允许取整 | (a)。零原点；`[0,8s)` 左闭右开；不把 DTS/估算时间当权威；缺源帧拒绝共同包；缺观测保留帧并标缺失；记录 `selected_source_indices`、派生索引/PTS/Timebase | B tick、C `frame_ticks`、P3 同步 | CS-01/03 | 是 | 是 | `P` + `DB` + `DC` + `CI` |
| **CS-05** 坐标转换规则 | `缺口`：各 producer 坐标约定不同；无 pixel→Document 映射；Document 无 canvas 字段 | S08、S27、S56、C-PIPE §4、D3C“转换和时间检查”4、D3A-Q3 | (a) 首期同网格、固定方向、无 crop/rotate/scale/letterbox；像素边界空间；显式 `sample_convention`；(b) 允许任意仿射但必须记录；(c) 隐式 pixel=Document | (a) 首期。任何非恒等变换拒绝；后续 profile 需显式 `crop → rotate → scale → place`、可逆性限定、证据变换与授权变换分开；不改 Document Schema | A/B 坐标、C ROI、SVG scene、P3 | A-03、A-06、CS-03/04 | 是 | 是 | `DA` + `DB` + `DC` + `P` + `CI` |
| **CS-06** C 的授权与失败边界 | `DRAFT 提案`；C 有独立 ROI/mask/授权；repair 禁读 clean/GT/真实运动；G1 待审；C7 已实现授权与 Hint 分离 | C-REQ §3、C-PIPE §4/§5、C-INT、D3B §3-Q6/§8、D3C 策划决策 5、C7R §4.1 | (a) C 独占授权；A/B 仅建议；Hint 只减不加；缺授权失败；Hint 无效回退；(b) A/B mask 可作授权；(c) Hint 可扩张 ROI | (a)。A 对象 Mask 不得成为授权 ROI；B Hint 不得生成/扩张 `repair_roi`/`repair`/`donor_valid`/`photometric_roi`；授权先行；缺源帧拒绝共同包；授权外像素不变；`PARTIAL` 不得 `SUCCESS`；C 独立验收无 Hint | C 契约、P3 负例、G1 | DQ-B2C-01…13、CS-01…05 | 是（跨域写入边界） | 是 | `P` + `DC` + `DB` + `DA` + `CI` + `REV` |

### 4.2 关键综合：两级 occurrence 身份

D3A 与 D3C 的 occurrence 提案需要合并为两级，而不是二选一：

```text
Source Frame Occurrence
  source_occurrence_id = H(source_asset_id, stream_id, frame_index)
  - 由冻结源清单约束 frame_index、source_pts、timebase 和像素摘要
  - 不随采样 tick、导出 Timebase 或 Gray/RGB 转换改变
  - 重复内容出现在不同 frame_index -> 不同 source occurrence

Observation Occurrence
  observation_occurrence_id = H(source_occurrence_id, tick, local_selector, producer_policy_id)
  - tick 必须始终参与，即使像素内容相同
  - local_selector = component_id / shape_id / primitive_index
  - 旧 POP/SVG@0.1 ID 不重解释；新 policy 版本采用新规则
  - 保留 crosswalk：旧 occurrence ID、S11D occurrence、raster observation ID
```

这样既能满足“同一内容不同 tick 是不同观测”，也能满足“同一源帧的不同派生表示共享 source occurrence”。D3C 的 source occurrence 键与 D3A 的 observation occurrence 键不是同一层，不能互相替代。

### 4.3 首期 Profile 候选参数（未冻结）

以下数值来自 DOC-003C / ITP 的建议，仅作为 P1 试跑候选；**本文件不冻结**：

| 参数 | 候选值 | 状态 |
| --- | --- | --- |
| 源类型 | 受控 RGB8 无损 PNG 帧包 | 待 CS-01 批准 |
| 帧数 / 帧率 | 96 帧 / `12/1` fps | 待试跑与策划确认 |
| 时域 | `[0, 8s)`，左闭右开 | 待 CS-04 批准 |
| ticks/s | 24；索引 `i → tick 2i` | 待 CS-04 批准 |
| 画布 | 固定尺寸、方形像素、同网格；候选 640 × 360 或另行批准 | 待试跑 |
| 方向/裁剪 | 左上原点、x 右、y 下；无裁剪/旋转/缩放/留边 | 待 CS-05 批准 |
| Gray8 | 定点 BT.709 公式 | 待 CS-02 批准 |
| 二值极性 | 默认 255 前景；旧 D1 深色前景另声明 | 待 CS-02 批准 |
| C 本地时基 | 12 ticks/s，比较有理时间 | 待 CS-04/CS-06 批准 |

### 4.4 P3 共同 Profile 的拒绝边界（建议）

1. 源帧缺失、重复 PTS、倒序 PTS、VFR、非整数 tick、无法精确映射的时间：拒绝联接，不发布派生映射。
2. 画布尺寸/方向/像素宽高比不一致，或出现未声明的 crop/rotate/scale/letterbox：拒绝，不做隐式缩放。
3. Gray8/二值派生使用了未批准的颜色解释、阈值、极性或 clean reference：拒绝整条派生链。
4. A 的 Mask 被当作 C 的授权 ROI；B 的 Hint 试图生成/扩张授权；C 授权缺失：拒绝，授权外像素不得改变。
5. 同一像素内容的重复帧未按 occurrence 区分，或伪造 source occurrence/frame index：拒绝。
6. 任何失败都保留首个错误与来源索引；不得以旧结果、局部成功或默认零运动替代。

## 5. 任务四：验收门禁分类

### 5.1 分类规则

DOC-003D 的证据等级保持不变：

| 等级 | 含义 | 能否作为正式通过条件 |
| --- | --- | --- |
| **E0** | 规范/测试要求的精确结构相等，或零容忍语义 | 是，但仍需确认适用 profile |
| **E1** | 某个现有 spec/test 已冻结的数值上限，且只对原夹具/profile 有效 | 仅在该原夹具/profile 内 |
| **E2** | 已有草案或开发证据的数值门槛，尚未经正式留出确认 | 否，G1 批准前不可 |
| **E3** | 本文提出的初始候选值，未在验证集上校准 | 否，必须先 V 校准 |
| **E4** | 无可靠证据，不能设通过阈值 | 否 |

**本文件不冻结任何 E2/E3 数值。** 下列表格中的“候选值”只用于说明来源和待批准事项；未记录批准人、生效 profile、V manifest SHA 与冻结日期的阈值，一律不得用于 `PASS`。

### 5.2 已冻结门槛（E0）

| Gate ID | 指标 / 门槛 | 依据 | 当前状态 | 允许用途 | 阻塞 P1 | 阻塞 P3 | 执行/确认 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G-E0-01 | A 二值 Mask 精确一致；连通域/孔洞/嵌套拓扑精确；解析 `polygon_set` 精确；POP topmost 与覆盖守恒精确；冻结 SVG 字节相等；拒绝/弃权 `false_promotion = 0`；结构身份稳定 | D3D A-01/A-02/A-04/A-06/A-08/A-09；S12/S14/S16/S17/S27 | 已冻结，可执行回归 | D/V 回归；P3 A 结构检查 | 否（规则已存在；profile 适用性随 P1 记录） | 是 | `CI` 执行；`DA` + `P` 确认 profile |
| G-E0-02 | B 显式身份错误 = 0；自动身份切换 = 0；遮挡/缺失假观测 = 0；零运动填充 = 0；受控 Failure Interval 逐 tick 精确；确定性摘要一致 | D3D B-05/B-07/B-08；S36/S55/S61 | 已冻结，零容忍 | D/V 回归；P3 B 检查 | 否 | 是 | `CI` 执行；`DB` + `P` 确认 profile |
| G-E0-03 | C 授权外像素不变；N0 直通全部像素不变；`SUCCESS` 前不得有 `UNRESOLVED`；同步/时间对应/静态供体/端点可用；真值隔离；无损 PNG 与媒体结构；可重放且无旧结果 | D3D C-11/C-12/C-Q4/T3/T5/T6/T7/R8/X1–X3/X12–X14；C-PIPE §4/§5/§6 | 已冻结，零容忍 | D/V 回归；P3 C 检查 | 否 | 是 | `CI` 执行；`DC` + `P` 确认 profile |

### 5.3 已冻结数值上限（E1，仅原夹具/profile）

| Gate ID | 指标 / 门槛 | 依据 | 当前状态 | 允许用途 | 阻塞 P1 | 阻塞 P3 | 执行/确认 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G-E1-01 | 028 解析 SVG 受控恢复：采样位姿与真值差 ≤ `1e-8` | D3D B-01；`test_synthetic_motion_recovery.py` | 原夹具回归 | 仅 028 夹具 | 否 | 是（回归基线） | `CI`；`DB` 确认 |
| G-E1-02 | 035 S11B 受控光栅：平移 ≤ 1 px；旋转 ≤ 0.5°；缩放 ≤ 0.01；变换顶点 ≤ 1.5 px | D3D B-02；S56 | 原夹具/profile 上限 | 仅 035 夹具 | 否 | 是（回归基线） | `CI`；`DB` 确认 |
| G-E1-03 | 037 S11C 多对象光栅：目标平移 ≤ 1 px、旋转 ≤ 0.2°、缩放 ≤ 0.005；Camera 平移 ≤ 1 px、旋转 ≤ 0.2°、缩放 ≤ 0.003；几何 ≤ 2 px | D3D B-03；S58 | 原夹具/profile 上限 | 仅 037 夹具 | 否 | 是（回归基线） | `CI`；`DB` 确认 |

**重要限制：** E1 数值不是通用精度承诺，不能跨夹具、跨 profile 或跨域外推。新 profile 必须重新校准。

### 5.4 候选门槛（E2，G1 批准前不得用于 PASS）

| Gate ID | 指标 / 门槛 | 候选值 | 依据 | 当前状态 | 阻塞 P1 | 阻塞 P3 | 批准/执行 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G-E2-01 | B 研究型平移跟踪（仅平面纯色平移 profile） | 可见平均位置误差 ≤ 0.5 px；最大 ≤ 1.0 px；可见覆盖率 ≥ 0.95；遮挡假观测率 = 0；首帧几何 IoU ≥ 0.99 | D3D B-04；研究开发集 | E2，待 H 验证 | 否 | 是（若纳入 B 正式验收） | `P` + `DB` + `CI`；G1 |
| G-E2-02 | C M1–M4 单项改善 | ≥ 30% | D3D C-01；C 验收草案 | E2，待 G1 | 否 | 是 | `P` + `DC` + `CI`；G1 |
| G-E2-03 | C M1–M4 组合改善 | 每项 ≥ 20%，不得平均 | D3D C-02 | E2，待 G1 | 否 | 是 | `P` + `DC` + `CI`；G1 |
| G-E2-04 | C 轮廓 IoU / 质心误差 / 边缘保持 / 外观残差 / 变更比例 | IoU ≥ 0.98；质心 ≤ 0.5 px；边缘 ≥ 0.90；外观 S4/H4 ≤ 0.90×、其余 ≤ 1.05×；变更比例 ≤ 0.25 | D3D C-03…C-07 | E2，待 G1 | 否 | 是 | `P` + `DC` + `CI`；G1 |
| G-E2-05 | C 静态亮度 / 帧间变化 / 媒体内容 / 重复性 | T1 ≤ 输入 + 0.2 DN；T2 ≤ 输入 + 1.0 DN；MAE ≤ 2.0 DN、PSNR ≥ 40 dB；指标差 ≤ `1e-9` | D3D C-08…C-10 | E2，待 G1 | 否 | 是 | `P` + `DC` + `CI`；G1 |

**不得直接冻结：** 上表全部数值（30%/20%、0.98、0.5 px、0.90、0.25、+0.2 DN、+1.0 DN、2.0 DN、40 dB、`1e-9`）都是 E2 候选。G1 批准并记录生效 profile 前，只能报告测量值，不能给出 `PASS`。C 原型自检阈值（`defect_after ≤0.5`、`flicker_after ≤0.5`、`ghost_reduced <0.5×`、`appearance == clean`、`edge ±2%`、`outside ROI = 0`）也不是正式 C 验收标准。

### 5.5 必须经过 V 校准的门槛（E3）

| Gate ID | 指标 / 门槛 | 候选值 | 依据 | 当前状态 | 阻塞 P1 | 阻塞 P3 | 批准/执行 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G-E3-01 | A 受控 Trace 几何 | IoU ≥ 0.99；面积相对误差 ≤ 1%；平均边界距离 ≤ 0.5 px；最大边界距离 ≤ 1.0 px | D3D A-03；量化尺度与 DP epsilon | 初始候选，未在当前 Golden 上测量 | 否 | 是（若纳入 A 正式验收） | `CI` 校准；`DA` + `P` 批准 |
| G-E3-02 | A 渲染可见层 | 逐像素标签一致率 ≥ 0.995；轮廓 IoU ≥ 0.99 | D3D A-05；需固定 resvg 版本与颜色规则 | 初始候选，未校准 | 否 | 是（若纳入 A 正式验收） | `CI` 校准；`DA` + `P` 批准 |
| G-E3-03 | A 新夹具 SVG | canonical 语义相等；光栅 IoU ≥ 0.999 | D3D A-07；需独立 oracle | 初始候选，未校准 | 否 | 是（若纳入 A 正式验收） | `CI` 校准；`DA` + `P` 批准 |
| G-E3-04 | B 遮挡恢复 | 1 个观测内恢复率 ≥ 0.90；错误重识别 = 0；未恢复必须 `UNKNOWN` 且有原因 | D3D B-06；受控场景显式端点/重锚 | 初始候选，未在 H 上测量 | 否 | 是（若纳入 B 正式验收） | `CI` 校准；`DB` + `P` 批准 |

**V 校准规则：** 只用 Dev/Validation 校准，H 不参与选值；阈值取 V 集最差值按声明精度取整后加显式余量；余量类型与数值写入批准记录；若存在结构性失败，先修实现或移出支持域，不得用放宽阈值掩盖。H 封存后不得调整样本、区域、seed 或阈值。

### 5.6 尚无可靠依据的指标（E4）

| Gate ID | 指标 / 场景 | 现状 | 处理建议 | 阻塞 P1 | 阻塞 P3 | 批准 |
| --- | --- | --- | --- | --- | --- | --- |
| G-E4-01 | A 自然图像、抗锯齿边缘、复杂遮挡 | 无可靠真值与阈值 | 首期仅受控输入；自然图像标 E4，不设通过阈值 | 否（声明 out of scope） | 否（若 P3 不声称覆盖） | `P` + `DA` + `REV` |
| G-E4-02 | B 自动遮挡发现、开放场景或长时跨镜头重识别 | 生产无证据；研究仅人工重锚 | 不设自动指标；显式重锚单独审核；自动 re-ID 标 E4 | 否 | 否（若 P3 不声称覆盖） | `P` + `DB` + `REV` |
| G-E4-03 | B 自然视频 Failure Interval 容差 | 无经证实的容差；研究区间含端点 | 首期只做受控/已知日程精确；自然视频不设阈值 | 否 | 否（若 P3 不声称覆盖） | `P` + `DB` + `CI` |
| G-E4-04 | C 移动相机/对象空间配准、通用空间或时空 Inpainting | C 只支持固定相机同坐标供体；C7 只支持整数 VIEW_SPACE 平移 | 不设通过阈值；配准另立项；P3 遇到非恒等 Camera 则弃权/失败 | 否 | 否（若 P3 限定固定相机） | `P` + `DC` + `REV` |
| G-E4-05 | C 真实片泛化、C-M 通用 profile、跨平台留出结果 | 缺同候选 SHA 的留出与双平台证据 | 只报告测量值；正式通过前必须补留出与工具环境 | 否 | 是（若 P3 声称 C 泛化或 C-M 覆盖） | `P` + `DC` + `CI` + `REV` |

### 5.7 门禁批准决策

| Decision ID | 当前状态 | 现有规范 | 可选方案 | 推荐方案 | 影响范围 | 依赖任务 | 阻塞 P1 | 阻塞 P3 | 需要批准 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **G-01** 确认 E0/E1 对首期 profile 的适用性 | `已规范`，但 profile 适用性未逐项记录 | D3D §1.2/§9、QG P2/P3 | (a) 逐项记录“适用/不适用/仅原夹具”；(b) 默认全部适用；(c) 只记录不确认 | (a)。E0/E1 数值不变；只确认首期 profile 的适用范围与执行方式 | A/B/C 专项与 P3 验收 | CS-01、A-06、G-E0/E1 表 | 是（形式确认） | 是 | `P` + `DA` + `DB` + `DC` + `CI` |
| **G-02** E2 候选门槛的 G1 批准 | `DRAFT`；C 草案数值有开发证据，无正式留出 | D3D §5.3/§9、C-ACC | (a) G1 逐项批准并记录生效 profile；(b) 先用于开发诊断，不作 PASS；(c) 直接采用草案值 | (a) + (b)。G1 前只报告测量值；不得静默下调或更换区域；C 原型自检阈值不得挪用 | C 正式验收、P3 | G-E2 表、C G1、DQ-B2C-13 | 否 | 是 | `P` + `DC` + `CI` + `REV` |
| **G-03** E3 候选门槛的 V 校准 | `DRAFT`；初始候选未在 V 上校准 | D3D §1.5/§3.3/§4.3 | (a) 只用 D/V 校准，H 封存；(b) 直接用候选值；(c) 取消这些指标 | (a)。显式余量；H 前冻结；结构性失败先修实现；不得用放宽阈值掩盖 | A/B 正式验收、P3 | G-E3 表、CS-01、CI 夹具 | 否 | 是 | `CI` + `DA` + `DB` + `P` + `REV` |
| **G-04** E4 指标排除与支持域声明 | `无可靠依据` | D3D §1.2/§10、QG P3 | (a) 不设通过阈值，声明 out of scope；(b) 设临时阈值；(c) 用其他域结果替代 | (a)。报告中只列测量或“不适用”；若 P3 声称覆盖，则必须先补证据并重新评审 | P3 范围、对外声明 | G-E4 表、ITP | 否 | 条件（若 P3 声称覆盖） | `P` + `CI` + `REV` |
| **G-05** H 集封存方式与访问控制 | `DRAFT` | D3D §2.3/§7.3、QG | (a) 正式验收用离线封存；V 用封存 seed；(b) 全部封存 seed；(c) 仓库内公开 | (a)。`produce` 与 `score` 分离；生产 job 不持有真值和生成参数；首失败保留 | P3/P4 验收 | G-01…G-04、CI 环境 | 否 | 是 | `P` + `CI` + `REV` |
| **G-06** 阈值变更权限与首失败保留 | `DRAFT` | D3D §1.5/§7/§8、QG | (a) 策划批准；REVIEW 只审查证据；首失败长期保留；(b) CI_TEST 自行调整；(c) 允许看到 H 结果后调整 | (a)。变更记录指标 ID、公式版本、旧/新值、V/H SHA、批准人与原因；不得“跑到通过” | 所有正式阈值 | G-02/G-03、DL | 否 | 是 | `P` + `REV` + `CI` |
| **G-07** 固定工具与双平台媒体验证 | `DRAFT`；C 契约要求跨平台像素一致；当前无正式 C job | D3D §7.1/§7.2、C-PIPE §7、QG | (a) 固定 resvg/FFmpeg/ffprobe 版本与 SHA；Ubuntu + Windows 各跑；缺工具记 `BLOCKED`；(b) 单平台；(c) 允许近似工具替代 | (a)。缺工具不得用其他版本替代后声称通过；平台缺证据记 `BLOCKED` | C 媒体验收、P3 | CS-01、C G1、CI | 否 | 是 | `CI` + `DC` + `P` + `REV` |

### 5.8 明确不得冻结的候选阈值

以下项目在批准记录完成前**不得**写成正式门槛，也不得用于 `PASS`：

- A：`A-T3` 的 IoU ≥ 0.99、面积 ≤ 1%、平均边界 ≤ 0.5 px、最大边界 ≤ 1.0 px；`A-T5` 的标签 ≥ 0.995、IoU ≥ 0.99；`A-T7` 的光栅 IoU ≥ 0.999。
- B：`B-T4` 的平均 ≤ 0.5 px、最大 ≤ 1.0 px、覆盖 ≥ 0.95、IoU ≥ 0.99；`B-T6` 的 1 观测内恢复率 ≥ 0.90。
- C：30%、20%、IoU 0.98、质心 0.5 px、边缘 0.90、外观 0.90×/1.05×、变更比例 0.25、T1 +0.2 DN、T2 +1.0 DN、MAE 2.0 DN、PSNR 40 dB、重复性 `1e-9`。
- C 原型自检阈值：`defect_after ≤0.5`、`flicker_after ≤0.5`、`ghost_reduced <0.5×`、`appearance == clean`、`edge ±2%`、`outside ROI = 0`。这些只适用于 R1-002 原型 profile。

## 6. 阻塞与批准汇总

### 6.1 P1 前必须解除的项

**无条件 P1 阻塞（按本文推荐方案）：**

- A-01、A-02、A-03、A-04、A-05、A-06。
- DQ-B2C-01、DQ-B2C-02、DQ-B2C-03、DQ-B2C-04、DQ-B2C-05、DQ-B2C-06、DQ-B2C-08、DQ-B2C-09、DQ-B2C-11、DQ-B2C-12。
- CS-01、CS-02、CS-03、CS-04、CS-05、CS-06。
- G-01（确认 E0/E1 对首期 profile 的适用性）。

**条件 P1 阻塞：**

- DQ-B2C-07：若 P1 决定冻结 CDC 记录 15/16。
- DQ-B2C-10：若 P3-H 纳入首期 profile。
- DQ-B2C-13：不阻塞 P1 接口文本，但阻塞 P3-H 签收。
- G-02…G-07：不阻塞 P1 接口文本，但阻塞 P3/P4 签收。

### 6.2 P3 核心前必须解除的项

1. **A 侧**：A-01…A-06 全部批准，且首期 geometry/occurrence 规则写入 P1 profile。
2. **共源 Profile**：CS-01…CS-06 全部批准；首期尺寸、帧数、帧率、时基与坐标规则记录为候选并试跑。
3. **B→C 范围**：DQ-B2C-01 明确 P3 核心是否含 Hint；若不含，P3 核心只需冻结“Hint 不在首期 profile”这一排除决定。
4. **门禁**：G-01 完成；G-02…G-07 在 P3 签收前完成。E2/E3 阈值未批准/未校准的指标只能报告，不得用于 `PASS`。
5. **C 独立验收**：C 无 Hint、无 B、无 Document 的独立验收必须先通过；P3-H 不能替代。

### 6.3 建议表决顺序

```text
第一轮（P1 接口前置）
  CS-01/CS-03/CS-04/CS-05  ->  A-03/A-06  ->  A-01/A-02  ->  A-04/A-05
  ->  DQ-B2C-01/02/03/04/05/06/08/09/11/12  ->  CS-02/CS-06  ->  G-01

第二轮（P3 范围与门禁）
  DQ-B2C-07/10/13  ->  G-02/G-03/G-04  ->  G-05/G-06/G-07

第三轮（若批准 P3-H）
  DQ-B2C-02…13 的最终字段与 C G1 字段  ->  P3-H 专项夹具与负例
```

理由：先冻结“源帧/时间/坐标/occurrence”这些所有联接共用的键，再冻结 A 的几何边界，最后处理 B→C 的消费与门禁；否则 A/B/C 会各自按不同假设实现，返工成本更高。

### 6.4 批准矩阵（按角色）

| 决策组 | 主批准 | 共同签署 | 审查/记录 |
| --- | --- | --- | --- |
| A-01…A-06 | `P` | `DA`；涉及 B/C 的 A-03/A-05/A-06 加 `DB`/`DC` | `REV` 审查；`DOC` 记录 |
| DQ-B2C-01…13 | `P` | `DB` + `DC`；DQ-10/11/13 加 `CI` | `REV` 审查；`DOC` 记录 |
| CS-01…CS-06 | `P` | `DA` + `DB` + `DC`；CS-02/03/04/05 加 `CI` | `REV` 审查；`DOC` 记录 |
| G-01…G-07 | `P` | `CI`；域相关项加 `DA`/`DB`/`DC` | `REV` 审查 |
| 任何 Schema/公共 API/跨域契约变更 | 另立任务 | 不在本文件批准范围 | 必须走独立 spec/Schema/API 评审 |

### 6.5 批准记录模板

每条决策批准后，建议在 SVM_DECISION_LOG 或等价记录中补录：

```text
Decision ID:
决定: 接受 / 修改 / 拒绝
选择方案:
生效 profile / 版本:
依据文档 SHA:
批准角色:
批准日期:
影响条目:
未决条件:
```

未按此记录的决定，仍视为未批准。

## 7. 非目标与不声明

1. 不修改 `schema/svm-document-v0.1.schema.json` 或任何正式 Schema。
2. 不新增、修改或冻结 Core Operation、Change、Proposal Acceptor、`svm` CLI 或公共 API。
3. 不修改 [CROSS_DOMAIN_INTERFACE_CONTRACT.md](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md) 的任何记录、字段或规则。
4. 不修改 C 的正式契约、阈值、状态或导出格式；C7 mock Hint 不是 B 公共接口。
5. 不宣布 P1 或 P3 通过；不把“推荐方案”写成 `MUST`。
6. 不冻结 DOC-003D 的 E2/E3 数值；不把候选阈值用于正式 `PASS`。
7. 不声称当前 C 的 Motion 样本可以把 Motion Track 作为 repair 输入。
8. 不声称 B 已提供稠密光流、通用遮挡分类、自动重识别或全帧 warp。
9. 不声称 C 已具备移动相机修复或空间配准能力。
10. 不分配正式媒体类型、字段名、文件名或命名空间；文中逻辑名只用于评审。

## 8. 附录

### 8.1 DOC-003A 决策映射

| DOC-003A | 本文 | 说明 |
| --- | --- | --- |
| D-A1 Mask→Geometry 两阶段 | A-01 | 本文推荐两阶段。 |
| D-A2 转换层 | A-02 | 本文推荐 Artifact Processor 派生 + Adapter 提升。 |
| D-A3 像素采样约定 | A-03 | 本文推荐分层声明。 |
| D-A4 孔洞/嵌套/断开 | A-04 | 本文推荐沿用 S14。 |
| D-A5 触边/裁剪 | A-05 | 本文推荐标记并降级。 |
| D-A6 像素→Document 映射 | CS-05 | 并入共源 Profile。 |
| D-A7 occurrence 含 tick | A-06、CS-03 | 本文推荐两级身份。 |
| D-A8 B 是否消费 Mask | DQ-B2C-03 | 并入 B→C 允许清单。 |
| D-A9 对象级 Mask | 2.3 关联项 | 首期以 `(analysis, candidate)` 为对象引用。 |
| D-A10 Layer Candidate | 2.3 关联项 | 另立 A 接口切片。 |
| D-A11 单帧 Object Identity | 2.3 关联项 | 不进入 Document。 |
| D-A12 状态词汇 | A-05、CS-06 | 统一映射，不新增状态机。 |

### 8.2 DOC-003B 决策映射

| DOC-003B | 本文 | 说明 |
| --- | --- | --- |
| DQ-B2C-01 | DQ-B2C-01 | P3 核心是否含 Hint。 |
| DQ-B2C-02 | DQ-B2C-02 | 独立 Bundle。 |
| DQ-B2C-03 | DQ-B2C-03 | 同源观测证据允许清单。 |
| DQ-B2C-04 | DQ-B2C-04 | 坐标/变换/origin。 |
| DQ-B2C-05 | DQ-B2C-05 | tick/frame/PTS/occurrence。 |
| DQ-B2C-06 | DQ-B2C-06 | 状态/置信门槛归属。 |
| DQ-B2C-07 | DQ-B2C-07 | 遮挡/失败区间正式化。 |
| DQ-B2C-08 | DQ-B2C-08 | 重现身份。 |
| DQ-B2C-09 | DQ-B2C-09 | Track/Keyframe 禁止。 |
| DQ-B2C-10 | DQ-B2C-10 | Hint 摘要进入 run identity。 |
| DQ-B2C-11 | DQ-B2C-11 | OPTIONAL/REQUIRED。 |
| DQ-B2C-12 | DQ-B2C-12 | 移动相机范围。 |
| DQ-B2C-13 | DQ-B2C-13 | Hint 收益/危害评估。 |

### 8.3 DOC-003C 策划决策映射

| DOC-003C 策划签收项 | 本文 |
| --- | --- |
| 1. RGB8 主包或二值 FFV1 | CS-01 |
| 2. sRGB 解释、定点 Gray8、阈值/极性 | CS-02 |
| 3. 共同 occurrence 键、旧 ID 旁路、清单生产/校验方 | CS-03 |
| 4. 同网格限制与 Scene 映射 | CS-05 |
| 5. C 提示授权与弃权边界、缺源帧拒绝、失败输出 | CS-06 |
| 6. 负例必测集、平台、复现环境、P3/P4 签收口径 | G-05、G-07 |

### 8.4 DOC-003D 待决定问题映射

| DOC-003D | 本文 | 说明 |
| --- | --- | --- |
| D-01 H 集封存方式 | G-05 | 正式 G2/G3 离线封存；V 用封存 seed。 |
| D-02 A 是否纳入自然图像/抗锯齿 | G-E4-01 | 首期仅受控；自然图像 E4。 |
| D-03 A 渲染可见层是否纳入首期 | G-E3-02 | 先几何 topmost；渲染可见层作 E3 校准。 |
| D-04 B 研究型平移 profile 是否计入正式验收 | G-E2-01 | 仅研究；正式验收用受控光栅/矢量。 |
| D-05 遮挡恢复定义 | G-E3-04、DQ-B2C-08 | 现有架构只支持显式重锚/端点证据；自动重识别 E4。 |
| D-06 Failure Interval 自然视频容差 | G-E4-03 | 首期只做受控/已知日程精确。 |
| D-07 C 公式与区域最终版 | G-02 | G1 前用 D/V 校准；修订保留旧结果。 |
| D-08 C 的 H1–H5 与 C-M 片段选择 | G-05、G-E2-05 | 两者都需；任一缺失则 C 板块未通过。 |
| D-09 媒体工具与双平台 | G-07 | 建议双平台；缺工具记 BLOCKED。 |
| D-10 阈值批准与变更权限 | G-06 | 策划批准；REVIEW 只审查证据。 |
| D-11 指标展示精度与判定精度 | G-06 | 展示六位；判定用未舍入值。 |
| D-12 报告保留期与访问控制 | G-05、G-06 | 正式结果与首失败长期保留；真值按封存策略控制。 |

### 8.5 状态词汇对照

| 本文状态 | 对应现有词汇/位置 | 消费者行为 |
| --- | --- | --- |
| `REJECTED` | 结构/输入/来源错误 | 失败，不产生替代值。 |
| `ABSTAINED` | `insufficient_geometry` 等证据不足 | 明确记录原因，不建立身份/不产出 Track。 |
| `UNCERTAIN` | R0/S4 候选证据不足 | 不可用；不得升级为 `SUPPORTED`。 |
| `MISSING` | 计划 tick 无观测 | 显式声明；不是零运动。 |
| `UNKNOWN` | 缺失原因未知 | 不推断遮挡或出画。 |
| `UNAVAILABLE_GAP` | 声明缺口 tick | 不提供姿态/位移；不跨缺口插值。 |
| `FORBIDDEN_LINEAGE` | 干净参考/作者化 Document | 拒绝进入 repair。 |
| `ABSENT` | Hint 未提供 | 正常独立运行。 |

### 8.6 复核命令（只读）

本文件为文档任务，不修改代码。复核时可运行：

```powershell
git rev-parse HEAD
git status --short
python -m unittest discover -s tests -v
```

若只需复核本文引用路径与文档一致性，可检查：

```powershell
Get-ChildItem docs/planning, docs/program, docs/reviews, docs/visual-reconstruction
```
