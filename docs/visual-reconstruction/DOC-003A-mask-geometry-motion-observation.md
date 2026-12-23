# DOC-003A · Mask → Geometry → Motion Observation

SVM-DOC-003A · 2026-12-02 · DOCUMENTATION 独立评审材料。基线 `f4365ffe3f677f88f326d811168e4e6d2779d852`。

本材料只做技术调查与**逻辑接口提案**，不修改 Document Schema、Core、公共 API，也不冻结任何接口。文中的"建议""宜"不是现行规范条款；现行语义一律以所列 spec、实现和测试为准。任何后续接口都必须经过独立 spec、Schema（如涉及）和可执行测试评审。

---

## 0. 结论摘要

1. **仓库中不存在通用的 Mask → Geometry 契约。** 现有三条相关路径彼此独立：Bitmap Trace 从 PNG 直接产出 `CreatePath → PathToPolygon`；OpenCV 分析产出帧级二值 Mask 与连通域统计，但不产出轮廓/几何；受控光栅观测只对显式选中的、无孔洞的单一成分产出有序地标**证据**。另有 POP（token 图元）与 SVG（路径）两条几何观测来源，均不消费 Mask。
2. **Mask digest 与 AABB 都不是 Geometry。** `component_digest` 是 bbox 相对像素坐标的 SHA-256，平移不变；AABB 是半开像素范围。现有实现没有把它们当作填充区域或轮廓，消费者也不得如此解释。
3. **像素坐标与 Document 坐标没有显式映射记录。** Bitmap Trace 把位图像素坐标直接写进 `CreatePath.d`；Document 根没有 canvas/viewBox 字段；SVG `viewBox` 只记录在 Reference 的 `import_metadata`；渲染 `--view-box` 只是导出选项。
4. **Frame Occurrence 的联接依赖各 producer 私有的 observation ID，规则不统一。** 光栅和 SVG@0.2 把 `tick` 纳入 ID；POP 与 SVG@0.1 不纳入，且要求两个源 Artifact ID 不同，因此同一内容 Blob 无法作为两个 tick 的两个 occurrence 使用。
5. **Motion 侧是分层消费。** R0 只使用 `bounds`、`fill`、`primitive_type`，显式忽略 v0.2 几何；S0 复制 R0 的 bounds 中心位移；只有 S4 才消费 `ordered-landmarks` 与 `rotation_symmetry`。因此"AABB 相似"不能证明旋转或等比缩放。
6. **来源关系是 descriptor 链加接受时重算，不是摘要相等。** 相同 Mask 字节可来自不同源；相同 digest 可在不同位置；只有完整 descriptor、候选 ID、tick 和 policy 链才能重建来源。
7. **拒绝与弃权必须分层。** 结构/输入错误 fail closed；证据不足输出 `UNCERTAIN`；缺失是显式声明，不是零运动或占位几何。

### 七个问题的状态速览

| # | 问题 | 现状 | 主要缺口 |
| --- | --- | --- | --- |
| 1 | Mask 如何转为有明确几何含义的 Geometry | 只有三条特化路径，没有通用契约 | 无"对象 Mask → 闭合多边形/孔洞"的显式转换；Mask 是帧级而非对象级 |
| 2 | 孔洞、嵌套岛、断开轮廓、边缘像素 | Trace 有轮廓树与 fill_rule；受控光栅要求无孔单轮廓 | 像素采样约定不统一；边缘裁剪成分未定义 |
| 3 | 像素坐标与 Document 坐标 | Trace 隐式等同；SVG viewBox 仅在 import 元数据 | 无版本化坐标变换记录；无 canvas 字段 |
| 4 | Geometry 如何关联 Frame Occurrence | observation ID + frame `tick` | producer 规则不一致；无统一 occurrence 记录；批量两帧结构 |
| 5 | Motion Observation 消费哪些几何信息 | R0 bounds/fill/type；S4 landmarks+symmetry | 消费字段未在证据中显式声明；AABB 易被误读 |
| 6 | 如何保留 Artifact/Mask/Geometry/Observation 来源 | descriptor 链 + 接受时重算 + 关系边 | 对象级 Mask 缺失；视频容器来源只在 manifest sidecar |
| 7 | 无法可靠转换时如何拒绝或弃权 | 各 Adapter fail closed；R0/S4 分级弃权 | 缺统一状态词汇；缺边界/裁剪与跨 producer 规则 |

---

## 1. 范围、基线与证据等级

### 1.1 调查范围

本材料覆盖 A 领域单帧结构（Mask、Geometry、Observation）及其向 B 领域 Motion Observation 的交接，重点核对以下规范与实现：

- [spec/12 PathToPolygon](../../spec/12-path-to-planar-geometry.md)
- [spec/13 Bitmap Trace Adapter](../../spec/13-bitmap-trace-adapter.md)
- [spec/14 Structured Trace Components](../../spec/14-structured-trace-components.md)
- [spec/16 OpenCV Artifact Analysis](../../spec/16-opencv-artifact-analysis.md)
- [spec/17 Component Promotion](../../spec/17-component-promotion.md)
- [spec/18 Structural Relations](../../spec/18-structural-relations.md)
- [spec/35 Temporal Correspondence](../../spec/35-temporal-correspondence.md)
- [spec/41 Geometry-aware Similarity Motion](../../spec/41-geometry-aware-similarity-motion.md)
- [spec/53 Repeated-Frame Occurrences](../../spec/53-repeated-frame-observation-occurrences.md)
- [spec/56 Controlled Raster Observations](../../spec/56-controlled-raster-observations.md)
- [spec/59 Deterministic Video Frame Ingestion](../../spec/59-deterministic-video-frame-ingestion.md)
- [spec/62 Keyframe Candidate Inference](../../spec/62-keyframe-candidate-inference.md)

辅助核对：[spec/00](../../spec/00-svm-core-model.md)、[spec/01](../../spec/01-invariants.md)、[spec/02](../../spec/02-document-format-v0.1.md)、[spec/05](../../spec/05-system-boundaries.md)、[spec/08](../../spec/08-svg-renderer.md)、[spec/19](../../spec/19-layerpeeler-output-adapter.md)、[spec/20](../../spec/20-layerd-output-adapter.md)、[spec/27](../../spec/27-pop-structure-reconciliation.md)、[spec/28](../../spec/28-conservative-group-candidates.md)、[spec/29](../../spec/29-explicit-group-promotion.md)、[spec/42](../../spec/42-pop-geometry-observations.md)、[spec/45](../../spec/45-svg-geometry-observations.md)、[spec/55](../../spec/55-conservative-sparse-observations.md)、[spec/61](../../spec/61-r2-multi-gap-sparse-evidence.md)。

### 1.2 不在本材料范围

- 不修改 `schema/svm-document-v0.1.schema.json`。
- 不新增/修改 Core Operation、Change、Proposal Acceptor 或公共 API。
- 不实现 Adapter、不新增依赖、不改测试。
- 不讨论 C 领域修复算法，仅保留其 Mask/ROI 证据角色。
- 不决定首期产品范围，只列出待策划决定。

### 1.3 证据等级

| 等级 | 含义 | 本材料用法 |
| --- | --- | --- |
| IMPLEMENTED | 有源码与行为测试 | 描述为"现有实现" |
| SPEC_ONLY | 只有规范，无对应可执行路径 | 描述为"规范要求/建议" |
| GAP | 规范与实现均未覆盖，或两者不一致 | 列入缺口与待决定 |

---

## 2. 概念边界：先把四个"Geometry"分开

现有仓库中 "geometry" 出现在多个层级。评审时必须区分，否则会把摘要、范围或证据误当成可渲染几何。

| 概念 | 载体 | 现行语义 | 是否可渲染 | 关键依据 |
| --- | --- | --- | --- | --- |
| Mask support domain（G0） | 二值 PNG Artifact | 像素支持域：0 背景 / 255 前景；整帧尺寸 | 否 | [spec/16](../../spec/16-opencv-artifact-analysis.md) |
| Geometry evidence（G1） | DerivedArtifact / ReferenceArtifact 中的 `polygon_set` 或 `ordered-landmarks` | 生产者对几何的声明，带 policy 与 provenance | 否（未绑定 Entity） | [spec/12](../../spec/12-path-to-planar-geometry.md)、[spec/41](../../spec/41-geometry-aware-similarity-motion.md) |
| Document Geometry（G2） | `CreatePath.d` + `PathToPolygon` 输出绑定 | 已接受的构造定义；求值得 canonical `polygon_set` | 是 | [spec/02](../../spec/02-document-format-v0.1.md)、[spec/12](../../spec/12-path-to-planar-geometry.md) |
| Observation Geometry（G3） | `svm-primitive-observations-0.2` 的 `geometry` | 有序地标 + 旋转对称性，供 S4 拟合 | 否 | [spec/41](../../spec/41-geometry-aware-similarity-motion.md)、[spec/45](../../spec/45-svg-geometry-observations.md) |
| Bounds descriptor | 观察中的 `bounds` | 轴对齐范围；用于 R0 匹配、S0 中心位移 | 否 | [spec/35](../../spec/35-temporal-correspondence.md) |
| Mask digest | `sha256:<pixel-set>` | bbox 相对前景像素集合摘要；平移不变 | 否 | [spec/16](../../spec/16-opencv-artifact-analysis.md) |

**不变量（建议，未冻结）：**

- 任何记录不得仅凭 `component_digest`、Mask blob ID 或 AABB 断言"这是对象的真实几何"。
- AABB 只能以 `bounds` 角色出现；不得命名为 `geometry`、`contour` 或 `polygon`。
- Observation geometry 与 Document geometry 不得互相替代：前者是证据，后者是已接受构造。
- 单帧 Object Identity 不是 Temporal Identity；两者之间只能通过显式接受建立绑定。

---

## 3. 现有实现盘点

### 3.1 总表

| 路径 | 输入 | 几何产物 | 坐标/采样 | 进入 Document | 规范/实现/测试 |
| --- | --- | --- | --- | --- | --- |
| Bitmap Trace | 不透明 PNG Reference（≤32 MiB、≤16 MP） | Potrace Bézier 闭合路径 → `CreatePath` → `PathToPolygon` → `polygon_set` | 位图像素坐标，直接作为路径坐标；无半像素偏移声明 | 是：Entity、Operation、binding、Style、Render Stack | [spec/13](../../spec/13-bitmap-trace-adapter.md) · [bitmap_trace.py](../../svm/adapters/bitmap_trace.py) · [test_bitmap_trace_adapter.py](../../tests/test_bitmap_trace_adapter.py) |
| Structured Trace Components | 同上 | 每个顶层 contour-tree 根一个 compound path（含孔洞/嵌套岛） | 同上 | 是：一次 `AppendSceneFragmentChange` | [spec/14](../../spec/14-structured-trace-components.md) · [test_structured_trace_components.py](../../tests/test_structured_trace_components.py) |
| Entity Reconciliation | 已接受 trace Entity 范围 + 新 PNG | 重新 trace 后替换受控范围 | 同上 | 是：`ReplaceSceneFragmentChange` | [spec/15](../../spec/15-entity-reconciliation.md) · [bitmap_reconcile.py](../../svm/adapters/bitmap_reconcile.py) |
| OpenCV Analysis | 8-bit opaque gray8 PNG | **无几何**：帧级二值 Mask + 连通域统计 | 像素索引；bounds 半开 | 否：仅 Artifact 引用 | [spec/16](../../spec/16-opencv-artifact-analysis.md) · [opencv_analysis.py](../../svm/adapters/opencv_analysis.py) |
| Component Promotion | 已接受 component-analysis JSON | **无几何**：中性 Region Entity + `PromotedComponent` provenance | 仅 bounds | 是：Entity（非渲染），并物化 `structural_relations` | [spec/17](../../spec/17-component-promotion.md)、[spec/18](../../spec/18-structural-relations.md) · [component_promotion.py](../../svm/adapters/component_promotion.py) |
| Controlled Raster Observations | 恰好两个已接受 analysis 选择 + 显式 component/tick（两 occurrence 可共享同一 Artifact） | `ordered-landmarks`（单一无孔轮廓） | 像素中心；无半像素偏移、无 DPI、无 y 翻转 | 否：Reference Artifact 证据 | [spec/56](../../spec/56-controlled-raster-observations.md) · [raster_geometry_observations.py](../../svm/adapters/raster_geometry_observations.py) |
| POP Geometry Observations | 两个 POP output Artifact + prefix | `ordered-landmarks`（矩形四角 / 椭圆四轴点） | POP canvas 坐标；像素中心覆盖另由 Q 定义 | 否：Reference Artifact 证据 | [spec/42](../../spec/42-pop-geometry-observations.md) · [pop_geometry_observations.py](../../svm/adapters/pop_geometry_observations.py) |
| SVG Geometry Observations | 两个 SVG Reference + 显式 shape ID | `ordered-landmarks`（闭合多边形路径） | SVG viewBox 坐标 | 否：Reference Artifact 证据 | [spec/45](../../spec/45-svg-geometry-observations.md)、[spec/53](../../spec/53-repeated-frame-observation-occurrences.md) · [svg_geometry_observations.py](../../svm/adapters/svg_geometry_observations.py) |
| Video Ingestion | 严格 AVI/FFV1（≤32 MiB、≤256 帧） | 每帧 canonical 0/255 PNG + manifest occurrence | 有理 FPS → 整数 tick；像素保持源极性 | 否：manifest 是输入 sidecar | [spec/59](../../spec/59-deterministic-video-frame-ingestion.md) · [video_ingestion.py](../../svm/video_ingestion.py) |
| LayerPeeler | 外部 run manifest + 层 SVG | 普通 SVG 几何 | 层 SVG 坐标 | 是：Entity/Operation/Style/Render Stack | [spec/19](../../spec/19-layerpeeler-output-adapter.md) |
| LayerD | 外部 RGBA 层 + 分析证据 | **无几何**：中性 Region | 仅层证据 | 是：Entity（非渲染） | [spec/20](../../spec/20-layerd-output-adapter.md) |
| POP Structure | 已接受 POP 场景 | full/topmost 覆盖 mask、coverage 证据 | 像素中心 `(x+0.5,y+0.5)` | 否：证据引用；不改 Render Stack | [spec/27](../../spec/27-pop-structure-reconciliation.md) |

### 3.2 关键实现事实

1. **Mask 是帧级的，不是对象级的。** `analyze_png` 输出整帧 `mask`、`labels` 和逐成分统计；`_encode_mask_png` 只编码整帧 mask。受控光栅在内存中构造 `selected = labels == label`，但不产出对象级 Mask Artifact。对象身份实际是 `(analysis_artifact_id, candidate_id, component_digest)`。
2. **`component_digest` 是平移不变摘要。** `_component_digest` 先绑定 bbox 宽高，再哈希 bbox 相对坐标。因此相同形状在不同位置可得到相同 digest；digest 不能替代位置、候选 ID 或 provenance。
3. **Trace 与 OpenCV 的边界约定不同。** Potrace 沿像素边界追踪；OpenCV `findContours` 返回边界像素中心，再经 `approxPolyDP(epsilon=1.0)` 简化。规范没有声明两者是否应对齐，也没有统一的半像素规则。
4. **受控光栅是严格的闭集。** 要求恰好一个无孔、非退化轮廓；面积 ≥ 256 像素；3–32 个顶点；每条边 ≥ 8 像素；最长边与次长边差 > 4 像素。孔洞、嵌套岛、断开轮廓、过小成分全部拒绝，不产出占位几何。
5. **观测 Artifact 是两帧批量，不是单帧记录。** `frames[]` 内每帧只含 `tick` 和 `primitives[]`；没有独立的 Frame Occurrence 记录，也没有 `canvas` 变换。
6. **Observation artifact 使用 REFERENCE kind。** 它表示"已接受的不可变快照"，不是 Runtime Value；来源由 descriptor + 接受时重算验证。
7. **R0 只读三样东西。** `_signals` 只使用 `bounds`、`fill`、`primitive_type`；v0.2 `geometry` 仅被校验，不参与评分。
8. **S4 才读地标。** 只有 `ordered-landmarks` 与 `rotation_symmetry` 进入相似性拟合；v0.1 bounds-only 观测明确得到 `insufficient_geometry`。
9. **视频帧与二值 Mask 共用同一编码器。** `canonical_frame_png` 直接复用 `_encode_mask_png`；字节相同不代表角色相同，角色由 descriptor/provenance 决定。
10. **LayerPeeler 不是 Layer Candidate。** LayerPeeler 接受的是外部 run 的完整层 SVG 快照，按既有 spec/19 归一化为普通 Entity/Operation/Style/Render Stack；这是显式接受的外部输出，不是候选推断。LayerD、POP coverage、OpenCV Region 和 Group Candidate 均不自动进入 Render Stack。

---

## 4. 逐项回答

### Q1. Mask 如何转换为具有明确几何含义的 Geometry？

**现有答案：没有通用转换；只有三条特化路径。**

| 路径 | 做了什么 | 产出层级 | 明确几何含义 |
| --- | --- | --- | --- |
| Bitmap Trace | Adapter 内部阈值化 PNG，Potrace 输出闭合 Bézier，写入 `CreatePath.d`，再显式 `PathToPolygon` | Document Geometry（G2） | 有：路径坐标 + `tolerance` + `fill_rule` + canonical `polygon_set` |
| OpenCV Analysis | 阈值化得到帧级 Mask、连通域统计、digest | Mask（G0）+ 统计 | 无：不产出轮廓或填充区域 |
| Controlled Raster | 选中成分 → `findContours` → 近似 → 规范化 → 有序地标 | Observation Geometry（G3） | 有但受限：像素中心折线，仅无孔单轮廓，仅作运动证据 |
| Component Promotion | 只提升统计证据为 Region | 语义对象（无几何） | 无：显式声明"不创建几何 Operation" |

**关键结论：**

- 按现行边界，Mask→Geometry 不宜做成 Core Operation。Mask 是 Artifact，不是 Runtime Value；[spec/05 §4–6](../../spec/05-system-boundaries.md) 要求 Operation 消费已接受定义与 Value，并要求 Adapter 不得把 Artifact 提升为 Runtime Value。若强行做成 Operation，就必须引入 Artifact 支撑的输入 Value 或让 evaluator 访问 Artifact store，这会扩张当前模型；本材料不建议。因此 Geometry 转换应停留在 Adapter / Artifact Processor 边界。
- 不能把 `component_digest` 或 AABB 当作"几何已经转换成功"的证据。它们分别是像素集合摘要和范围描述。
- 若未来需要"对象 Mask → 可编辑填充几何"，建议采用**两阶段**（未冻结）：
  1. **Geometry Evidence**：Mask Adapter 产出 canonical `polygon_set`（外环 + 孔洞 + fill_rule）或 `ordered-landmarks`，带完整来源与 policy；接受只附加 Artifact 引用，不创建 Entity。
  2. **Explicit Promotion**：用户显式选择证据，经单独 Change 物化 `CreatePath + PathToPolygon`、Entity 和输出绑定；默认**不进入 Render Stack**，是否进入由显式参数/决定控制。
- 该两阶段与现有 OpenCV→Region、Group Candidate→Group 的"证据→显式提升"先例一致；也避免 Trace 路径中"接受即渲染"的默认行为被复制到 Mask 路径。

**替代方案（供评审）：** 直接由一个 Adapter Proposal 同时产出 `CreatePath + PathToPolygon`（与 Bitmap Trace 相同）。优点是路径短、复用现有 Change；缺点是无法先审查几何再决定是否进入 Document。两种方案都需要新增/复用 Change，且都必须保留"接受才生效"。

### Q2. 如何处理孔洞、嵌套岛、断开轮廓和边缘像素？

**已有规范语义（Trace 路径）：**

- **孔洞与嵌套岛**：按 Potrace contour tree 分组，顶层根及其全部后代归入同一 compound-shape Entity；孔洞和"孔洞中的填充岛"都保留在同一 Entity 的多 subpath 中。Golden F.1 固定了 outer + hole + island = 一个 Entity。
- **断开轮廓**：每个顶层 contour-tree 根生成独立 Entity，独立 `CreatePath → PathToPolygon` 链；组件按 `(min_y, min_x, max_y, max_x, canonical_d)` 全序排序，后缀 `-0000` 起；一次性原子接受。
- **拓扑判定**：`PathToPolygon` 把所有 subpath 放进同一平面排列，按 `nonzero`/`evenodd` 分类有界面；不逐个 subpath 猜测外环/孔。
- **退化**：空段、重复点、共线、非有限坐标、少于三个不同顶点、非正面积全部拒绝；不会静默丢弃。

**受控光栅路径的相反选择：**

- 只接受**恰好一个无孔轮廓**；任何孔洞、嵌套岛、多个轮廓都拒绝。原因是 S4 需要"每个地标索引在两帧中含义相同"的简单多边形，而不是一般填充拓扑。
- 该限制是有意的，不应被解释为"孔洞不支持"；它只说明该观测 producer 的闭集。

**边缘像素：现有约定不一致，需决定。**

| 约定 | 使用位置 | 含义 | 后果 |
| --- | --- | --- | --- |
| 像素边界 | Potrace | 前景像素视为闭合单位方格，路径沿方格边界 | 与 Mask 覆盖面积一致 |
| 像素中心 | OpenCV `findContours` | 轮廓点是边界像素中心 | 相对覆盖区域整体内缩约半像素 |
| 像素中心覆盖 | POP Structure | 采样 `(x+0.5,y+0.5)` 判定覆盖 | 与光栅化语义一致，但与轮廓折线不同 |
| 半开 bounds | OpenCV analysis | `[min_x,min_y,max_x+1,max_y+1)` | 宽度等于像素数，不等于中心点跨度 |

规范已经承认"contour points describe boundary pixel centers, so their maxima differ from the exclusive analysis bounds"（[spec/56](../../spec/56-controlled-raster-observations.md)），但没有把该差异编码进观测记录。R0 又把 bounds 当连续范围计算中心与面积，因此跨 producer 比较时存在 **1 像素级语义漂移**，当前没有 `bounds_basis` 字段来声明。

**建议（未冻结）：**

- 为每个几何 producer 显式记录 `sample_convention`：`pixel-edge`、`pixel-center` 或 `pixel-area`。
- Mask 派生的**Document 填充几何**宜采用 `pixel-edge`（前景像素 = `[x,x+1]×[y,y+1]`），以保证 `polygon_set` 与 Mask 覆盖一致。
- Mask 派生的**运动观测地标**可继续用 `pixel-center`，但必须在 policy identity 中声明，且不得与 Document 几何混用。
- 对触边/裁剪成分，当前实现既不拒绝也不标记。需要决定：拒绝、标记 `clipped` 并降级，还是保留但禁止用于旋转/缩放证据。

### Q3. 像素坐标与 Document 坐标如何对应？

**现有事实：**

- Document 根没有 canvas、width、height 或 viewBox 字段（[spec/02](../../spec/02-document-format-v0.1.md)）。Document Geometry 只是一组坐标。
- Bitmap Trace 直接把位图像素坐标写成路径坐标；spec/13 只说"Coordinates are bitmap pixel coordinates and do not depend on DPI, viewport, or zoom"，没有定义像素到 Document 的仿射映射。
- SVG Import 校验并把 `viewBox` 记录到 Reference 的 `import_metadata`，但不创建 Entity transform，也不把 viewBox 变成 Document 级画布（[spec/10 §5](../../spec/10-svg-import-adapter.md)）。
- SVG Renderer 的 `width/height/viewBox` 是导出选项，不写回 Document（[spec/08 §6](../../spec/08-svg-renderer.md)）。
- 光栅观测明确"image origin upper left, x right, y down; no half-pixel shift, DPI conversion or y flip"（[spec/56](../../spec/56-controlled-raster-observations.md)）。
- POP 固定 256×256 canvas；coverage 用像素中心。

**结论：** 当前"像素坐标 = Document 坐标"是**约定**，不是记录下来的映射。跨域契约中的逻辑记录 6（Coordinate Transform）已提出，但尚未实现，也没有字段级 contract。

**建议（未冻结）的逻辑记录：**

```text
CoordinateSpace
  kind: raster-pixel | svg-viewbox | pop-canvas | document
  size: [width, height]            # raster/pop 为整数；document 可省略
  origin: upper-left
  axes: x-right, y-down
  unit: pixel | document-unit
  sample_convention: pixel-edge | pixel-center | pixel-area
  transform: [a, b, c, d, e, f] | null   # 仅当空间不同；需要逆变换时必须可逆
  clip: [x0, y0, x1, y1] | null
  rounding: none | .12g
  policy_identity: <versioned string>
```

要求：

- 变换、采样原点、方向、裁剪、取整全部参与 producer/policy identity；改变任一项必须改变 observation/Geometry Artifact ID。
- 禁止隐式 DPI、y 翻转、半像素偏移或"按图像宽度自动缩放"。
- Document 若未来需要 canvas，应作为独立 Schema 变更评审；本材料不建议现在加入。

### Q4. Geometry 如何关联具体 Frame Occurrence？

**现有做法：observation ID + frame `tick`，但规则由各 producer 自定。**

| Producer | observation ID 输入 | 是否含 tick | 重复内容在两个 tick 的表现 |
| --- | --- | --- | --- |
| Controlled Raster | source PNG ID + tick + component ID + raster policy + analysis options | 是 | 两个不同 occurrence ID，合法 |
| SVG @0.2 | source SVG ID + tick + shape ID + policy | 是 | 两个不同 occurrence ID，合法（spec/53） |
| SVG @0.1 | source SVG ID + shape ID + policy | 否 | producer 要求两个源 ID 不同；同一 Blob 不能作为两帧来源 |
| POP @0.1 | source POP output ID + primitive index + policy | 否 | producer 要求 source/target output 不同；同一 Blob 不能作为两帧来源 |

`read_primitive_observations` 要求两个 frame 内所有 `observation_id` 全局唯一。POP/SVG@0.1 的 producer 又要求两个源 Artifact ID 不同，因此同一内容 Blob 不能表达为两个 tick 的 occurrence；这与 [spec/53](../../spec/53-repeated-frame-observation-occurrences.md) 已为 SVG 建立的 content/occurrence 分离原则不一致，但 POP 尚未升级 policy。

**另外两个结构性问题：**

1. **批量两帧。** `svm-primitive-observations-0.2` 固定 `frames` 长度为 2（R0 要求）。A 若逐帧产出，B 必须两两配对；N 帧需要 O(N) 个相邻对或更多组合，没有统一的 per-occurrence Artifact。
2. **没有 Document 级 occurrence 记录。** occurrence 只存在于 observation provenance 或 video manifest sidecar。Document 只有 PNG 引用；单独打开 Document 无法还原视频容器来源（[spec/59](../../spec/59-deterministic-video-frame-ingestion.md) 明确不虚构该链接）。

**建议（未冻结）的统一 occurrence 规则：**

```text
OccurrenceRef
  source_artifact_id      # 内容寻址的源帧/视频/场景
  tick                    # 整数 tick，必填
  timebase                # ticks_per_second（若跨域需要）
  local_selector          # component_id / shape_id / primitive_index
  producer_policy_id      # 生产 occurrence 的 policy
  occurrence_id = SHA-256(canonical(source_artifact_id, tick, local_selector, producer_policy_id))
```

- `tick` 必须始终参与 occurrence ID，即使像素内容相同。
- observation ID 再由 `(occurrence_id, primitive/geometry selector, geometry policy)` 派生；这样 content 与 occurrence 分离，重复帧、共享帧、跨容器同内容都能区分。
- 旧 POP/SVG@0.1 ID 不得重解释；若需要重复内容支持，应新开 policy 版本，照 spec/53 的做法。

### Q5. Motion Observation 应当消费哪些几何信息？

**现有消费链：**

```text
primitive observation
  ├─ bounds + fill + primitive_type ──> R0 correspondence（只做假设）
  │                                        └─ SUPPORTED 候选 → 显式 R1 → Temporal Identity
  ├─ R0 displacement（bounds 中心差） ──> S0 translation evidence
  └─ ordered-landmarks + symmetry ─────> S4 rotation / uniform-scale evidence
                                           └─ S5A/S5B / spec 62 / Track authoring
```

| 消费者 | 使用的字段 | 明确不使用的字段 | 弃权/失败 |
| --- | --- | --- | --- |
| R0 | `bounds`、`fill`、`primitive_type` | v0.2 `geometry`、Mask、digest | 非互最佳/边距不足 → `UNCERTAIN`；低分 → `REJECTED` |
| S0 | R0 `displacement` | 几何、面积、digest | 无 R0 支持 → 不产出 |
| S4 | `ordered-landmarks`、`rotation_symmetry` | bounds 宽高、面积、AABB | 缺几何/数量不等/退化 → `UNCERTAIN`；反射/非均匀 → `REJECTED` |
| S5A/S5B | S4 scale 证据 + 显式绑定 | Mask digest | 无绑定/不支持 → 拒绝 |
| spec 62 | S0/S4 区间 | 未观测 tick | 缺口/不完整链 → 拒绝 |
| R1 | `(tick, observation_id)` + SUPPORTED 候选 | digest、AABB | 冲突/非支持 → 原子拒绝 |

**建议的最小消费契约（未冻结）：**

1. Motion Observation 必须能回答"这条证据用了哪些几何字段"。R0 证据宜记录 `used_fields: ["bounds","fill","primitive_type"]`；S4 证据必须记录 `source_geometry_artifact_id` 与 landmark 对应关系。
2. **AABB 变化不得作为旋转或缩放证据。** 只有地标拟合可以；这条已在 spec/41 写明，应在跨域记录中重复声明。
3. **Mask digest 不进入 R0/S4 评分。** 它可以作为可选来源引用，但不能作为匹配或几何依据。
4. **几何不足时弃权，不回退到 bounds。** v0.1 观测在 S4 中必须是 `UNCERTAIN(insufficient_geometry)`。
5. **对象身份与运动身份分离。** A 的 `local_object_id` 只在 occurrence 内有效；R1 之前不得用于 Track、Group 绑定或跨帧合并。

### Q6. 如何保留 Artifact、Mask、Geometry 和 Observation 的来源关系？

**现有来源链（Raster 支路）：**

```text
PNG ReferenceArtifact (blob hash = pixels only, provenance empty for video frames)
  └─ OpenCV Analysis Proposal
       ├─ DerivedArtifact(binary mask PNG, svm-binary-mask-png@0.2)
       └─ DerivedArtifact(component analysis JSON, svm-component-analysis-0.2)
             ├─ source_artifact_id + source_content_hash
             ├─ binary_mask_artifact_id
             └─ threshold/polarity/connectivity + engine versions
                   └─ RasterGeometryObservation Proposal
                        ├─ ReferenceArtifact(primitive observations v0.2)
                        │    provenance.source_occurrences:
                        │      source_png_artifact_id, analysis_artifact_id,
                        │      mask_artifact_id, component_id/digest, tick,
                        │      analysis options, contour policy
                        └─ Change: AttachRasterGeometryObservationsChange
                             (observation ref + exact source refs + occurrences + policy)
                                  └─ R0 evidence (source_artifact_id, candidate/inference IDs)
                                       └─ R1 Temporal Identity (tick, observation_id)
                                            └─ S0/S4 → Binding → Track provenance
```

**必须保持的性质：**

- **Blob 身份只由字节决定。** Mask PNG 的条块文本只写 `SVMArtifact=binary-mask-v0.2`，不写源 ID；相同像素不同来源共享 Blob ID。
- **来源必须走 descriptor 链。** 分析 JSON 的 `source_artifact_id`、`binary_mask_artifact_id`、provenance `parameters` 与 observation `source_occurrences` 共同构成链；任一环缺失或漂移都拒绝。
- **接受时重算。** Raster 的 Change verifier 会重新运行 `derive_raster_observations`，逐字节比较 payload 与 provenance；只有摘要相等不够。
- **摘要不能定位。** `component_digest` 平移不变；Mask Blob 可跨来源共享；二者都不能单独证明"这个 Mask 属于这个对象/这一帧"。
- **容器来源是 sidecar。** 视频 manifest 记录 video ID、源索引、有理时间戳、tick、PNG ID、occurrence ID；Document 只保留 PNG 证据，不虚构容器链接。

**缺口：**

1. 没有对象级 Mask Artifact。当前只有帧级 Mask + 候选统计；若 A 要交付"单对象 Mask"，需要新增派生对象 Mask 或明确以 `(analysis, candidate)` 作为对象 Mask 引用。
2. 没有统一 `FrameOccurrence` 记录；各 producer 在自己的 provenance 里记录，字段名不同。
3. 没有 `bounds_basis`；跨 producer 的 bounds 语义不可直接比较。
4. 没有把 "Mask→Geometry evidence" 的身份规则固定下来；未来新增时不能复用现有 observation ID 规则。

### Q7. 无法可靠转换时如何拒绝或弃权？

**现有分层：**

| 情形 | 现有行为 | 依据 |
| --- | --- | --- |
| 非 gray8 / 有 alpha / 非 PNG | 拒绝 | spec/16、spec/13 |
| 尺寸/大小超限 | 拒绝 | spec/13、16、59 |
| 阈值/极性/连通性非法 | 拒绝 | spec/16 |
| 分析的源、Mask、JSON 链不一致 | 拒绝（接受时重算） | spec/16、56 |
| 选中的成分不存在/不唯一 | 拒绝 | spec/56 |
| 成分有孔洞 / 多轮廓 / 嵌套岛 | 拒绝（受控光栅） | spec/56 |
| 面积 < 256 / 顶点不在 3–32 / 边 < 8 / 最长边不唯一 | 拒绝 | spec/56 |
| 非纯色前景或非单一背景（多于两个灰度值） | 拒绝 | spec/56 |
| 两帧尺寸不同 | 拒绝 | spec/56 |
| 观测 ID 重复 / tick 非增 | 拒绝 | R0 reader |
| R0 非互最佳或边距不足 | `UNCERTAIN`，不建立身份 | spec/35 |
| S4 缺几何 / 地标数不等 / 退化 | `UNCERTAIN`，不产出旋转 | spec/41 |
| S4 反射 / 非均匀 / RMS > 0.02 | `REJECTED` | spec/41 |
| 声明缺口 | 仅显式策略允许端点桥接；Keyframe Candidate 不得跨缺口 | spec/55、61、62 |
| 无观测 | `UNKNOWN`/失败区间，不补零运动 | spec/55、61 |

**建议统一的状态词汇（未冻结）：**

```text
REJECTED     结构/输入/来源错误，操作失败，不产生替代值
ABSTAINED    输入有效但证据不足，明确记录原因（如 insufficient_geometry）
UNCERTAIN    候选证据存在但不足以支持结论
MISSING      计划 tick 上无观测，需显式声明；不是零运动
UNKNOWN      缺失原因未知；不得推断遮挡或出画
```

现有实现已经体现这些语义，但名称分布在 `UNCERTAIN`、`REJECTED`、`insufficient_geometry`、`UNKNOWN`、`missing tick`、`observed tick` 等不同位置；跨域交换需要一个统一映射，而不是一个新状态机。

---

## 5. 建议数据关系（逻辑提案，未冻结）

### 5.1 分层关系

```text
[Ingest / A]
  SourceArtifact (PNG / SVG / AVI / POP output)
        |
        v
  FrameOccurrence  ── occurrence_id = H(source, tick, selector, producer policy)
        |
        +--> MaskRef (frame-level or object-level)
        |       role, polarity, size, sample_convention, lineage
        |
        +--> GeometryEvidence
                type: polygon-set | ordered-landmarks
                coordinate_space
                payload: rings+holes+fill_rule | points+symmetry
                source: occurrence + mask + producer policy + parameters
                      |
                      v  [explicit promotion, separate Change]
                DocumentGeometry (G2)
                CreatePath -> PathToPolygon -> polygon_set
                      |
                      v  [observation only; no Entity]
[Motion / B]
  MotionObservation
        occurrence_ref, geometry_evidence_ref, bounds, fill, primitive_type
        used_fields: [...]
              |
              v R0 hypothesis
        CorrespondenceCandidate
              |
              v R1 explicit accept
        TemporalIdentity
              |
              v S0 / S4
        MotionEvidence -> Keyframe Candidates -> Track -> Render
```

### 5.2 逻辑记录（字段为建议，不是 Schema）

| 记录 | 建议字段 | 约束 |
| --- | --- | --- |
| `FrameOccurrence` | `source_artifact_id`、`occurrence_id`、`tick`、`timebase`、`local_selector`、`producer_policy_id` | `occurrence_id` 必须含 tick；同一内容不同 tick 不得共享 occurrence ID |
| `MaskRef` | `mask_artifact_id`、`occurrence_id`、`role`（foreground/object/repair/coverage）、`polarity`、`size`、`sample_convention`、`dimensions`、`encoding_identity`、`producer_policy_id` | 对象级 Mask 必须同时引用 analysis/candidate 或独立对象选择；不得只给 digest |
| `CoordinateSpace` | 见 Q3 | 变换/原点/方向/采样/裁剪/取整全部版本化；需要逆变换时可逆 |
| `GeometryEvidence` | `geometry_type`、`coordinate_space`、`payload`、`source_mask_artifact_id`（可选）、`source_occurrence_id`、`producer_policy_id`、`parameters`、`status`、`reasons` | `bounds` 是独立字段，不是 payload 的替代；不得把 AABB 放进 `payload` |
| `GeometryObservation` | `observation_id`、`occurrence_id`、`geometry_evidence_id`、`producer_namespace`、`local_object_id`（可选）、`status`、`reasons` | `local_object_id` 只在 occurrence 内有效 |
| `MotionObservation` | `source_observation_id`、`used_fields`、`bounds`、`fill`、`primitive_type`、`geometry_evidence_id`（S4 必填） | 必须能审计"用了哪些字段"；缺几何时 `ABSTAINED` |

### 5.3 建议不变量（供后续 spec 评审）

- **P-01** Mask digest、Mask Blob ID、AABB 不得单独被接受为"对象几何"。
- **P-02** 每条 Geometry/Observation 记录必须引用精确 occurrence 与源 Artifact；相同字节不同 occurrence 是不同观测。
- **P-03** 证据接受不得创建 Entity、Track、Keyframe 或 Render Stack 条目；Document 变更必须走独立显式 Change。
- **P-04** 单帧 `local_object_id` 不得作为 Temporal Identity；跨帧身份只能由显式 R1 建立。
- **P-05** Motion 证据必须记录 `used_fields`；缺几何时明确 `ABSTAINED/insufficient_geometry`，不得回退到 bounds。
- **P-06** 坐标空间、采样约定、容差、fill_rule、简化参数与 producer/policy version 全部参与身份；任一变化产生新 Artifact/Proposal ID。
- **P-07** 候选/证据不得自动进入 Render Stack；Layer Candidate、Region、Group Candidate 均需显式提升。
- **P-08** 接受必须可重算：给定源 Artifact 与记录参数，验证器能逐字节重建 payload 与 provenance。

### 5.4 明确不改动

- 不新增 Document 顶层字段。
- 不改变 `PathToPolygon` 语义、canonical `polygon_set`、`CreatePath` 或 Render Stack 语义。
- 不改变 R0/S0/S4/62 阈值与数学。
- 不改变现有 Artifact 媒体类型与 ID 公式。
- 不把 Mask 引入 evaluator。

---

## 6. 失败情况与拒绝边界

| 场景 | 期望行为 | 现有证据 | 备注 |
| --- | --- | --- | --- |
| Mask 有 alpha / 非 gray8 / 非 PNG | 拒绝，不产生 Mask | `test_opencv_analysis_adapter.py` | 现行闭集 |
| PNG 超 32 MiB / 16 MP | 拒绝 | `test_opencv_analysis_adapter.py`、`test_video_ingestion_hardening.py` | 解码前检查 |
| 阈值/极性/连通性非法 | 拒绝 | `test_opencv_analysis_adapter.py` | 选项白名单 |
| 选中成分不存在或不唯一 | 拒绝 | `test_raster_recovery_acceptance.py::test_invalid_images_selection_absence_and_degeneracy` | 不取最大/最近 |
| 成分有孔 / 多轮廓 / 嵌套岛 | 拒绝（受控光栅） | `raster_geometry_observations.py::contour_landmarks`；仓库缺逐项负例 | Trace 路径则保留孔洞 |
| 成分面积 < 256 / 顶点越界 / 短边 / 最长边歧义 | 拒绝 | 同上；仓库缺逐项负例 | 保守地标原点 |
| 非纯色前景或背景（>2 灰度） | 拒绝 | `raster_geometry_observations.py`；仓库缺逐项负例 | 渐变/抗锯齿不支持 |
| 两帧尺寸不同 | 拒绝 | 同上；仓库缺逐项负例 | 同 canvas 要求 |
| observation ID 重复 / tick 非增 | 拒绝 | `temporal_correspondence.py` | 两帧全局唯一 |
| 同一 POP output 用于两个 tick | 当前拒绝 | `pop_geometry_observations.py`、`temporal_correspondence.py` | ID 不含 tick；需新 policy 或改为单帧记录 |
| 伪造源/Mask/分析链 | 原子拒绝 | `test_raster_recovery_acceptance.py::test_forged_analysis_mask_and_png_references_reject_atomically` | 接受时重算 |
| 过期 Proposal / 非 head | 拒绝 | `test_opencv_analysis_adapter.py::test_stale_analysis_proposal_conflicts` | base Revision |
| 几何不足（v0.1 bounds-only） | S4 `UNCERTAIN` | spec/41、`test_observed_similarity_motion.py` | 不回退 bounds |
| 反射 / 非均匀 / RMS > 0.02 | S4 `REJECTED` | spec/41、`test_observed_similarity_motion.py` | 不产出任意旋转 |
| 对称形状 | 旋转 `UNCERTAIN`；缩放可支持 | spec/41、spec/42 | 视觉对称优先于精确角 |
| 候选跨越声明缺口 | spec/62 拒绝；恢复只走 spec/55/61 显式策略 | spec/55、61、62 | 缺失不是观测 |
| 无观测 | `UNKNOWN` / 失败区间 | spec/55、61 | 不补零运动 |
| 候选自动进入 Render Stack | 禁止 | spec/17、20、28、29 | 需显式接受/提升 |
| 单帧 Object ID 直接当 Temporal Identity | 禁止 | spec/35、36 | R0 只是假设 |

---

## 7. 测试用例建议（供后续实施评审）

以下为**建议用例**，本材料不实现。每条应能在现有 fixture 体系内构造，优先复用受控灰度 PNG 与现有 Artifact 工具。

### 7.1 Mask → Geometry

| ID | 夹具 | 断言 |
| --- | --- | --- |
| M-G-01 | 单连通矩形 Mask | 产出一个 compound polygon；边界与像素覆盖一致；无 Entity/Render Stack（若采用证据阶段） |
| M-G-02 | 外环 + 孔洞 + 孔内岛 | 一个 compound path，三个 subpath；`fill_rule` 分类正确；`polygon_set.holes` 与 nesting 保留 |
| M-G-03 | 两个断开成分 | 两个独立几何候选/Entity；排序确定；一次原子接受 |
| M-G-04 | 1×1 或退化 Mask | 拒绝，不产生退化 polygon |
| M-G-05 | 触边/裁剪成分 | 按决定：拒绝或标记 `clipped`；不得静默产出闭合几何 |
| M-G-06 | 同一 Mask 不同阈值/简化参数 | 产生不同 policy identity 与 Artifact ID；不得复用旧 ID |
| M-G-07 | 同一 Mask 两次等价运行 | 字节相同、ID 相同、Proposal 相同 |

### 7.2 坐标与像素约定

| ID | 夹具 | 断言 |
| --- | --- | --- |
| C-01 | 单个前景像素在 `(0,0)` | `pixel-edge` 几何边界为 `[0,0]-[1,1]`；无半像素偏移 |
| C-02 | 同上，使用 `pixel-center` observation | 地标为 `(0.5,0.5)` 或明确记录的中心约定；与 C-01 不可混用 |
| C-03 | 非零原点/裁剪窗 | 坐标变换参与 policy identity；改变窗口改变 Artifact ID |
| C-04 | 错误 y 翻转或缩放参数 | 拒绝或产生不同 ID；不得静默修正 |

### 7.3 Occurrence 与视频

| ID | 夹具 | 断言 |
| --- | --- | --- |
| O-01 | 同一 PNG 在 tick 0 与 12 | PNG Blob ID 相同；两个 occurrence ID；两个 observation ID；R1 可绑定两者 |
| O-02 | 同一 POP output 在 tick 0 与 12 | 当前 fail closed；或新 policy 下两个 ID；不得重复 |
| O-03 | S11D manifest → PNG → analysis → observation | 逐环可解析；manifest occurrence 与 raster occurrence 可联接；伪造任一 ID 拒绝 |
| O-04 | 重复帧共享 PNG | 下游观测仍按 tick 区分；Track 采样不受影响 |
| O-05 | 错误 tick / 非整数 / 倒序 | 拒绝 |

### 7.4 Motion 消费

| ID | 夹具 | 断言 |
| --- | --- | --- |
| B-01 | 同一地标、不同 bounds 基准（raster 半开 bounds vs 轮廓中心） | S4 结果只由地标决定；AABB 宽高比不参与旋转/缩放 |
| B-02 | v0.1 bounds-only 观测 | S4 `UNCERTAIN(insufficient_geometry)`；不产出 Track |
| B-03 | 对称矩形/圆 | 旋转 `UNCERTAIN`；缩放可 `SUPPORTED`（若拟合支持） |
| B-04 | 反射/非均匀地标 | S4 `REJECTED`；无 Track |
| B-05 | 单帧 `local_object_id` 重复但不 R1 | 无 Temporal Identity、无 Track |
| B-06 | R0 `UNCERTAIN` 但高分 | 不得因高分绕过歧义；不建立身份 |
| B-07 | 声明缺口 | 候选跨缺口拒绝；无零运动 Track |

### 7.5 来源与提升

| ID | 夹具 | 断言 |
| --- | --- | --- |
| P-01 | 相同 Mask 字节来自两个源 PNG | 同一 Mask Blob ID；两个不同 descriptor 链；验证按链而非摘要 |
| P-02 | 伪造 analysis/mask provenance | 原子拒绝；Revision 不变 |
| P-03 | 候选证据接受 | 不创建 Entity/Track/Render Stack；只附加引用 |
| P-04 | 显式提升 Region | 中性 Entity、`derived-from` 关系；仍不渲染 |
| P-05 | Layer Candidate 接受 | 不改变 Render Stack；显式提升后才可能进入 |
| P-06 | 相同内容不同 policy 版本 | 不同 Artifact ID；旧 ID 不重解释 |

---

## 8. 待策划决定

以下决定影响接口是否成立；在批准前，本材料不冻结任何字段。

| 编号 | 待决定 | 选项 | 建议 |
| --- | --- | --- | --- |
| D-A1 | Mask→Geometry 是否采用"证据→显式提升"两阶段 | 两阶段 / Adapter 直接 Proposal | 两阶段；便于审查且避免默认渲染 |
| D-A2 | Mask→Geometry 放在哪一层 | Adapter / Artifact Processor / Core Operation | Adapter；现行模型无 Artifact-backed Value，不建议为它扩张 evaluator |
| D-A3 | Mask 几何的像素采样约定 | pixel-edge / pixel-center / 两者并存但声明 | Document 填充几何用 pixel-edge；观测可用 pixel-center，但必须声明 |
| D-A4 | 孔洞/嵌套岛/断开轮廓策略 | 单 compound Entity / 多 Entity / 拒绝 | 与 spec/14 一致：顶层根一个 Entity，孔洞与嵌套岛保留 |
| D-A5 | 触边/裁剪成分 | 拒绝 / 标记 clipped / 保留但降级 | 标记并禁止用于旋转/缩放；或直接拒绝 |
| D-A6 | 像素→Document 映射记录位置 | Reference import_metadata / Proposal provenance / 新 canvas 字段 | 先放版本化 provenance/Artifact，不改 Schema |
| D-A7 | occurrence ID 是否统一含 tick | 统一 / 保持 producer 私有 | 统一；旧 POP/SVG@0.1 不重解释，新开 policy 版本 |
| D-A8 | B 是否消费 Mask | 只消费几何观测 / 可选引用 Mask / 允许 digest 匹配 | 只消费几何观测；Mask 仅可选来源引用 |
| D-A9 | 对象级 Mask 是否纳入首期 | 是 / 否（仅帧级 Mask + candidate） | 先以 `(analysis, candidate)` 作为对象引用；对象级 Mask 另立项 |
| D-A10 | Layer Candidate 统一记录与 Render Stack 条件 | 统一记录 / 各 Adapter 自定；自动 / 显式进入 | 统一记录；只有显式提升才可进入 Render Stack |
| D-A11 | 单帧 Object Identity 的持久化 | 不持久 / occurrence 记录 / 显式提升 | 不进入 Document；仅在 A 侧 occurrence/证据中局部有效 |
| D-A12 | 观测状态词汇 | 复用现有 / 统一映射 | 统一映射，不新增状态机；保留 `ABSTAINED` 与 `MISSING` 区分 |

建议把 D-A1、D-A3、D-A6、D-A7 作为首期评审的前置项；其余可与 [DOC-005](../program/SVM_DECISION_LOG.md)（Mask/Layer Candidate 冻结）和 [DOC-006](../program/SVM_DECISION_LOG.md)（Track/Keyframe/Occlusion 边界）合并表决。

---

## 9. 附录

### 9.1 现有已验证常量

| 常量 | 值 | 依据 |
| --- | --- | --- |
| Trace 默认阈值 / 容差 | `threshold=128`, `path_tolerance=0.25`, `fill_rule=nonzero` | `bitmap_trace.py` |
| Trace 限制 | 32 MiB、16 MP、PNG only、无 alpha | spec/13 |
| OpenCV 分析限制 | gray8、32 MiB、16 MP、8-connectivity、threshold ∈ [0,255] | spec/16 |
| 受控光栅形状条件 | 面积 ≥ 256 px²、3–32 顶点、边 ≥ 8 px、最长边差 > 4 px | spec/56 |
| 受控光栅近似 | Douglas–Peucker epsilon = 1 px | spec/56 |
| 光栅相似性 | normalized RMS ≤ 0.01 且 absolute RMS ≤ 0.75 px；上限 0.02 | spec/56 |
| 矢量相似性 | normalized RMS ≤ 1e-6 supported；≤ 0.02 uncertain；> 0.02 rejected | spec/41 |
| R0 权重 | 0.45 centroid + 0.20 size + 0.20 color + 0.15 type | spec/35 |
| R0 支持门槛 | mutual best、support ≥ 0.75、双 margin ≥ 0.08 | spec/35 |
| R0 拒绝门槛 | support < 0.35 | spec/35 |
| POP canvas | 256×256；pixel center `(x+0.5,y+0.5)` | spec/27 |
| 视频限制 | AVI/FFV1、32 MiB、256 帧、16 MP/帧、256M 总像素 | spec/59 |

### 9.2 关键实现位置

| 主题 | 文件 |
| --- | --- |
| 二值 Mask 编码、连通域、digest | [opencv_analysis.py](../../svm/adapters/opencv_analysis.py) |
| Trace、contour tree、path bounds | [bitmap_trace.py](../../svm/adapters/bitmap_trace.py) |
| 受控光栅地标 | [raster_geometry_observations.py](../../svm/adapters/raster_geometry_observations.py) |
| POP 地标 | [pop_geometry_observations.py](../../svm/adapters/pop_geometry_observations.py) |
| SVG 地标 | [svg_geometry_observations.py](../../svm/adapters/svg_geometry_observations.py) |
| R0 证据 | [temporal_correspondence.py](../../svm/adapters/temporal_correspondence.py) |
| 视频摄取 | [video_ingestion.py](../../svm/video_ingestion.py) |
| Region 提升与关系 | [component_promotion.py](../../svm/adapters/component_promotion.py)、[structural_relations.py](../../svm/structural_relations.py) |
| canonical polygon_set | [polygon_set.py](../../svm/backends/polygon_set.py) |

### 9.3 与现有文档的关系

- 本材料补足 [INTERFACE_GAP_REPORT.md](INTERFACE_GAP_REPORT.md) 的 P1 "Mask 到 Geometry" 与 "帧与观测的联接"。
- 与 [OBJECT_MASK_SPEC.md](OBJECT_MASK_SPEC.md) 一致：Mask 的有效几何是像素支持域，AABB/digest 不能代替。
- 与 [CROSS_DOMAIN_INTERFACE_CONTRACT.md](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md) 的逻辑记录 6/7/8/10/12 对齐，但本材料不分配正式 Schema 或媒体类型。
- 与 [DOMAIN_A_VISUAL_STRUCTURE.md](../program/DOMAIN_A_VISUAL_STRUCTURE.md)、[DOMAIN_B_TEMPORAL_MOTION.md](../program/DOMAIN_B_TEMPORAL_MOTION.md) 的边界一致：A 产出单帧结构证据，B 管理跨帧身份与运动。

### 9.4 评审问题清单

请在评审时逐项给出"接受/修改/拒绝"：

1. 是否同意"Mask→Geometry 不得为 Core Operation"？
2. 是否同意"证据先行、显式提升"的两阶段边界？
3. 首期是否需要对象级 Mask，还是 `(analysis, candidate)` 足够？
4. 像素采样约定选哪一种；是否允许两种并存？
5. 触边成分如何处理？
6. occurrence ID 是否统一含 tick；是否为 POP/SVG@0.1 新开版本？
7. B 是否只消费几何观测，不消费 Mask digest/AABB？
8. Layer Candidate 的统一记录是否现在立项？
9. 单帧 Object Identity 是否需要持久化？
10. 是否接受本材料的"不变量 P-01…P-08"作为后续 spec 的候选条款？
