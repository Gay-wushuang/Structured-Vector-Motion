# DOC-003B · Motion Hint → Video Restoration

| 项目 | 内容 |
| --- | --- |
| 状态 | **DRAFT · 独立评审材料 · 非规范**。本文件只提出建议，不冻结跨域契约，不修改正式 Schema、Core、公共 API 或 C 契约。 |
| 日期 | 2026-12-02 |
| 基线 | `f4365ffe3f677f88f326d811168e4e6d2779d852` |
| 工作线 | DOCUMENTATION |
| 范围 | B 的 Temporal Identity、Motion Evidence、Motion Track、Occlusion Evidence、Tracking Failure Interval 如何被 C 的 Restoration Region、Repair Authorization、Restoration Result 安全消费。 |
| 结论用途 | 供 PROJECT PLANNING、REVIEW、CI_TEST 在 DOC-006 / DOC-007 决策前审议。文中的“建议”不构成 `MUST`；正式约束以既有规范和后续冻结决议为准。 |

说明：文中 `Motion Hint Bundle`、`Repair Authorization`、`Restoration Region`、`Restoration Result`、`hint_usage` 等为评审用逻辑名，不是已冻结的 Schema、媒体类型或公共 API。引用既有契约时的“必须/不得”具有规范含义；其余“必须/不得/建议”均为本材料的评审建议。C 的 `repair_roi`、`repair`、`donor_valid`、`static_sample`、`photometric_roi` 等字段名以其正式契约为准；本材料把与修复授权相关的区域与操作统称为 Restoration Region / Repair Region，把 C 的显式授权决定统称为 Repair Authorization。

本文是[跨域接口契约](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md) B→C 行的专题深化，不替代该契约；若本文与既有规范冲突，以既有规范为准，并在评审中修正本文。

## 1. 结论摘要

1. **C 必须能够独立运行。** 没有 Motion Hint 时，C 仍应完成受控修复、对照、导出和独立验收；Hint 只能是可选只读输入，不能成为 C 通过的前置条件。
2. **B 的 Motion Track 不是 C 修复可消费的运动证据。** Motion Track 是已接受 Document 的作者化动画定义，其采样值是作者化/干净来源的真实运动，不是观测；把 Track 或 Document 动画值送入 C 的 repair 会违反 C 现有的真值隔离要求。C 修复只能考虑 B 从同一退化输入观测得到的 Motion Evidence。
3. **当前 C 的 Motion 样本演示不能合法提供同源 Motion Hint。** 该演示由 Document → FINAL 渲染 → 干净帧 → 退化 → repair 构成，B 侧运动来自作者化 Document，属于 C 的离线真值，不是退化输入的观测证据。若要接通 B→C Hint，需要新的同源观测场景或明确批准的例外，不能直接把现有 Track 改名为 Hint。
4. **Hint 只减候选，不加许可。** 建议 v0 的 Hint 只允许 C 用来排除供体、校验对齐或触发弃权，不允许创建/扩张 ROI、生成 `repair` 掩膜、生成 `donor_valid`、合成像素或授予任何写入权限。
5. **当前 B 的运动证据以稀疏区间/端点为主，不是稠密光流。** S0/S4/Camera 证据以观测区间端点、地标、边界中心、相似变换为语义，不提供逐像素 flow、遮挡分类或全帧 warp。C 不得把稀疏区间自动插值成逐帧运动。
6. **当前生产 B 没有正式的 Occlusion Evidence / Tracking Failure Interval 记录。** 生产侧只有显式稀疏缺口政策（spec/55、spec/61）；研究侧有 `UNKNOWN` 和含端点失败区间，但尚未成为 CI 覆盖的共享记录。C 必须把“未观测/不可用”当作不可用，不能要求 B 给出遮挡原因。
7. **当前 C 没有移动相机空间配准能力。** 固定相机同坐标供体是现有修复原型的前提。Camera Motion Hint 不能让 C 自动获得移动相机修复能力；在固定相机 profile 下，它只能触发拒绝或弃权，必须另立 C 项目决定是否支持配准。
8. **建议的采用方式：** B 发布独立、不可变、同源可追溯的 Motion Hint Bundle；C 以 OPTIONAL 模式读取并在自身授权范围内使用；若 Hint 实际影响像素，其摘要进入 C 运行身份；C 的独立验收保持无 Hint 也能通过。所有正式字段、状态和阈值留待 DOC-006 / DOC-007 决策。
9. **当前不建议把 Motion Hint 纳入 P3 首期强制链路。** 先完成 C 的无 Hint 独立验收，并补齐 B 在同一退化 RGB8 输入上的观测生产者；在此之前，B→C Hint 只能作为设计评审和受控实验，不能作为 P3 的通过条件。

## 2. 范围、术语与事实基线

### 2.1 B 当前实际输出

| B 输出 | 现有载体与规范 | 事实状态 | 对 C 的含义 |
| --- | --- | --- | --- |
| Temporal Identity | Document `temporal_identities[]`，`bindings` 为 `(tick, observation_id)`；[spec/36](../../spec/36-temporal-identity-promotion.md) | IMPLEMENTED（R1） | 可作为跨帧对象候选键；不是 Entity，不是动画目标，不是修复授权。 |
| R0 Correspondence | 派生 Artifact；推断含 `SUPPORTED / UNCERTAIN / REJECTED`、support/conflict、displacement；[spec/35](../../spec/35-temporal-correspondence.md) | IMPLEMENTED | 只能作为身份与区间证据来源；不能直接作为逐帧像素运动。 |
| S0 Observed Translation | `application/vnd.svm.observed-translation-motion+json;version=0.1`，区间含 tick 对、observation ID、dx/dy、R0/R1 来源；[spec/37](../../spec/37-observed-translation-motion.md) | IMPLEMENTED | 视空间边界中心位移；无平滑、插值、外推。 |
| S4 Observed Similarity | `application/vnd.svm.observed-similarity-motion+json;version=0.1`，含 translation、origin、rotation、scale、fit、逐分量状态；[spec/41](../../spec/41-geometry-aware-similarity-motion.md) | IMPLEMENTED | 视空间局部相似变换证据；旋转/尺度可分别弃权。 |
| Camera Evidence / Consensus | `svm-observed-camera-similarity-0.1`、`svm-camera-consensus+json`；[spec/49](../../spec/49-synthetic-camera-compensation.md)、[spec/57](../../spec/57-controlled-raster-camera-recovery.md) | IMPLEMENTED | 可表达全局相机视图变换；有显式静态锚点与一致性政策。 |
| Compensated Motion | `svm-camera-compensated-translation-motion-0.1/.0.2/.0.3`、`svm-camera-compensated-similarity-motion-0.1/.0.2/.0.3`；[spec/49](../../spec/49-synthetic-camera-compensation.md)、[spec/55](../../spec/55-conservative-sparse-observations.md)、[spec/61](../../spec/61-r2-multi-gap-sparse-evidence.md) | IMPLEMENTED | 世界坐标对象运动；应用到像素前必须再与相机视图变换组合。 |
| Sparse Observation Policy | `svm-one-internal-missing-occurrence@0.1`、`svm-multi-gap-observation@0.2`；[spec/55](../../spec/55-conservative-sparse-observations.md)、[spec/61](../../spec/61-r2-multi-gap-sparse-evidence.md) | IMPLEMENTED | 显式声明缺口；不是遮挡发现，不提供缺失 tick 的观测。 |
| Motion Track | Document `animation.content[]`，受 S1 绑定与 S2/S3/S5 等作者化边界约束；[spec/21](../../spec/21-motion-semantics.md)、[spec/38](../../spec/38-explicit-motion-target-binding.md)、[spec/39](../../spec/39-verified-observed-translation-tracks.md) | IMPLEMENTED | 作者化动画；采样值不是观测；对 C repair 属于作者化/干净来源真实运动。 |
| Keyframe Candidate | `svm-keyframe-candidate-inference@0.1`；[spec/62](../../spec/62-keyframe-candidate-inference.md) | PARTIALLY_IMPLEMENTED | 证据假设（如恒速形状假设），不是 Track，也不是观测；不建议 C 消费。 |
| Occlusion Evidence | 跨域契约逻辑记录 #15；生产侧无正式记录 | 研究/草案 | 生产只有显式缺口政策；研究 Viewer 有 `UNKNOWN` 与人工重锚。 |
| Tracking Failure Interval | 跨域契约逻辑记录 #16；研究侧 `unknown_tick_intervals_inclusive` | 研究/草案 | 含端点失败区间仅为研究产物，未进入正式共享记录与 CI。 |
| Video / Frame / Timebase | S11D 摄取与视频 manifest；[spec/59](../../spec/59-deterministic-video-frame-ingestion.md) | IMPLEMENTED | 提供精确索引、时间、tick 和 occurrence 联接。 |

B 的边界必须同时保持：Temporal Identity 不是 Entity 或动画目标；Motion Evidence 不是 Motion Target Binding；Target Binding 不是 Motion Track。C 不能因为拿到了其中一层，就推断出下一层或修复权限（[spec/01](../../spec/01-invariants.md)、[spec/38](../../spec/38-explicit-motion-target-binding.md)）。

### 2.2 C 当前实际输入与授权

| C 输入/记录 | 当前语义 | 与 Hint 的关系 |
| --- | --- | --- |
| 退化 RGB8 帧序列 | repair 的像素输入；只读 | Hint 不是像素，不能替代或生成供体像素。 |
| `repair_roi` | 半开整数矩形，图像坐标，显式授权范围 | 必须由 C 独立确定；Hint 不得生成或扩张。 |
| `repair` 掩膜 | 静态背景局部替换的写入授权；0/255 灰度 | 授权写入；Hint 不得生成。 |
| `donor_valid` | 同坐标背景供体可靠性许可 | 只表示供体可靠性，不是写入授权；Hint 不得替代。 |
| `static_sample` | 光度估计的只读静态样本 | 只读；Hint 不得替代。 |
| `photometric_roi` | 显式光度写入矩形 | 授权写入；Hint 不得生成。 |
| `protection_domain` | `repair_roi` 扩展羽化后的检查域 | 扩展本身不授权写入；Hint 更不授权。 |
| 配置 | 版本化修复参数 | 可声明 Hint 模式/路径，但不得把 Hint 当授权。 |
| 干净参考 / 注入真值 / 评分区域 | 只供离线 evaluate/verify | repair 禁止读取、接收、哈希或间接获取。 |
| Motion Hint | 当前 C 契约没有该输入 | 只能作为未来可选 sidecar 评审，不是现有能力。 |

本材料中，**Restoration Region**（与 C 的 Repair Region 同义）指 C 的 `repair_roi`、`repair`/`photometric_roi` 角色掩膜及允许操作的组合；`donor_valid`（供体可靠性许可）和 `static_sample`（只读光度样本）是其配套输入，但不是写入授权。**Repair Authorization** 指 C 对这些区域和操作作出的显式授权决定。两者均由 C 拥有，不能由 B 的运动数据生成。**Restoration Result** 是 C 的输出记录，逐帧状态为 `UNCHANGED` / `REPAIRED` / `UNRESOLVED`，并带有修复区域、时间映射、参数版本和逐区原因。

C 的掩膜清单还要求不得编码或嵌入 clean 像素、真实运动轨迹或注入参数；Motion Hint 也不能成为绕过该规则的通道。掩膜来源与角色必须在报告中披露，不能声称自动识别。

### 2.3 关键事实：C 禁止 repair 接收“真实运动”

C 需求明确规定：repair 进程只获得退化帧、时间、显式授权与可靠性掩膜及版本化配置；禁止读取、接收、哈希或通过其他输入间接获取参考、注入参数、**真实运动**或评分结果（[requirements-v0.1.md](../c-video-repair/requirements-v0.1.md) §3）。

这条约束把 B 的输出分成两类：

- **可评审为 Hint 的：观测派生证据。** 例如在同一退化输入上运行 A/B 观测链得到的 R0/R1/S0/S4、Camera 与缺口政策。它描述的是可见输入，不是干净真值；但它仍然只是证据，不是授权。
- **不可进入 repair 的：作者化运动与干净来源运动。** 例如 Motion Track、Document 动画值、干净渲染序列推导出的“真实运动”。这些是 C 的离线真值/生成来源，送入 repair 会破坏 C 的隔离和评分有效性。

当前 C 的 Motion 样本（C 文档中的 B 规格）演示链路是 Document → `MotionEvaluator(FINAL)` → SVG → 光栅化 → 干净 RGB8 → 退化 → repair（[motion.py](../../prototype/video_restoration/motion.py)、[requirements-v0.1.md](../c-video-repair/requirements-v0.1.md) §1）。在这条链路里，B 的运动来自 Document，正是“真实运动”。因此：

> **现有 C 的 Motion 样本演示不能把 B 的 Motion Track 或 Document 动画作为 repair 输入；它只能作为离线生成与评分真值。**

若要形成合法的 B→C Motion Hint，至少需要以下之一，并且应由策划线明确批准：

1. B 在**同一退化输入**上运行观测链，产出可核验的观测证据；或
2. 另立一个新的集成场景，明确区分“干净来源真值”和“退化输入观测”；或
3. 经 REVIEW 批准的受控研究例外，并给出泄漏分析和独立评分方案。

当前 B 的观测生产者主要是受控灰度/SVG/POP 几何（[spec/56](../../spec/56-controlled-raster-observations.md)、[spec/58](../../spec/58-explicit-multi-object-raster-recovery.md)），尚未接入 C 的 RGB8 退化帧。该差距本身是 B→C 的前置条件，不应由 C 在 repair 内自行“猜运动”来弥补。

## 3. 七个问题的直接回答

### Q1. B 输出什么信息才能帮助 C 进行帧间对齐？

要让 C 在**观测 tick** 上做可靠的帧间候选筛选或对齐验证，B 至少需要提供：

| 信息 | 用途 | 当前 B 是否具备 |
| --- | --- | --- |
| 稳定对象键 `temporal_identity_id` | 区分同一对象的跨帧观测，避免按像素/外观合并 | 有 |
| 精确 tick / frame index / PTS / occurrence 映射 | 把 B 区间对到 C 的实际帧 | 有（S11D manifest） |
| 坐标空间、尺寸、原点、y 方向、单位、到 C 帧的显式变换 | 防止像素坐标错配 | 有坐标记录，但到 C 帧的变换需显式提供 |
| 每区间端点 tick、observation ID、状态 | 证明区间两端是真实观测 | 有（S0/S4） |
| 视空间位移 / 局部相似变换（translation、rotation、scale、origin） | 供体偏移、局部对齐候选 | 有（S0/S4），但仅限观测区间 |
| Camera 视图变换与补偿引用 | 区分相机运动与对象运动 | 有（Camera evidence/consensus/compensated） |
| 观测覆盖、缺口、失败区间 | 告诉 C 哪些 tick 不可用 | 生产仅有显式缺口政策；正式失败区间缺失 |
| 来源、政策、支持/冲突分数、fit 残差、摘要 | 让 C 拒绝低置信度或伪造 Hint | 有 |
| 同源 lineage（同一退化输入，而非干净参考/Document） | 满足 C 的真值隔离 | 当前 C 的 Motion 样本演示不满足 |

当前 B **不能**提供：逐像素光流、全帧稠密 warp、逐帧插值运动、通用遮挡分类、自动重识别、预测/外推。C 不应把稀疏区间端点证据当作逐帧对齐结果。

B 的静态锚点观测可以作为固定参考点候选，帮助 C 判断相机是否稳定；但锚点选择本身是 B 的证据假设，C 不能据此声明某个像素干净、某个供体有效或某个区域获得修复授权。

### Q2. 如何区分真实观测、插值结果和预测结果？

建议按来源语义分四类，而不是按数值是否“看起来合理”判断：

| 类别 | 判定依据 | C 的处理 |
| --- | --- | --- |
| `OBSERVED` | 区间两端 tick 均出现在 Temporal Identity 的 `bindings`；R0 候选为 `SUPPORTED`；R1 提升与 S0/S4 区间可沿 provenance 链解析到真实 observation/geometry Artifact。若区间是缺口桥，只有端点是 `OBSERVED`，桥内 tick 仍是 `UNAVAILABLE_GAP` | 唯一可作为 Hint 的类别；仍只能在 C 授权范围内使用。 |
| `INTERPOLATED` | tick 没有 `(tick, observation_id)` 绑定；值来自 MotionEvaluator 采样、Track 关键帧之间、或显式缺口跨越时的运行时插值 | 不得当作观测；v0 建议直接不可用。不得用插值补零、补运动或跨缺口选供体。 |
| `PREDICTED` | 研究跟踪器假设、候选推断、外推、无端点证据的预测 | 当前生产 B 不产出；默认拒绝，不得进入 C 的对齐或供体决策。 |
| `AUTHORED` | Document Track/Keyframe 值、干净渲染来源的运动 | 属于作者化/真值，不是观测；C repair 禁止消费，只能留在离线生成/评分侧。 |

操作上建议 C 做三项硬检查：**端点绑定存在、provenance 链完整、区间状态为 SUPPORTED**。任何一项缺失都不能用“数值合理”“上一帧有运动”“零运动”来补成观测。

同时区分 C 自己的观测：C 的唯一真实像素观测是解码后的退化帧和显式掩膜；Hint 是元数据，不是像素观测。C 的填补必须来自实际供体像素，不能用 Hint 合成“预测像素”。

### Q3. 遮挡、丢失、重新出现时如何处理？

B 的事实：

- 生产 B 的缺口由调用方显式声明：spec/55 允许一个内部缺失 occurrence，spec/61 允许显式配置的 N 个缺失 occurrence；只有 SUPPORTED 的端点桥可提升。缺失 tick 没有 binding、Keyframe 或观测 lineage。
- 生产 B **不自动发现遮挡**，也不把“缺失”解释为遮挡；研究 Viewer 有 `UNKNOWN`、原因和人工重锚，但不是正式共享记录。
- Re-identification 只在显式缺口端点证据下恢复同一 Temporal Identity；自动发现失踪原因、长时跨镜头或开放场景重识别没有生产证据。
- Tracking Failure Interval 目前是草案/研究产物；研究侧区间为含端点 `[first_failed, last_failed]`，正式端点规则尚未冻结。

建议 C 的规则：

1. **缺失 tick 不提供运动 Hint。** C 只能把它标为 `UNAVAILABLE_GAP`，不得用前后区间插值出姿态、位移或速度。
2. **不得用 Hint 跨缺口选供体。** 若 C 的修复需要跨越缺口挑选同坐标供体，应保留原像素并标 `UNRESOLVED`，或走 C 自己明确的、与 Hint 无关的静态假设路径。
3. **同一 Temporal Identity 重现：** C 可在新观测 tick 上恢复 Hint 使用；缺口期间仍无 Hint。若 C 需要连续运动，必须在报告中区分“观测区间”和“缺口”。
4. **不同 Temporal Identity 重现：** 视为新对象；不得按外观、位置或 Mask 合并。C 不能因为两个身份相似就延续同一供体规则。
5. **Occlusion Evidence 只能做保守否决。** 若未来有正式遮挡证据，C 最多用它排除候选供体或触发弃权；不能用它创建/扩张授权 ROI，也不能把“被遮挡”当作“可修复”。
6. **端点语义必须显式。** 正式 Failure Interval 若采用含端点或半开区间，必须在 profile 中写明；C 不得自行推断。当前研究用含端点，但这不是冻结契约。

### Q4. 相机运动和对象运动如何区分？

B 的运动语义可分为四类，另加作者化 Motion Track；必须在数据中显式标注，不能靠数值大小猜测：

| B 记录 | 参考系 | 含义 | C 的使用边界 |
| --- | --- | --- | --- |
| S0 raw translation | 视空间（apparent） | 观测边界中心位移，包含相机影响 | 只能在固定相机假设或已确认相机静止时用于供体偏移；不能当世界对象运动。 |
| S4 raw similarity | 视空间（apparent） | 地标拟合的局部 translation/rotation/scale，`origin` 为源地标质心 | 可作局部对齐候选；必须围绕记录 origin 使用，不能假设画布中心。 |
| Camera similarity / consensus | 相机视图空间 | 全局世界→视图相似变换 | 可作全局相机对齐候选；需要完整链和一致政策。 |
| Compensated translation/similarity | 世界空间 | 已去除相机影响的对象运动 | 不能直接当像素位移；若要用于像素，必须再与 Camera 视图变换按同一 tick 对组合。 |
| Motion Track | 作者化 Document | Group/Camera 动画定义与采样值 | C repair 禁止消费；属于作者化/干净来源真值。 |

建议 C 的准入规则：

- 每条 Hint 必须带 `frame_of_reference`（如 `VIEW_SPACE` / `WORLD_COMPENSATED`）、`transform_semantics`（如 `BOUNDS_CENTROID_DISPLACEMENT` / `LANDMARK_SIMILARITY` / `CAMERA_VIEW_TRANSFORM`）和 `camera_compensation_artifact_id`（原始视空间记录为 `null`）。
- 缺字段、字段互斥冲突、或 tick 链不相等时拒绝；不得“默认当作对象运动”或“默认当作相机运动”。
- 对象补偿运动与相机变换必须来自**同一 tick 对**且各自状态 `SUPPORTED`；否则不能组合。
- Camera 运动提示在 C 的固定相机 profile 中属于 out-of-profile。C 应拒绝该 Hint 并弃权/失败，而不是用同坐标供体继续修复；移动相机修复是否立项由 DOC-007 决定。
- 不得用 Camera Hint 证明 `donor_valid`；供体可靠性仍由 C 自己的掩膜和局部证据决定。
- 不得把对象运动补偿后的 dx/dy 直接加到像素坐标；必须先按记录的 origin、rotation、scale 和相机视图变换构造变换。当前补偿 similarity 记录没有单列 world origin，这是数据映射缺口（见 §10 DQ-B2C-04）。

示例：静态对象 + 移动相机时，raw object displacement 可能非零，而 compensated object motion 应为零；C 做全帧对齐只能用 Camera Hint，不能把 raw object displacement 当对象运动。反之，固定相机 + 运动对象时，Camera 应为恒等，C 只能用对象 Hint 做局部供体筛选。

### Q5. 低置信度运动提示如何拒绝？

B 没有统一的标量“confidence”。现有记录给出的是分项状态与分数：

- R0：`SUPPORTED / UNCERTAIN / REJECTED`，support/conflict、互最佳与 margin；阈值 0.75 / 0.08 / 0.35。
- S0：只从 SUPPORTED R0 推断派生；无额外置信度。
- S4：整体 `status`，rotation/scale 各自状态、ambiguity、normalized RMS；整体 REJECTED 不应被分项 SUPPORTED 覆盖。
- Camera：strict/measured 一致性政策；不满足即拒绝，不做平均或投票。
- 缺口：只有 SUPPORTED 端点桥可提升；UNCERTAIN/REJECTED 整笔拒绝。

建议 C 的拒绝规则：

1. **只接受 `SUPPORTED` 的所需分量。** `UNCERTAIN` 视为不可用；`REJECTED` 拒绝；不得降低 B 的阈值或重新解释分数。
2. **按用途检查分量。** 若 C 只需要平移，可只要求 translation SUPPORTED；若需要完整相似变换，则 translation/rotation/scale 都必须 SUPPORTED，且整体状态不能是 REJECTED。
3. **C 可以更严格，不能更宽松。** C profile 可要求更高的 support margin 或更小的 fit 残差；但不能把 B 的 UNCERTAIN 当作 SUPPORTED。
4. **拒绝是逐区间/逐分量的。** 不允许把多个弱区间平均成一个强 Hint；也不允许用相邻区间“补”一个失败区间。
5. **拒绝后不得回退成零运动。** 正确状态是 `HINT_UNAVAILABLE` / `HINT_REJECTED`；C 走自己的独立路径或弃权，不能把缺失当静止。
6. **完整性优先。** 哈希/ID/政策/来源/时间/坐标任一项不符，整段 Hint 不可信；不允许只丢弃坏字段后继续使用剩余部分。

建议的拒绝原因至少包括：`UNCERTAIN`、`REJECTED`、`INSUFFICIENT_EVIDENCE`、`MISSING_GEOMETRY`、`CAMERA_DISAGREEMENT`、`DECLARED_GAP`、`VERSION_UNSUPPORTED`、`TIME_MAPPING_MISMATCH`、`COORDINATE_MISMATCH`、`INTEGRITY_FAILURE`、`STALE_SOURCE`、`FORBIDDEN_LINEAGE`、`AUTHORED_TRUTH`。

### Q6. Motion Hint 与 C 的 Repair Authorization 如何彻底分离？

建议把“彻底分离”落实为七条可检查的规则：

1. **所有权分离。** Motion Hint 由 B 产生并只读；Repair Authorization 由 C 产生并拥有。两者不共享可变状态、不互相写入。
2. **记录分离。** Hint Bundle 不含 `repair_roi`、`repair` 掩膜、`donor_valid`、`photometric_roi` 或任何授权字段；C 的授权记录不含“因为 B 说可以修”的字段。Hint 只能在 C 运行清单中以 provenance 形式被引用。
3. **时序分离。** C 的授权必须在 Hint 接入之前独立成立；Hint 缺失或损坏不影响授权有效性。反过来，授权缺失时，Hint 再完整也不能让 C 写入。
4. **权限分离。** Hint 不能创建、扩张、收缩或重写授权区域；不能把 A 的 Object Mask 或 B 的运动边界当授权 ROI；不能生成 `donor_valid`。授权区域只能由 C 的显式用户/受控测试输入和配置确定。
5. **写入分离。** C 的 writer 只检查 C 的授权 permit；Hint 只影响 planner 的候选（建议仅允许“排除/否决”），不能直接产生 `Restoration Result`。Hint 不能绕过逐像素授权检查。
6. **失败分离。** Hint 无效时，C 记录 `HINT_REJECTED` 并按 OPTIONAL 模式运行；授权无效时，C 必须失败，与 Hint 是否存在无关。C 修复失败不得回写 B 或 Document。
7. **审计分离。** C 运行清单分别记录授权摘要、Hint 摘要、Hint 使用记录（tick、区间、用途、授权区域、结果状态）。Hint 摘要应进入 C 的运行身份（若 Hint 实际影响像素），具体字段由 C G1 决定。

建议的技术原则：**Hint 只能做减法，不能做加法。** 它可以让 C 更保守（排除供体、触发弃权、标记运动边缘风险），但不能让 C 获得新的写入范围、新的供体有效性或新的修复能力。

### Q7. 没有可靠 Motion Hint 时，C 如何独立运行？

建议 C 明确三种模式：

| 模式 | 行为 | 建议状态 |
| --- | --- | --- |
| `OFF` | 完全不读取 Hint；现有 mask/config 路径 | v0 默认 |
| `OPTIONAL` | 读取并校验 Hint；不可用则记录原因并回退到 `OFF` 等价路径 | v0 允许 |
| `REQUIRED` | Hint 不可用则失败，不写结果 | 不建议 v0 采用；未来单独批准 |

独立运行的底线：

- C 的 `C-GT-01`–`C-GT-04`、原型 `R1-001`/`R1-002` 和正式验收必须能在**无 B、无 Hint、无 Document** 的条件下运行并通过。
- Hint 缺失是正常状态，不是错误；应记录 `ABSENT`，输出与 `hint_mode=OFF` 的控制运行一致。
- Hint 存在但不可用时，C 的输出不得比无 Hint 更差；若 C 因自身证据不足而 `UNRESOLVED`/`PARTIAL`，不得归因于 Hint。
- Hint 提示 out-of-profile（例如固定相机 profile 遇到 Camera Motion）时，C 可以拒绝/弃权/失败；这比“静默按固定相机继续修”更安全。
- C 的 CI 不得依赖 B 的运行时、ArtifactStore 或 Document；B 的 CI 也不得依赖 C。集成 Hint 测试单独成组，失败不阻塞 C 的独立验收，但阻塞 P3 集成签收。

## 4. 建议的交换模型（逻辑，不冻结）

### 4.1 B 侧：Motion Hint Bundle

建议 B 发布一个独立的、不可变的、内容寻址的 **Motion Hint Bundle**，由已接受或可独立核验的观测证据派生，而不是让 C 读取 Document。逻辑字段建议如下（不是 Schema）：

```text
Motion Hint Bundle (proposed)
|- profile / version / bundle_id / digest
|- producer: B adapter version, engine identity
|- source:
|  |- video/asset/stream reference, source revision
|  |- frame occurrence manifest reference
|  |- lineage: SAME_DEGRADED_INPUT | CLEAN_REFERENCE | AUTHORED_DOCUMENT
|- timebase: ticks_per_second, tick origin, exact frame index/PTS/tick mapping
|- coordinate:
|  |- from_space / to_space, width/height, origin, y direction, units
|  |- exact transform coefficients/rules and version
|- subjects[]:
|  |- temporal_identity_id, observed_ticks, bindings[]
|  |- intervals[]:
|     |- source_tick / target_tick, source/target observation IDs
|     |- status, evidence_status, frame_of_reference, transform_semantics
|     |- translation {dx,dy}, rotation_degrees {status,value,ambiguity}
|     |- scale {status,value}, origin
|     |- camera_compensation_artifact_id (or null)
|     |- source artifact IDs, policy identities, fit/residual/support/conflict
|- camera[]:
|  |- anchor IDs/observations, view transforms, consensus policy, status
|- availability[]:
|  |- gaps/missing ticks, source, optional reason, endpoint observations
|  |- tracking failure intervals (if a formal record exists)
|- integrity: hashes/IDs, no local paths
`- explicitly: no pixels, no clean frames, no ground truth, no masks, no authorization
```

关键建议：

- **自包含数值 + 来源 ID/摘要**，不要只给 C 一个本地路径或 ArtifactStore 指针；C 不应读取 B 的仓库才能使用 Hint。
- **外部只读交换件。** 该 Bundle 不需要成为 Document 的 accepted reference，也不新增 Core Artifact kind；是否在 B 侧登记为既有 Artifact 由 B 的规范决定。C 只按内容摘要和显式字段消费。
- **lineage 必须显式**；`CLEAN_REFERENCE` / `AUTHORED_DOCUMENT` 的 Bundle 在 repair 中直接拒绝。
- **不包含干净像素、注入参数、评分掩膜或真值**；Hint 是运动元数据，不是参考帧。
- **不包含授权字段**；任何 `repair_roi`/mask/donor_valid 都不能出现在 Bundle 中。

### 4.2 C 侧：授权与结果记录

建议 C 维持两个独立记录（逻辑名，不是正式 Schema）：

```text
Repair Authorization (C-owned, proposed)
|- authorization_id / run_id
|- authorization source (user / controlled stimulus)
|- repair_roi, repair mask roles, per-frame support
|- donor_valid / static_sample / photometric_roi
|- allowed operations, protection_domain, feather
|- mask/config digests
`- no Motion Hint fields

Restoration Result (C-owned, proposed)
|- source/result artifact references, exact time mapping
|- repair region reference, per-region/status/reason
|- UNCHANGED / REPAIRED / UNRESOLVED
|- optional scoring references
`- optional hint_usage audit records (hint ID, tick, interval, purpose, region, status)
```

`hint_usage` 只用于审计“Hint 是否被使用、用在哪里”，不是结果授权来源，也不得把 Hint 写成 `Restoration Result` 的生成者。上述记录均为评审建议；正式采用需要 C 的契约/profile 修订和 G1 评审，本文件不修改 C 契约。

### 4.3 数据流与隔离

```text
B accepted observation evidence
        |
        v
B hint export (read-only, no Document mutation)
        |
        v
Motion Hint Bundle  ----------------------+
                                           |
C explicit masks/config -------------------+--> C hint intake (validate only)
                                           |          |
                                           |          v
C Repair Authorization (independent) -----+--> C planner (may use hint to subtract)
                                                      |
                                                      v
                                          C writer (checks authorization per pixel)
                                                      |
                                                      v
                                             Restoration Result
```

隔离要求：

- Hint intake 不能写授权；planner 不能写授权；writer 不能读 Hint 作为写入许可。
- 授权缺失时，整条链路失败；Hint 不能补授权。
- Hint 只读、不可变；C 不能回写 B 证据或 Document。
- C 的 repair 进程不读取 Document、干净参考、评分数据或 B 的本地工作区。

## 5. 数据映射

### 5.1 B 记录到 C 的映射

| B 记录/字段 | 关键字段 | C 建议用途 | 可用性 | 约束 |
| --- | --- | --- | --- | --- |
| Temporal Identity | `id`、`bindings[]`（tick、observation_id）、provenance | 稳定对象键；判断观测 tick | 可用（观测） | 不是 Entity/动画目标；不得按 ID 相似或 Mask 合并。 |
| R0 Correspondence | 推断的 `status`、`support_score`、`conflict_score`、`displacement`；candidate/inference ID | 校验区间来源；拒绝低支持配对 | 间接可用 | 不直接作为逐帧运动；`SUPPORTED` 是配对证据，不是像素对齐保证。 |
| R1 Promotion | identity provenance（candidate/inference/evidence/policy） | 解析观测链 | 间接可用 | 只证明身份提升，不证明运动幅度。 |
| S0 Translation | `source_tick/target_tick`、observation IDs、`translation.dx/dy` | 观测 tick 上的供体偏移/对齐候选 | 观测可用 | 视空间边界中心位移；无插值/外推；端点须与 C 帧对应。 |
| S4 Similarity | `translation`、`origin`、`rotation_degrees`、`scale`、`fit`、分项状态 | 局部相似变换候选 | 分项可用 | 分项状态独立；整体 REJECTED 不得被分项覆盖；围绕 origin 使用。 |
| Camera Similarity / Consensus | anchor、`relative/source/target_view_transform`、policy | 全局相机对齐候选 | 观测可用 | 需要完整连续链与一致政策；固定相机 C profile 不支持时拒绝/弃权。 |
| Compensated Translation / Similarity | `translation`、rotation、scale、camera 引用、目标 identity | 世界坐标对象运动候选 | 有条件可用 | 不能直接当像素位移；必须与 Camera 视图变换同 tick 组合；当前缺少显式 world origin。 |
| Sparse Policy | `expected_tick_schedule`、`missing_ticks`、`observed_ticks`、`gaps` | 判断可用/缺失 tick | 可用（可用性） | 缺失 tick 无姿态；不得跨越缺口插值；不是遮挡分类。 |
| Motion Target Binding | identity → Group | 识别作者化目标 | 不建议 C 使用 | 只说明作者化绑定；与修复授权无关。 |
| Motion Track | Track/Keyframe/sampled values/provenance | 离线来源/真值 | **禁止 repair 消费** | 作者化动画，不是观测；进入 repair 违反 C 真值隔离。 |
| Keyframe Candidate | candidate status、interval、value | 离线证据审查 | **不建议 C 消费** | 恒速等形状假设；不是观测；无缺失 tick 候选。 |
| Occlusion Evidence | 缺失/遮挡分类、原因、端点 | 保守否决/弃权 | 生产缺失 | 研究/草案；不得当授权；不得自动发现。 |
| Tracking Failure Interval | 首/末失败 tick、逐项原因、邻接观测 | 触发弃权/拒绝 Hint | 生产缺失 | 研究含端点；正式端点规则未冻结。 |
| Video Frame / Timebase | `frame_index`、`source_timestamp`、`tick`、`ticks_per_second`、occurrence | 精确帧联接 | 可用 | 不能整除则拒绝；重复帧按 occurrence 区分。 |
| Coordinate Transform | `from_space/to_space`、origin、单位、系数/规则 | 把 B 坐标映射到 C 帧 | 需显式提供 | 缺失/不可逆/尺寸不符则拒绝；不得隐式缩放。 |
| Restoration Region / Repair Region / Authorization | C 自己的 ROI、mask、donor_valid、static_sample、photometric_roi | 唯一写入许可来源 | C 所有 | 与 Hint 完全分离；Hint 不得生成或扩张。 |
| Restoration Result | C 自己的帧/状态/计数/摘要 | 输出 | C 所有 | Hint 不得成为结果生成者；只能进入审计 provenance。 |

关于 Motion Track：Track 是 `(Group, property)` 的动画定义，含稳定 Track/Keyframe ID、整数 tick、值和插值语义；其作者化 provenance 可以说明它来自哪条观测证据，但 Track 本身仍是作者化结果。只有 Keyframe tick 上的值可能对应观测值，其余 tick 是插值或保持值。即使 provenance 为 `ObservedTranslationTrack`，C 也不应把 Track 当原始观测；若需要证据，应回到底层 S0/S4 区间及其 observation 链。这也是本材料建议 v0 不把 Motion Track 作为 repair Hint 的原因。

### 5.2 状态映射

C 不得升级 B 的状态；映射应是单向的：

| B 状态 / 来源 | C Hint 状态 | C 行为 |
| --- | --- | --- |
| `SUPPORTED` + `OBSERVED` + 同源退化输入 + 完整链 | `USABLE` | 可在授权范围内用于候选排除/对齐验证。 |
| `SUPPORTED` 但 lineage 为 `CLEAN_REFERENCE` / `AUTHORED_DOCUMENT` | `FORBIDDEN_LINEAGE` | 拒绝；不得进入 repair。 |
| `SUPPORTED` 但缺少端点/坐标/时间映射 | `REJECTED_MAPPING` | 拒绝；不得“尽力使用”。 |
| `UNCERTAIN` | `UNUSABLE_UNCERTAIN` | 不可用；回退或弃权。 |
| `REJECTED` | `UNUSABLE_REJECTED` | 拒绝；不得降级为“零运动”。 |
| 声明缺口 / 无 binding | `UNAVAILABLE_GAP` | 缺口 tick 无 Hint；不得插值。 |
| 研究 `UNKNOWN` | `UNAVAILABLE_UNKNOWN` | 不可用；不得推断遮挡原因。 |
| Camera 一致失败 | `UNAVAILABLE_CAMERA` | 拒绝相机 Hint；固定相机 profile 弃权/失败。 |
| 版本/时间/坐标不匹配 | `REJECTED_MAPPING` | 修复前拒绝。 |
| 哈希/ID/政策篡改 | `REJECTED_INTEGRITY` | 整段拒绝；不得部分使用。 |
| 来源 Revision/摘要过期 | `REJECTED_STALE` | 拒绝；要求新 Bundle。 |
| Motion Track / Keyframe Candidate | `FORBIDDEN_AUTHORED` | 拒绝；只可离线使用。 |
| Bundle 未提供 | `ABSENT` | 正常独立运行；记录状态。 |
| 额外 tick/未使用区间 | `IGNORED_UNUSED` | 记录；不得静默截断成已使用。 |

注意：即使缺口桥接区间的端点为 `SUPPORTED`，该区间也只对**端点观测**可用；桥内的缺失 tick 仍是 `UNAVAILABLE_GAP`，不能因为区间状态是 SUPPORTED 就为缺失 tick 生成运动 Hint。

### 5.3 时间、坐标与来源

建议 C 在读取任何 Hint 前完成以下检查：

- **tick 精确映射。** Hint 的 `ticks_per_second`、tick 原点和 C 的帧 tick 必须精确对应；非整数、舍入、丢帧或补帧均拒绝。重复像素帧必须按 occurrence 区分，不能按像素摘要合并。
- **区间端点与 C 帧相邻。** 只有端点正好落在 C 的相邻帧 tick 上，才可作为该帧对的 Hint。跨多个 C 帧的长区间只是端点证据；不得自动细分为逐帧运动，否则细分值属于 `INTERPOLATED`，不能当观测。例如 C 为 12 fps（frame tick `i`），B 为 24 ticks/s 且只在 tick 0/12/24 观测；B 的 0→12 区间跨 6 个 C 帧，只能作为端点证据，不能细分为 0→2、2→4… 的逐帧 Hint。
- **坐标变换显式。** `from_space/to_space`、宽高、原点、y 方向、旋转正方向、单位和系数必须完整；缺失或不可逆则拒绝。B 的正角度按屏幕坐标顺时针；C 必须使用同一约定或显式转换。
- **原点显式。** S4 的 `origin` 是源地标质心；C 不得假设画布中心。当前 compensated similarity 没有单列 world origin，C 不应自行猜测（见 DQ-B2C-04）。
- **来源自包含。** Bundle 应携带数值、Artifact ID 与摘要；路径只是定位信息。C 不应依赖 B 的本地 ArtifactStore 或工作区。
- **来源合法。** `lineage` 必须是 `SAME_DEGRADED_INPUT`；干净参考、Document 动画、注入真值均不可进入 repair。

## 6. 消费规则

### 6.1 准入门槛

建议 C 在使用 Hint 前按顺序检查，任一项失败即 `HINT_UNUSABLE`：

1. Bundle profile/version 受支持；
2. Bundle 摘要与内部引用完整；
3. `lineage = SAME_DEGRADED_INPUT`；
4. 源资产/stream/occurrence 与 C 输入一致；
5. tick/frame/PTS 精确映射；
6. 坐标空间/尺寸/原点/变换可逆；
7. 主体 `temporal_identity_id` 与 `observed_ticks` 完整；
8. 所需区间的 R0→R1→S0/S4 provenance 链完整且 `SUPPORTED`；
9. Camera 区间链完整且政策一致（若使用相机 Hint）；
10. C 的 Repair Authorization 已独立成立。

### 6.2 允许与禁止的使用

建议 v0 只允许：

- 在观测 tick 上排除明显不可靠的供体候选；
- 用端点区间验证两个 C 帧是否属于同一对象/同一运动假设；
- 在授权 ROI 内选择更保守的供体帧或触发 `UNRESOLVED`；
- 记录 Hint 使用审计。

建议 v0 禁止：

- 用 Hint 生成/扩张 `repair_roi`、`repair`、`donor_valid`、`photometric_roi`；
- 用 Hint 把某个像素标记为“可修”或“干净”；
- 用 Hint 合成像素、补帧、补供体或生成 `Restoration Result`；
- 用 Hint 自动支持移动相机 warp（当前 C 无此能力）；
- 用 Hint 覆盖/放宽 C 自身的保真、变化比例或授权检查。

### 6.3 观测、插值、预测与作者化的分界

- **观测**：区间端点有真实 `(tick, observation_id)`，且证据链 SUPPORTED；只在这些 tick 上使用。
- **插值**：没有 binding 的 tick，或 Track/Keyframe 之间的采样；不得使用。
- **预测**：研究假设/外推；默认拒绝。
- **作者化**：Motion Track/Document 动画/干净渲染运动；repair 禁止使用，只留在离线生成与评分。

### 6.4 遮挡、缺口与重现

- 缺口 tick 一律 `UNAVAILABLE_GAP`；不得用前后区间补运动。
- 同一身份重现：新观测 tick 可恢复 Hint；缺口仍不可用。
- 新身份重现：视为新对象；不得合并。
- 遮挡/失败原因只能触发保守否决或弃权，不能生成修复授权。
- 研究 `UNKNOWN` 不是正式遮挡分类；C 不得在报告中把它写成“已确认遮挡”。

### 6.5 低置信度

- 只接受所需分量的 `SUPPORTED`；`UNCERTAIN`/`REJECTED` 不可用。
- 整体状态 REJECTED 优先于任何分项 SUPPORTED。
- C 可以更严格，不能更宽松；不得重算/降低 B 阈值。
- 拒绝后不得回退成零运动；不得用相邻区间补失败区间。
- 拒绝原因进入 C 运行清单；OPTIONAL 模式回退到独立路径。

### 6.6 无 Hint 独立运行

- `OFF` 与 `OPTIONAL` 为 v0 支持模式；`REQUIRED` 不建议在 v0 采用。
- 无 Hint 时 C 的输出必须与 `hint_mode=OFF` 控制运行一致。
- C 的正式验收必须无 Hint 通过；Hint 收益用 hint-on/off 对照单独评估。
- Hint 不可用不得降低 C 的结果质量或状态；若 C 自身证据不足，按 C 规则 `UNRESOLVED`/`PARTIAL`。

## 7. 失败传播

| B 事件 | C 检测 | C 状态 | 允许行为 | 禁止行为 |
| --- | --- | --- | --- | --- |
| R0 `UNCERTAIN` / `REJECTED` | 状态检查 | `HINT_UNUSABLE` | 回退独立路径或弃权 | 当 SUPPORTED 使用；补零运动 |
| S4 某分量 `UNCERTAIN` | 分项检查 | 该分量不可用 | 只用其它 SUPPORTED 分量（若用途允许） | 把分项拼成整体 SUPPORTED |
| 声明缺口 / 缺失 tick | tick/binding 检查 | `UNAVAILABLE_GAP` | 缺口 tick 不用 Hint；必要时 `UNRESOLVED` | 跨缺口插值、跨缺口选供体 |
| Camera 一致失败 | 政策/链检查 | `UNAVAILABLE_CAMERA` | 拒绝 Camera Hint；固定相机 profile 弃权/失败 | 用平均/投票/对象 Hint 替代 |
| 相机/对象混用或 tick 链不等 | 引用检查 | `REJECTED_MAPPING` | 拒绝组合 | 默认按对象或按相机继续 |
| 来源 Revision/摘要过期 | 摘要检查 | `REJECTED_STALE` | 拒绝；要求新 Bundle | 使用旧 Hint 部分结果 |
| 时间/tick 映射不精确 | 时钟检查 | `REJECTED_MAPPING` | 修复前拒绝 | 舍入、丢帧、补帧 |
| 坐标空间/尺寸/原点不符 | 坐标检查 | `REJECTED_MAPPING` | 拒绝 | 隐式缩放/平移 |
| 哈希/ID/政策篡改 | 完整性检查 | `REJECTED_INTEGRITY` | 整段拒绝 | 只丢弃坏字段继续用 |
| lineage 为干净/作者化 | 来源检查 | `FORBIDDEN_LINEAGE` | 拒绝；记录违规 | 任何“研究例外”式静默使用 |
| Hint 落在授权 ROI 外 | 逐像素授权检查 | `HINT_OUT_OF_AUTHORIZATION` | 忽略该建议；授权外像素保持不变 | 扩张 ROI、生成 mask、写入 |
| Hint 缺失 | 输入检查 | `ABSENT` | 正常独立运行 | 把缺失当失败或当零运动 |
| C 修复失败（与 Hint 无关） | C 自身状态 | `UNRESOLVED` / `PARTIAL` / `FAILED` | 记录原因；不写 `SUCCESS` | 回写 B/Document；归因于 Hint 虚假成功 |
| 新身份重现 | identity 检查 | 新主体 | 重新校验；不延续旧供体规则 | 按外观/位置合并身份 |

失败传播原则：

- B 的失败**不自动**成为 C 的失败；仅在 Hint 被声明 REQUIRED 或 Hint 揭示 out-of-profile 时，C 才应失败/弃权。
- C 的失败**不反向**修改 B 或 Document；C 只在自己的派生媒体包内记录。
- 任何失败都不得产生本次运行的 `SUCCESS`；部分修复必须可识别。
- 具体 `CVR-E...` 诊断号与退出码由 C 的 G1 映射决定；本材料不分配新错误码。

## 8. 权限边界

### 8.1 所有权与操作矩阵

下表描述**建议模型**；当前 C 契约没有 Motion Hint 输入，正式采用需 C 的契约修订。表中的“可/不可”用于评审职责分离，不是现行 API 权限。

| 能力 | B 生产者 | C repair 进程 | C 授权/策划 | Core | REVIEW |
| --- | --- | --- | --- | --- | --- |
| 读取源视频/帧 | 可 | 可（仅退化输入） | 可（授权输入） | 不适用 | 可审计 |
| 写 B 观测证据 Artifact | 可 | 不可 | 不可 | 不适用 | 只读 |
| 写 Document/Revision/Track | 仅经 Proposal/Change | 不可 | 不可 | 唯一接受边界 | 只读 |
| 写 C ROI/mask/授权 | 不可 | 不可 | 可（显式） | 不适用 | 只读审计 |
| 写 Restoration Result | 不可 | 可 | 可审阅 | 不适用 | 只读 |
| 读取干净参考/GT/评分 | 不适用 | **禁止** | 仅离线 evaluate/verify | 不适用 | 可审计 |
| 读取 Motion Hint | 不适用 | 可（只读） | 可审阅 | 不适用 | 可审计 |
| 授予修复权限 | 不可 | 不可 | 可（C 授权记录） | 不适用 | 可审查 |
| 用 Hint 做对齐/供体决策 | 不适用 | 仅授权范围内、仅减法 | 可规定 profile | 不适用 | 可审计 |
| 把 Hint 纳入运行身份 | 可提供摘要 | 可记录 | 可规定字段 | 不适用 | 可核验 |
| 批准验收结果 | 不可 | 不可 | 不可 | 不可 | 可建议，策划签收 |

### 8.2 分离机制

建议在实现层也保持分离，而不是只写在文档里：

- **两个输入根。** 授权输入根（mask/config）与 Hint 输入根（只读 Bundle）分开；Hint 根不可写、不可作为 mask 目录的别名。
- **两种校验器。** 授权校验器只认 C 的 ROI/mask/config；Hint 校验器只认 B 的 profile/摘要/来源。两者不共享“通过”状态。
- **写入门。** writer 接收的是 `WritePermit`（来自 C 授权）和 `AlignmentCandidate`（来自 Hint 或 C 自身分析）；只有 `WritePermit` 能决定写入，`AlignmentCandidate` 只能影响候选排序/否决。
- **审计记录。** 运行清单分别记录授权摘要、Hint 摘要、Hint 使用记录和逐帧结果状态；REVIEW 可分别复核。

### 8.3 禁止耦合

- 禁止“有 Hint 就默认有授权”。
- 禁止用 Motion Hint 的 bounding box、Mask、轨迹或可见性推导 `repair_roi`。
- 禁止用 B 的 Object Mask 或 Camera anchor 替代 C 的授权 mask。
- 禁止让 C 的 repair 读取 Document、Track、干净参考或评分数据来“补” Hint。
- 禁止让 B 读取 C 的授权/结果后回写 Document。
- 禁止为 Hint 新增 Core Operation/Change/Schema 字段；Hint 是外部只读证据，不是 Document 语义。
- 禁止把 `Restoration Result` 写成 B 的 Motion Track 或 Keyframe。

## 9. 测试案例

以下为 CI_TEST 评审建议，不是本任务已实现测试。用例应使用独立 Ground Truth，且 repair 运行时移除 B Document、干净参考和评分目录。

| ID | 场景/输入 | 预期 | 覆盖问题 |
| --- | --- | --- | --- |
| B2C-01 同源观测联接 | B 在同一退化输入上产 R0/R1/S0；C 帧 tick 与 occurrence 精确对应 | 只有观测 tick 可用；重复像素不同 occurrence 不合并；无按外观合并 | Q1、Q2 |
| B2C-02 观测 vs 插值 | 观测 tick 0/12/24，查询 tick 6 | tick 6 无 binding，Hint 为不可用/插值；C 不得使用；输出与 hint-off 一致 | Q2、Q5 |
| B2C-03 声明缺口 | 缺失 tick 12，桥接 0→24 | tick 12 `UNAVAILABLE_GAP`；不得跨缺口选供体；需要时 `UNRESOLVED` | Q2、Q3 |
| B2C-04 同身份重现 | 缺口 12–24，观测 0、36；同一 identity | 36 恢复 Hint；缺口仍不可用；无插值 | Q3 |
| B2C-05 不同身份重现 | 缺口后出现新 identity | 新对象；不合并；不延续旧供体规则 | Q3 |
| B2C-06 固定相机 + 对象运动 | Camera 恒等；对象 S0/S4 有效 | 对象 Hint 可用于授权内供体筛选；Camera Hint 为恒等；无授权扩张 | Q1、Q4 |
| B2C-07 移动相机 + 静态对象 | Camera 移动；raw 对象位移非零、compensated 为零 | 只能使用 Camera Hint；不得把 raw 对象位移当对象运动；固定相机 profile 拒绝/弃权 | Q4 |
| B2C-08 相机 + 对象同时运动 | 两条链 tick 对一致 | 仅在都 SUPPORTED 时组合；交叉接线/错 tick 拒绝 | Q4、Q5 |
| B2C-09 低置信度 | R0 `UNCERTAIN`、S4 rotation `UNCERTAIN` | `HINT_UNUSABLE`；回退独立路径；无零运动填充 | Q5 |
| B2C-10 伪造/篡改 | 改 dx、observation ID、policy、摘要 | `REJECTED_INTEGRITY`；修复前拒绝；无写入 | Q5、Q6 |
| B2C-11 版本/时间/坐标不匹配 | 非整数 tick、错 `ticks_per_second`、错尺寸/原点 | `REJECTED_MAPPING`；无隐式缩放/舍入 | Q1、Q5 |
| B2C-12 陈旧/错源 | Hint 来自其他 Revision/资产/旧 Bundle | `REJECTED_STALE`；不得部分使用 | Q5 |
| B2C-13 授权分离 | Hint 建议修复授权 ROI 外区域 | 忽略/拒绝该建议；授权外像素不变；不生成新 ROI/mask | Q6 |
| B2C-14 无 Hint 独立运行 | 不提供 Bundle | `ABSENT`；C 通过 C-GT-01–04；输出与 hint-off 一致 | Q7 |
| B2C-15 不可用 Hint 回退 | 提供损坏/低置信度 Bundle | 输出与 hint-off 一致；仅因 C 自身证据不足才 `UNRESOLVED`/`PARTIAL` | Q5、Q7 |
| B2C-16 作者化真值泄漏 | Bundle 含 Motion Track 采样值/干净来源运动 | `FORBIDDEN_LINEAGE` / `FORBIDDEN_AUTHORED`；拒绝 repair 使用 | Q2、Q6 |
| B2C-17 审计追踪 | Hint 开启且被使用 | 运行清单记录 Bundle 摘要、identity、tick、区间、用途、授权区域、结果；可重放 | Q6 |
| B2C-18 Hint 收益/危害对照 | 同一输入 hint-off / hint-on | 像素差与供体决策可解释；不得以 Hint 替代 C 独立验收；失败保留首轮 | Q7 |

测试证据建议：

- 每个正例必须有 hint-off 对照；不能只检查“是否收到 Hint”。
- 检查实际消费的 interval、tick、供体/对齐决策、授权区域和逐像素结果。
- 检查 repair 运行时无法读取 Document、干净参考、评分目录；B2C-16 是硬反例。
- B2C-01–08 可复用 INT-02/INT-03/INT-05 与 B-GT-03；B2C-13–18 对齐 C-GT-02/04 与 C 的 Q/T 护栏。
- 所有用例保留首个失败，不得以调低阈值或更换区域取得通过。

评审检查清单（建议）：

- [ ] Hint 的 lineage 是 `SAME_DEGRADED_INPUT`，而非干净参考、Document 动画或注入真值。
- [ ] repair 输入中没有 Motion Track、Keyframe 采样值或干净来源运动。
- [ ] C 的 Repair Authorization 在 Hint 接入前已独立成立，且 Hint 未参与 ROI/mask/donor_valid 的生成。
- [ ] 只消费所需分量的 `SUPPORTED` 区间；`UNCERTAIN`/`REJECTED` 未被降级使用。
- [ ] tick/frame/PTS/occurrence 与坐标变换精确匹配，无隐式舍入或缩放。
- [ ] 缺失 tick 未被插值或跨缺口桥接；桥接区间只用于端点观测。
- [ ] Camera 与对象运动有显式参考系/补偿引用，未混用或互加。
- [ ] 授权 ROI 外的 Hint 建议被忽略/拒绝，授权外像素保持不变。
- [ ] hint-off 控制运行与 OPTIONAL 回退运行一致；C 独立验收不依赖 Hint。
- [ ] 若 Hint 影响像素，其摘要进入 C 运行身份；审计记录可重放。

## 10. 待决策问题

| 编号 | 问题 | 本材料建议 | 归属/影响 |
| --- | --- | --- | --- |
| DQ-B2C-01 | B→C Motion Hint 是否进入 P3？覆盖哪个 C profile？ | P3 首期不强制；先完成 C 无 Hint 独立验收和受控同源观测场景，再决定是否作为可选集成项。 | DOC-006 / DOC-007 |
| DQ-B2C-02 | Hint 载体是独立 Bundle 还是让 C 读 Document？ | 独立、不可变、自包含 Bundle；repair 不读 Document。 | B/C 接口 |
| DQ-B2C-03 | 哪些 B 输出可进入 repair？ | 仅同源观测证据；Motion Track、Document 动画、干净渲染运动禁止。 | 权限/隔离 |
| DQ-B2C-04 | 坐标/变换/原点如何冻结？compensated similarity 缺 world origin。 | 显式 `frame_of_reference`、`transform_semantics`、origin、矩阵/系数；v0 C 不做 warp。 | 数据映射 |
| DQ-B2C-05 | tick/frame/PTS/occurrence 如何联接？ | 精确整数映射；不能整除拒绝；重复 occurrence 分开。 | 时间语义 |
| DQ-B2C-06 | 状态/置信度门槛属于谁？ | 只接受所需分量 SUPPORTED；C 可更严不可更松；不新增统一 confidence。 | B/C 政策 |
| DQ-B2C-07 | 是否正式化 Occlusion Evidence / Tracking Failure Interval？ | 建议 B 另立证据切片；C 只消费可用性，不要求自动遮挡分类。 | DOC-006 |
| DQ-B2C-08 | 重现时同一/新 identity 如何处理？ | 同一 identity 可恢复 Hint；新 identity 不合并；人工重锚需审核。 | B/C 身份 |
| DQ-B2C-09 | Motion Track / Keyframe Candidate 是否可用于 C？ | v0 禁止用于 repair；只留在离线生成/评分。 | 权限/真值隔离 |
| DQ-B2C-10 | Hint 摘要是否进入 C run identity？ | 若 Hint 实际影响像素，必须进入；具体字段由 C G1 决定。 | C 契约 |
| DQ-B2C-11 | Hint 是 OPTIONAL 还是 REQUIRED？ | v0 只建议 OFF/OPTIONAL；REQUIRED 未来单独批准。 | C 验收 |
| DQ-B2C-12 | C 是否支持移动相机配准？ | 当前不支持；Camera Hint 在固定相机 profile 只能触发弃权/失败；配准另立项。 | DOC-007 |
| DQ-B2C-13 | 如何评估 Hint 收益/危害？ | hint-off/on 对照、供体/对齐决策审计、像素与护栏；阈值 C 所有。 | CI_TEST / C G1 |

以上问题均需策划线或对应领域负责人审议；本文件不替任何一项作出冻结决定。

## 11. 非目标与非声明

- 不修改正式 Schema、Core Operation/Change、公共 API 或 `svm` CLI。
- 不修改 C 的正式契约、阈值、状态或导出格式。
- 不实现 B→C Hint Adapter、C Hint 读取器或任何测试。
- 不主张当前 C 的 Motion 样本演示可以把 Motion Track 作为 repair 输入。
- 不主张 Hint 能替代 C 的授权、掩膜、供体有效性或独立验收。
- 不主张 B 能提供稠密光流、通用遮挡分类、自动重识别或全帧 warp。
- 不主张 C 已具备移动相机修复或空间配准能力。
- 不冻结 Occlusion Evidence / Tracking Failure Interval 的正式字段或端点规则。
- 不将本文的“建议”视为 `MUST`；正式约束以既有规范及后续 DOC-006/DOC-007 决议为准。

## 12. 参考

- 核心边界：[spec/01-invariants.md](../../spec/01-invariants.md)、[spec/05-system-boundaries.md](../../spec/05-system-boundaries.md)
- B 证据与身份：[spec/35](../../spec/35-temporal-correspondence.md)、[spec/36](../../spec/36-temporal-identity-promotion.md)、[spec/37](../../spec/37-observed-translation-motion.md)、[spec/41](../../spec/41-geometry-aware-similarity-motion.md)
- B 绑定与 Track：[spec/21](../../spec/21-motion-semantics.md)、[spec/38](../../spec/38-explicit-motion-target-binding.md)、[spec/39](../../spec/39-verified-observed-translation-tracks.md)、[spec/40](../../spec/40-observed-translation-track-reauthoring.md)、[spec/43](../../spec/43-verified-observed-scale-tracks.md)、[spec/46](../../spec/46-verified-observed-rotation-tracks.md)
- B 相机/补偿：[spec/49](../../spec/49-synthetic-camera-compensation.md)、[spec/50](../../spec/50-observed-camera-tracks.md)、[spec/51](../../spec/51-shared-camera-multi-object-recovery.md)、[spec/57](../../spec/57-controlled-raster-camera-recovery.md)
- B 缺口/候选：[spec/55](../../spec/55-conservative-sparse-observations.md)、[spec/61](../../spec/61-r2-multi-gap-sparse-evidence.md)、[spec/62](../../spec/62-keyframe-candidate-inference.md)
- B 视频/冻结：[spec/59](../../spec/59-deterministic-video-frame-ingestion.md)、[spec/60](../../spec/60-phase1-d1-freeze.md)
- C 契约：[requirements-v0.1.md](../c-video-repair/requirements-v0.1.md)、[pipeline-contract-v0.1.md](../c-video-repair/pipeline-contract-v0.1.md)、[integration-boundary.md](../c-video-repair/integration-boundary.md)、[acceptance-criteria-v0.1.md](../c-video-repair/acceptance-criteria-v0.1.md)
- 项目文档：[DOMAIN_B_TEMPORAL_MOTION.md](../program/DOMAIN_B_TEMPORAL_MOTION.md)、[DOMAIN_C_VIDEO_RESTORATION.md](../program/DOMAIN_C_VIDEO_RESTORATION.md)、[CROSS_DOMAIN_INTERFACE_CONTRACT.md](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md)、[INTEGRATION_TEST_PLAN.md](../program/INTEGRATION_TEST_PLAN.md)、[GROUND_TRUTH_TEST_PLAN.md](../program/GROUND_TRUTH_TEST_PLAN.md)、[SVM_DECISION_LOG.md](../program/SVM_DECISION_LOG.md)
- 实现与样例：[motion.py](../../prototype/video_restoration/motion.py)、[repair.py](../../prototype/video_restoration/repair.py)、[phase1_demo.py](../../svm/phase1_demo.py)、[video_ingestion.py](../../svm/video_ingestion.py)、[research/studio-motion-reconstruction](../../research/studio-motion-reconstruction/)
