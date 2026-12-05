# DOC-003D · A/B/C Ground Truth、留出集与验收阈值测试设计

SVM-DOC-003D · 2026-12-02 · CI_TEST 独立设计提案。基线 `f4365ffe3f677f88f326d811168e4e6d2779d852`。

本材料定义 A、B、C 三个领域如何各自产生独立真值、如何划分开发/验证/留出集、如何计算指标、如何记录输入输出摘要，以及在同一候选 Commit 下如何运行验收。文中所有**新增阈值**均标注证据等级；**未标注为已冻结的数字不得当作正式验收标准**。本材料不修改 [A/B/C 跨领域接口契约](CROSS_DOMAIN_INTERFACE_CONTRACT.md)、Document Schema、Core、公共 API 或现有测试阈值，也不冻结任何 C 契约。正式阈值须由策划线在 G1/G2 批准并记录。

---

## 0. 结论摘要

1. **三域必须各自有独立真值，不能互为 oracle。** A 用像素格、解析矢量与显式图层标注；B 用解析轨迹、可见性/身份/失败区间表；C 用离线 clean 参考、注入参数与冻结评分区域。生产进程不得读取真值。
2. **现有仓库已有可直接复用的精确真值。** Golden E/F/H/I/J、POP Golden Q、028–039 受控运动/视频、C R1-001/R1-002 合成与 Motion 样例，均可作为开发集和回归输入。它们不足以单独构成正式留出验收。
3. **开发集、验证集、留出集按场景族与种子分离。** 同一 clip 的任何帧不得跨 split；留出集在实现校准前封存，manifest 只公开 SHA 与生成器版本，不公开种子参数。
4. **结构精确性优先于数值阈值。** 身份、索引、tick、PTS、Mask 极性、状态、来源摘要、零假观测、授权外像素不变等，全部按原样精确比较；数值阈值只覆盖允许近似的质量量。
5. **现有冻结上限只在其原夹具/profile 内有效。** 例如 037 的 1 px/0.2°/0.005/0.003/2 px 是 S11C 夹具验收上限，不是通用精度承诺；035 的 1 px/0.5°/0.01/1.5 px 同理。
6. **C 的 30%/20%、IoU 0.98、质心 0.5 px、媒体 MAE 2.0 DN/PSNR 40 dB 等仍是 DRAFT 提案。** 它们有 R1-001/R1-002 开发证据，但没有正式留出结果；本文将其标为 E2，必须经 G1 批准后才能作为正式门槛。
7. **不虚构观测是零容忍项。** 在遮挡、出画、缺失或未知区间报告 `OBSERVED` 或补零运动，直接判失败；这不是可调阈值。
8. **所有正式运行绑定同一候选 Commit。** 工作流 checkout 显式 `candidate_sha`，每个 job 报告实际 HEAD、工具版本、输入/输出 SHA 和首个失败；缺 job、缺真值、缺工具记 `BLOCKED`，不得用旧结果或局部成功替代。

---

## 1. 约束、术语与阈值证据等级

### 1.1 本文性质

- 这是 **测试设计提案**，不是规范修订。所有 `A-GT-*`、`B-GT-*`、`C-GT-*` 是 CI_TEST 内部用例 ID，不是跨域契约记录 ID。
- 所有指标公式、样本、阈值必须先由 CI_TEST 实现并在开发/验证集上核对，再交 REVIEW 审查、策划线批准。批准前不得对外声明某域"通过验收"。
- 本文不改变现有生产者的 `SUPPORTED / UNCERTAIN / REJECTED`、`UNKNOWN`、`UNRESOLVED`、`METRIC_UNDEFINED` 等语义；只定义验收侧如何映射和计数。

### 1.2 阈值证据等级

| 等级 | 含义 | 是否可作为正式通过条件 | 本材料用法 |
| --- | --- | --- | --- |
| **E0** | 规范/测试要求的精确结构相等，或零容忍语义 | 是，但仍需策划确认适用 profile | 像素、ID、tick、PTS、状态、来源、零假观测、授权外不变 |
| **E1** | 某个现有 spec/test 已冻结的数值上限，且只对原夹具/profile 有效 | 仅在该原夹具/profile 内 | 035、037 的误差上限；028 的 `1e-8` 数值相等 |
| **E2** | 已有草案或开发证据的数值门槛，尚未经正式留出确认 | 否，批准前不可 | C 的 30%/20%、IoU 0.98、MAE 2.0 等 |
| **E3** | 本文提出的初始候选值，依据为现有上限/量化尺度/开发测量，但未在验证集上校准 | 否，必须先校准 | A 的 trace 几何 IoU/边界、B 的遮挡恢复率、A 的渲染可见性 |
| **E4** | 无可靠证据，不能设通过阈值 | 否 | 自然图像泛化、自动遮挡重识别、自然视频 Failure Interval 容差 |

### 1.3 判定与状态

程序级结果沿用现有门禁词汇：

| 状态 | 含义 |
| --- | --- |
| `PASS` | 所有必测检查已运行并通过，且真值隔离、来源与确定性检查通过。 |
| `CHANGES_REQUIRED` | 检查已运行，存在实现缺陷、数值不达标、错误接受/拒绝或媒体失败。 |
| `BLOCKED` | 缺真值、缺工具、缺契约批准、必需检查未运行或证据不足；不得计通过。 |

单条指标状态：

| 状态 | 含义 |
| --- | --- |
| `PASS` / `FAIL` | 已计算并对照门槛。 |
| `NOT_APPLICABLE` | 该场景按设计不要求该指标，必须写明原因（如 N0 不使用 M1–M4）。 |
| `METRIC_UNDEFINED` | 必需分母为空、区域为空、输入低于下界或非有限值；该用例失败。 |
| `NOT_RUN` | 未执行；整个用例不得 `PASS`。 |

### 1.4 测试侧不变量

- **T-01 隔离**：生产命令不读取真值目录、clean 参考、注入参数或评分区域；真值只在生产产物封存后由独立评分进程读取。
- **T-02 同源**：每个输入、输出、真值文件都绑定 `file_sha256`；解码帧/掩膜绑定 `pixel_sha256`。路径、文件名、时间戳、主机名不构成身份。
- **T-03 精确优先**：整数索引、tick、PTS、尺寸、Mask 极性、ID、状态、来源链按原样比较；浮点仅在明确声明的指标上使用容差。
- **T-04 不补值**：缺失、遮挡、未知区间不得被零运动、上一帧、插值或占位几何填充。
- **T-05 不平均冲销**：组合场景每个必测指标独立判定；不得用均值或单项优势抵消失败项。
- **T-06 首次结果保留**：留出集第一次正式结果无论通过与否都保留；不得通过重跑挑选结果，不得在看到结果后下调阈值或更换区域。
- **T-07 同候选**：一次验收的所有 job 使用同一 `candidate_sha`；任一 job 的 HEAD 不同即 `BLOCKED`。

### 1.5 E2/E3 阈值校准流程

1. **只用 D/V 校准，H 不参与。** 在看到 H 结果之前冻结候选阈值；H 只用于验证，不用于挑选数值。
2. **逐用例收集分布。** 对每个指标记录每 clip/对象/区间的值、最小值、中位数、最大值和失败原因；不得只报一个聚合均值。
3. **E3 初始候选的校准。** 若所有受支持用例结构检查通过，阈值取 V 集最差值按声明精度取整后加一个**显式声明的余量**（绝对或相对），余量类型与数值写入批准记录。若存在结构性失败，不得用放宽阈值掩盖；应先修实现或把该场景移出支持域。
4. **E2 草案门槛的核对。** 将 D/V 实测值与 C 草案数值对照；若不满足，向策划线报告“草案门槛未在开发/验证集达成”，不得静默下调或更换区域。
5. **冻结记录。** 每条阈值记录：指标 ID、公式版本、候选值、余量、V manifest SHA、校准日期、批准人与生效 profile。未记录者视为 E3/E4，不得用于 `PASS`。

---

## 2. 数据划分、封存与 SHA 登记

### 2.1 三分法

| 集合 | 用途 | 可见性 | 允许的调整 |
| --- | --- | --- | --- |
| **Dev（D）** | 实现校准、回归、调试 | 仓库内公开或受控可重放 | 可迭代；结果只作开发诊断 |
| **Validation（V）** | 公式/区域/工具/候选阈值校准，检查实现是否过拟合 D | CI_TEST 生成并公布 seed 与 SHA，或由独立方按公布参数重建 | 可在 G1 前调整；每次调整记录原因与 SHA |
| **Holdout（H）** | 正式验收 | 仅 CI_TEST/REVIEW/策划线可见；生产环境不可读 | G1 冻结后禁止调整样本、区域、seed 或阈值 |

### 2.2 划分规则

1. 以 **clip / 场景族** 为最小划分单位，不得按帧拆分同一 clip。
2. D/V/H 使用不同的生成 seed 与不同的参数区间；H 的场景族必须覆盖 D 未出现的组合，但仍在已声明的支持域内。
3. 同一源媒体、同一 PNG 字节、同一 SVG 内容不得同时出现在两个 split 的不同 occurrence 中；若必须复用内容，必须按 occurrence 区分并显式记录，不能让生产者据此记忆答案。
4. 负例按故障类型分层抽样；H 至少覆盖每类故障一次，且不得只包含容易反例。
5. 所有 split 先冻结 manifest，再运行。manifest 至少含：生成器/版本、seed 或 seed 摘要、参数、文件 SHA、像素 SHA、真值摘要、适用 profile、预期状态。

跨域同源的 P3 夹具与 Gray8/RGB8 映射另见 [DOC-003C](../planning/DOC-003C-gray8-rgb8-common-frame-mapping.md)；本文的 D/V/H 是按域独立的验收集，共享源 occurrence 不等于共享真值，也不能把一个域的真值交给另一个域的生产者。

### 2.3 封存与访问控制

推荐两种方式，正式验收优先 A：

| 方式 | 做法 | 适用 |
| --- | --- | --- |
| **A. 离线封存** | H 语料与真值保存在仓库外受控位置；仓库只提交 manifest 的 SHA 与公开元数据。验收 job 在受保护环境中挂载。 | 正式 G2/G3 |
| **B. 封存 seed** | 仓库只提交 seed 的 SHA；验收时在独立受保护进程生成 H，生成后立即封存产物并运行评分。 | 验证集或临时专项 |

无论哪种方式，**生产 job 不得同时持有真值和生成参数**；推荐 `produce` 与 `score` 分成两个 job，仅通过产物 artifact 交接。

### 2.4 manifest 与哈希规则

建议的测试侧 manifest（逻辑字段，不是正式 Schema）：

```json
{
  "manifest_id": "gt-a-h1@0.1",
  "domain": "A",
  "profile_id": "a-binary-pixel-edge@0.1",
  "generator": {"id": "...", "version": "..."},
  "seed_commitment": "sha256:<seed-or-secret-digest>",
  "parameters_digest": "sha256:<canonical-json>",
  "truth_digest": "sha256:<canonical-truth-json>",
  "files": [
    {"role": "input", "path": "s1/frame-0000.png", "file_sha256": "sha256:...", "pixel_sha256": "sha256:..."},
    {"role": "truth", "path": "s1/truth.json", "file_sha256": "sha256:..."}
  ]
}
```

- `file_sha256` 哈希文件字节；`pixel_sha256` 哈希解码后的规范像素（RGB 交错或灰度单通道，按行扫描，无行填充）。
- `truth_digest` 用规范 JSON（UTF-8、键按 Unicode 码点排序、紧凑标点、无 BOM、无尾换行）计算。
- 时间、路径、主机名、运行耗时不得进入语义摘要；可另存 `run.log`，但不作为通过依据。
- 输出侧同样登记：每个输出文件的 `file_sha256`、像素类输出的 `pixel_sha256`、以及指标 JSON 的 `file_sha256`。

### 2.5 基线可复用资产的 SHA 锚点

下表是基线 `f4365ff` 的文件 SHA，用作 D 集锚点与 manifest 示例；**它们不是 H 集，也不是验收通过证据**。

| 域 | 资产 | 字节 SHA-256 |
| --- | --- | --- |
| A | `examples/assets/004-structured-trace-source.png` | `d1f0cd47d851ab676dd93f98eb0da94809865bdd5bdc5f67ab81088724310e49` |
| A | `examples/assets/007-contained-components-source.png` | `f53fd9ccf0fd0d6e23fbfbc7e0296e9dcdc7d83f87b94a94532bda430e2d18f6` |
| A | `examples/imported/010-structured-trace.svm.json` | `44be3d52eea8e10a4936dcfd0bfa138279c65f4a5a1f1fb132e5f73d85cb047e` |
| A | `examples/derived/014-contained-analysis/component-analysis.json` | `a43cbe93cf14db13bf5e8ed6c754b76662772809921194cec4974ea1f84438a4` |
| A | `examples/derived/016-layerpeeler-output/layer-foreground.svg` | `918c8c3983f92b13e28c81a513aa8bae21b9b01104ac19376e5127b13be711e5` |
| A | `examples/derived/021-pop-structure/coverage-masks.json` | `848811735ea6c29ee22599760c4b7f5d5c925b150dce0d3a7736e2972bc58a88` |
| A | `examples/derived/021-pop-structure/topmost-coverage-analysis.json` | `960ef70f5517d5e9030bb99ec0e2f248c4117fe6f8878468da05654ee6ce8a66` |
| A | `examples/rendered/004-styled-character.svg` | `74011c2b6a6286f0b26640b37dfdd45d76967c637e8e4987748c4e5e83122abf` |
| B | `examples/028-synthetic-motion-recovery/ground-truth.svm.json` | `9767b9b58bc16680f11ec9e96c670d6e296e7fedf37ef7b6931f53b33b175f4d` |
| B | `examples/028-synthetic-motion-recovery/observations/tick_000.svg` | `5d49f1870599eb3a6a8b079f59f35c2ca8591461e8eb21c633569a8435168cb8` |
| B | `examples/032-repeated-frame-occurrences/ground-truth.svm.json` | `1197c17ca1b403a3f662198caf8f64c71dde1fe21e10e649f2a6756a76e3ae9a` |
| B | `examples/035-controlled-raster-recovery/ground-truth.json` | `2b535bec1bbe6d503097cad513fbdd154e7b07782ed84d485640a1854d727780` |
| B | `examples/035-controlled-raster-recovery/tick_000.png` | `73605a34d12a002ce481125023b4534d49d879a5a43821dba16cc2f1a253707d` |
| B | `examples/037-explicit-multi-object-raster-recovery/ground-truth.json` | `8a32010ffab16a128a4888862e238cd2de8b60065b2a611dccc5e526c0bc6e1e` |
| B | `examples/037-explicit-multi-object-raster-recovery/verification.json` | `398030acaa14864eff04272c34419ae885135118a5526afb917d8771eb80efb5` |
| B | `examples/037-explicit-multi-object-raster-recovery/tick_000.png` | `66b9fc34f0c877cfdd9bbba21d3d6f439aa587cdd92687ccc38bc99aae5cac78` |
| B | `examples/037-explicit-multi-object-raster-recovery/selectors.json` | `536effce605b64a4f457aa62c75677e9fa198294fe05dee4b53391cd8be06ab8` |
| B/C | `examples/038-controlled-video-ingestion/scene.avi` | `92c9d656b3692e122228a6ca2c254f296e2b9c30b7dd8618da9223b2ff03ade5` |
| C | `prototype/video_restoration/evidence/r1-002/metrics.json` | `5bac855554cdcfbe60fb8a0364c0afb782f8afb1ca365bea4fb935c500a0c96d` |
| C | `prototype/video_restoration/evidence/r1-002/run-manifest.json` | `1167d4b4ed19e9228899a61684d1ba413c6549fcafe2f7dd898f4344bb347e6c` |

---

## 3. A 领域 · 视觉结构

### 3.1 A 的独立 Ground Truth 形态

| ID | 真值形态 | 内容 | 适用现有证据 |
| --- | --- | --- | --- |
| A-GT-P | 像素格真值 | 8 位二值像素集合；标注连通域、孔洞、嵌套岛、bbox、面积、质心、是否触边 | Golden H（OpenCV 分析）、Golden F/F.1（Trace 组件） |
| A-GT-V | 解析矢量真值 | 原始路径/矩形/椭圆参数、fill_rule、闭合性、预期 canonical `polygon_set`、预期 Entity/Render Stack | Golden D/E/F、SVG Import、POP P/Q |
| A-GT-L | 图层真值 | 逐像素 `render_order`、`geometric_topmost`、`visible_label`、成对遮挡关系；含“同 bbox 不同覆盖”反例 | POP Q、LayerPeeler、LayerD |
| A-GT-R | 拒绝/弃权真值 | 每个负例的预期结果类别（`REJECT`/`ABSTAIN`/`UNKNOWN`）、原因类别、禁止产生的副作用 | Golden H/I/J、POP 候选、受控光栅负例 |

A 的图层真值必须区分四种“顺序”，不得混用：

1. **Render Stack 顺序**：Document 中显式条目次序。
2. **几何 topmost 覆盖**：POP Q 的逐像素最后覆盖者（不是可见性）。
3. **渲染可见标签**：按 alpha/遮挡合成后的可见对象。
4. **语义/深度候选**：LayerD 或 LayerPeeler 证据中的顺序假设，接受前不改变 Render Stack。

### 3.2 A 指标表

记号：`Ω` 为画布像素集合；`M_gt`、`M_cand` 为二值 Mask；`|·|` 为像素或集合计数。所有对象级指标先按 GT 对象分别计算，再报告宏平均；不得只报全图平均。

| ID | 指标 | 计算方式 | 适用 | 证据等级 |
| --- | --- | --- | --- | --- |
| A-M1 | Mask 精确一致 | `(M_gt XOR M_cand) == 0`；否则同时报告不一致像素数与位置摘要 | 受支持的二值/灰度合成输入 | E0 |
| A-M2 | Mask IoU | `\|M_gt ∩ M_cand\| / \|M_gt ∪ M_cand\|`；若并集为空，双方必须都为空，否则 `METRIC_UNDEFINED`/失败 | 近似分割、抗锯齿输入 | E0（精确集）/ E3（近似） |
| A-M3 | 连通域计数与匹配 | GT 与候选按 IoU 最大一对一匹配（IoU ≥0.5，平局按候选 ID 全序），报告 TP/FP/FN、计数误差、未匹配面积 | 连通域分解 | E0（受控） |
| A-M4 | 孔洞与嵌套拓扑 | 对每个匹配成分比较 contour tree：孔洞数、父子深度、每个孔洞的归属；精确集合相等 | Trace 组件 | E0 |
| A-M5 | 几何边界误差 | 对 GT/候选 Mask 的边界像素做有向距离变换，报告平均对称边界距离、最大对称距离、面积相对误差；解析矢量另比 canonical `polygon_set` 精确相等 | Trace/PathToPolygon | E0（解析）/ E3（栅格化近似） |
| A-M6a | 几何 topmost 覆盖 | 逐像素比较 GT `geometric_topmost` 标签；报告一致率、按对象覆盖像素数、覆盖守恒 `full = topmost + incoming` | POP Q 类场景 | E0 |
| A-M6b | 渲染可见顺序 | 用固定版本 resvg 将候选 SVG 光栅化，按 GT `visible_label`/颜色规则比较逐像素标签一致率与轮廓 IoU | 渲染层可见性 | E3 |
| A-M7 | SVG 输出一致性 | 现有冻结 Golden：与冻结 SVG 字节相等；新夹具：独立 oracle 的 canonical SVG 语义相等（元素、属性、数值规范形式、顺序）并另报光栅 IoU | Renderer/import | E0（冻结）/ E3（新） |
| A-M8 | 拒绝/弃权正确性 | 对每个负例比较预期类别与候选类别、原因类别；`false_promotion` = 不支持输入却被接受/创建 Entity/Track/Render Stack，必须为 0 | 负例集 | E0 |
| A-M9 | 结构身份稳定 | 重求值后 Entity/Operation/Output Slot ID 不变；`SplitEntity` 为父保留、子新 ID；事务失败无部分提交 | Golden A/B/G | E0 |

A-M3 的 IoU 0.5 只是指标匹配定义，不是验收通过阈值；受控精确集可直接按标注身份匹配。

补充报告项（不作为单独通过门槛，但必须记录）：

- 每个连通域的 `bounds`、`pixel_area`、`centroid`、`component_digest`。
- 每个孔洞的父对象、深度、面积。
- 图层对的“谁覆盖谁”与覆盖像素数。
- 输入/输出/真值的 `file_sha256` 与像素类 `pixel_sha256`。

### 3.3 A 候选阈值表

| ID | 阈值 | 值 | 依据 | 等级 | 状态 |
| --- | --- | --- | --- | --- | --- |
| A-T1 | 受支持二值输入的 Mask/连通域/孔洞/统计 | 全部精确相等 | Golden H、Golden F/F.1、现有 unittest | E0 | 可执行回归 |
| A-T2 | 解析矢量导入的 canonical `polygon_set` | 精确相等；无孔洞丢失；fill_rule 正确 | Golden D/E/F、PathToPolygon | E0 | 可执行回归 |
| A-T3 | 非抗锯齿受控 Trace 几何 | IoU ≥0.99；面积相对误差 ≤1%；平均边界距离 ≤0.5 px；最大边界距离 ≤1.0 px | 像素边界/中心量化尺度为 1 px；spec/56 的 DP epsilon 为 1 px；**未在当前 Golden 上测量** | E3 | 待 V 集校准 |
| A-T4 | POP 几何 topmost | 逐像素精确；覆盖守恒精确；783 条关系不得漂移 | spec/27、`test_pop_structure_adapter.py` | E0 | 可执行回归 |
| A-T5 | 渲染可见层 | 标签一致率 ≥0.995；轮廓 IoU ≥0.99；同 bbox 不同覆盖反例必须精确 | 需先固定 resvg 版本与颜色规则；**未校准** | E3 | 待 V 集校准 |
| A-T6 | 冻结 SVG | 字节相等 | `examples/rendered/004-styled-character.svg` 等 | E0 | 可执行回归 |
| A-T7 | 新夹具 SVG | canonical 语义相等；光栅 IoU ≥0.999 | 需独立 oracle；**未校准** | E3 | 待 V 集校准 |
| A-T8 | 拒绝/弃权 | 预期类别与原因精确；`false_promotion = 0` | spec/16、17、27、28、56 | E0 | 可执行回归 |
| A-T9 | 身份 | Entity/Operation/Slot 精确；Split 新 ID | Golden A/B/G | E0 | 可执行回归 |

**重要限制**：A-T3/A-T5/A-T7 是初始候选，不是已批准门槛。若 V 集测量显示当前实现达不到，不得直接降低数值；应先判断是测量口径、样本难度还是实现缺陷，再由策划线决定是否修订。自然图像、抗锯齿边缘、复杂遮挡不在当前支持域内，标 E4。

### 3.4 A 样本设计

| split | 样本 | 目的 |
| --- | --- | --- |
| **D** | Golden E/F/F.1/H/I/J、POP P/Q、LayerPeeler 016、LayerD、SVG 冻结 Golden、004 渲染 Golden | 现有回归与语义基线 |
| **V** | CI_TEST 生成的像素格：单连通、孔洞、孔内岛、两个断开成分、1×1、触边、空 Mask、纯色/多灰度；解析矢量：矩形、椭圆、带孔路径、布尔结果、同 bbox 不同覆盖的层堆 | 校准 A-T3/A-T5/A-T7，检查实现是否只记住 Golden |
| **H** | 封存 seed 的不同形状族与不同图层组合；仍限受支持输入；负例覆盖每类拒绝/弃权；不含自然图像 | 正式验收 |

V/H 生成器应输出：

```text
<clip>/
  input/            # PNG / SVG / POP 证据
  truth/pixels.json # 像素集合、连通域、孔洞、bbox、面积、质心
  truth/vector.json # 路径/参数、fill_rule、预期 polygon_set
  truth/layers.json # render_order / geometric_topmost / visible_label / 成对关系
  truth/expected.json # 每个用例的预期结果类别与原因类别
  manifest.json     # 文件/像素 SHA、生成器、seed 承诺、参数摘要
```

### 3.5 A 正向、反向与边界用例

| ID | 类型 | 夹具 | 期望 |
| --- | --- | --- | --- |
| A-P-01 | 正向 | 单连通矩形二值 Mask | 1 个成分；孔洞 0；bbox/面积/质心精确；接受后 Entity/Operation 符合 Golden H |
| A-P-02 | 正向 | 外环 + 孔洞 + 孔内岛 | 1 个 compound Entity；3 个 subpath；孔洞归属与填充规则精确 |
| A-P-03 | 正向 | 两个断开成分 | 2 个 Entity；排序确定；一次原子接受；一个重求值不失效另一个 |
| A-P-04 | 正向 | 解析 SVG 路径/布尔/矩形 | canonical `polygon_set` 精确；FINAL SVG 字节稳定 |
| A-P-05 | 正向 | POP 两个重叠 primitive | full/topmost mask 精确；覆盖守恒；不改变 Render Stack |
| A-P-06 | 正向 | LayerPeeler 两层快照 | 层文件归一化；顺序与来源精确；接受后渲染顺序符合快照 |
| A-N-01 | 反向 | 有 alpha / 非 gray8 / 非 PNG | 拒绝；不产生 Mask/Entity |
| A-N-02 | 反向 | 受控光栅有孔洞/多轮廓/嵌套岛 | 拒绝；不产出占位几何 |
| A-N-03 | 反向 | 1×1 / 空 / 退化轮廓 | 拒绝；无退化 polygon |
| A-N-04 | 反向 | 伪造 analysis/mask/PNG 来源 | 原子拒绝；Revision 不变 |
| A-N-05 | 反向 | 过期 Proposal / 非 head | 拒绝；无部分提交 |
| A-N-06 | 反向 | 无依据的 Layer Candidate | 保持 `UNCERTAIN`/未确认；不得自动进入 Render Stack |
| A-N-07 | 反向 | 同 bbox 不同覆盖的候选 | 不得用 bbox/IoU 单独判定顺序；必须按覆盖证据 |
| A-B-01 | 边界 | 面积恰好 256 px²、顶点恰好 3/32、边恰好 8 px | 按 spec/56 的包含/排除规则精确判定；边界值语义必须在测试中写明 |
| A-B-02 | 边界 | 前景像素在 `(0,0)` / 触边 | `pixel-edge` 几何为 `[0,0]-[1,1]`；无半像素偏移；触边策略按批准决定 |
| A-B-03 | 边界 | 同一 Mask 不同 threshold/tolerance | policy/Artifact ID 改变；不得复用旧 ID |
| A-B-04 | 边界 | 同一输入两次运行 | 字节、ID、Proposal 完全一致 |
| A-B-05 | 边界 | 全空 Mask / 全前景 Mask | 按支持域明确拒绝或产生唯一确定结果，不得崩溃或静默接受 |

### 3.6 A 测试命令

现有可直接运行：

```powershell
New-Item -ItemType Directory -Force build/gt-a | Out-Null
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p "test_*trace*.py" -v
python -m unittest discover -s tests -p "test_opencv_analysis_adapter.py" -v
python -m unittest discover -s tests -p "test_entity_reconciliation.py" -v
python -m unittest discover -s tests -p "test_pop_*.py" -v
python -m unittest discover -s tests -p "test_svg_*.py" -v
python -m unittest discover -s tests -p "test_path_to_polygon_contract.py" -v
svm validate examples/imported/010-structured-trace.svm.json
svm render-svg examples/imported/010-structured-trace.svm.json --geometry-backend shapely --output build/gt-a/golden-f.svg --view-box 0 0 120 90
```

拟议验收入口（**尚未实现，仅作设计**）：

```powershell
python -m tools.acceptance.gt_a --manifest fixtures/acceptance/a-h1/manifest.json --output build/acceptance/a-h1 --report build/acceptance/a-h1-report.json
```

---

## 4. B 领域 · 时序运动

### 4.1 B 的独立 Ground Truth 形态

| ID | 真值形态 | 内容 | 适用现有证据 |
| --- | --- | --- | --- |
| B-GT-T | 解析轨迹表 | 每个计划 tick 的对象/相机位姿：`translate.x/y`、`rotation_degrees`、`scale`；固定 origin；坐标约定 | 028/029/030/031/033/034/035/036/037 |
| B-GT-V | 可见性/身份表 | 每对象逐 tick `VISIBLE/OCCLUDED/OUT_OF_FRAME/UNKNOWN`；遮挡区间、出画区间、缺失原因；跨帧身份映射 | 032/034/036/037、研究 fixture |
| B-GT-F | 失败区间表 | 首/末失败 tick（含端点）、逐 tick 缺失、原因、前后可用观测 | 034/035/036/037、spec/55/61 |
| B-GT-D | 诱饵/重复表 | 相同外观诱饵的出现/消失 tick、重复帧 occurrence、同字节不同 tick | 032、研究诊断、spec/53/59 |
| B-GT-P | 来源/绑定真值 | 显式 component selector、Temporal Identity、Motion Target Binding、预期 Track 目标与属性 | 037 selectors/verification、039 config |

B 真值必须按 **实际观测** 与 **插值/求值样本** 分开记录。真值表不得直接作为生产者输入；生产只接收帧/观测 Artifact、显式选择与绑定。

### 4.2 B 指标表

记号：计划 tick 集合 `T`；对象 `o`；`p_t(o)` 为真值位置；`p̂_t(o)` 为候选观测或求值位置；`vis_t(o)` 为真值可见性；`F_gt`、`F_cand` 为失败 tick 集合。

| ID | 指标 | 计算方式 | 报告拆分 | 证据等级 |
| --- | --- | --- | --- | --- |
| B-M1 | 可见观测覆盖率 | `# {t ∈ T : vis_t=VISIBLE 且 candidate=OBSERVED} / # {t : vis_t=VISIBLE}` | 按对象、按属性 | E0（支持域）/ E3（阈值） |
| B-M2 | 位置/平移误差 | 对每个可见且被观测的 tick：`e_t = \|\|p̂_t - p_t\|\|₂`；报告均值、最大值、RMSE | 按对象、按区间；插值样本单列 | E1（受控夹具）/ E3（新 profile） |
| B-M3 | 旋转误差 | `wrap180(θ̂_t - θ_t)` 的绝对值；报告均值、最大值（度） | 按对象、按方向符号 | E1（受控夹具） |
| B-M4 | 等比缩放误差 | `\|ŝ_t - s_t\|`（绝对比值）；报告均值、最大值 | 按对象/相机 | E1（受控夹具） |
| B-M5 | 轨迹误差 | 对所有有真值的求值 tick：位置 RMSE 与最大误差；可分 observed / interpolated；必要时报告按路径长度归一化的 nRMSE | 按对象、按区间 | E1（受控）/ E4（自然） |
| B-M6a | 显式身份错误 | 交叉绑定/错目标/冲突身份计数；任何非零即失败 | 按绑定/Track | E0 |
| B-M6b | 自动跟踪身份切换 | 研究 profile：相邻观测间 subject 标签改变次数 / 转移次数；错关联到诱饵计数 | 按对象、按诱饵 | E3（研究） |
| B-M7 | 虚构观测率 | `# {t : vis_t ≠ VISIBLE 且 candidate=OBSERVED} / # {t : vis_t ≠ VISIBLE}`；另计“无观测区间输出零运动/常数位姿”的次数 | 按遮挡/出画/未知分列 | E0（必须为 0） |
| B-M8 | 遮挡后恢复 | 对每个 GT 遮挡/缺口区间 `[a,b]`，找首个 `r ≥ b+1` 且正确观测同一对象/身份的 tick；延迟 `r-(b+1)`；报告恢复率（k tick 内）、错误重识别数、未恢复原因 | 按区间长度、按对象 | E3 |
| B-M9 | Failure Interval 准确率 | 比较 `F_gt` 与 `F_cand`：逐 tick 相等、tick 集合 IoU、首/末端点误差（tick）、原因类别匹配 | 按对象、按区间 | E0（受控/已知日程）/ E4（自然） |
| B-M10 | Motion 参数/几何误差 | 对作者化 Document 在 GT tick 求值，比较 Group/Camera 参数与 GT；另比变换后的顶点/轮廓几何误差 | Camera 与对象分列；不得混用语义 | E1（受控夹具） |
| B-M11 | 来源、确定性与不虚构 | 证据 ID/Track ID 稳定；同输入重复运行一致；生产进程未读取真值；无自动补值 | 按用例 | E0 |

**指标组合规则**：本文的“Tracking Accuracy”由 B-M1（可见观测覆盖）与 B-M2/M3/M4（位姿误差）共同构成，不压成单一分数；“Identity Switch”由 B-M6a（显式绑定错误）和 B-M6b（研究型自动标签切换）分列；“轨迹误差”与“Motion 参数误差”分别由 B-M5 和 B-M10 报告。任何一项致命失败都不能被其他项的高分抵消。分母为 0 时，按场景设计记 `NOT_APPLICABLE`（该场景不含该类 tick）或 `METRIC_UNDEFINED`（应有却缺失）；不得把 `0/0` 当作通过。

### 4.3 B 候选阈值表

| ID | 阈值 | 值 | 依据 | 等级 | 状态 |
| --- | --- | --- | --- | --- | --- |
| B-T1 | 解析 SVG 受控恢复 | 采样位姿与真值差 ≤ `1e-8` | `tests/test_synthetic_motion_recovery.py` 的 `TOLERANCE = 1e-8` | E1 | 原夹具回归 |
| B-T2 | S11B 受控光栅（035） | 平移 ≤1 px；旋转 ≤0.5°；缩放 ≤0.01；变换顶点 ≤1.5 px | spec/56 | E1 | 原夹具回归 |
| B-T3 | S11C 多对象光栅（037） | 目标平移 ≤1 px、旋转 ≤0.2°、缩放 ≤0.005；Camera 平移 ≤1 px、旋转 ≤0.2°、缩放 ≤0.003；几何 ≤2 px | spec/58、`test_multi_object_raster_recovery.py` | E1 | 原夹具回归 |
| B-T4 | 研究型平移跟踪（可选预验收） | 可见平均位置误差 ≤0.5 px；最大 ≤1.0 px；可见覆盖率 ≥0.95；遮挡假观测率 = 0；首帧几何 IoU ≥0.99 | 开发集实测：平均/最大 0 px、覆盖率 79/79、假观测 0/17、IoU 1.0；阈值留出余量 | E2 | 仅限平面纯色平移 profile，待 H 验证 |
| B-T5 | 身份与不虚构 | 显式身份错误 = 0；自动跟踪身份切换候选 = 0；遮挡/缺失假观测 = 0；零运动填充 = 0 | spec/36/55/61 的架构约束 | E0 | 零容忍 |
| B-T6 | 遮挡恢复 | 1 个观测内恢复率 ≥0.90；错误重识别 = 0；未恢复必须 `UNKNOWN` 且有原因 | 受控场景要求显式端点/重锚；开发集可见观测 100%；恢复率未在 H 上测量 | E3 | 待 V/H 校准 |
| B-T7 | Failure Interval | 受控/已知日程：tick 集合与端点精确；自然视频：无经证实的容差 | spec/55/61 显式缺口；现有测试逐 tick 断言 | E0 / E4 | 受控精确；自然不设阈值 |
| B-T8 | Motion 参数一致 | 受控夹具按 B-T1–B-T3；新 profile 无通用阈值 | 不同夹具不能互推 | E1 / E4 | 原夹具回归 |
| B-T9 | 确定性 | 同输入两次运行证据/Track 字节或规范摘要一致 | 现有重复性测试、039 18 文件一致 | E0 | 可执行回归 |

**不虚构观测的判定细则**：

- GT 为 `OCCLUDED`、`OUT_OF_FRAME`、`MISSING`、`UNKNOWN` 时，候选只能输出 `UNKNOWN`/缺失，并带原因；输出 `OBSERVED` 即失败，即使值“接近”真值。
- 遮挡期间输出常量位姿、零位移或上一帧复制，视为虚构观测。
- 插值只允许在已声明支持且有观测端点的区间内；插值样本不得计入 B-M1/B-M2 的“观测精度”，必须单列。
- 同一 PNG 字节在不同 tick 是不同 occurrence；不得合并身份或复用 observation ID（spec/53）。

### 4.4 B 样本设计

| split | 样本 | 目的 |
| --- | --- | --- |
| **D** | 028–039 全部受控夹具；研究 `fixture.py` 的 48 帧平移/遮挡/诱饵样例；R1-002 Motion 96 帧样例 | 现有链路回归与开发校准 |
| **V** | 新解析场景：平移/旋转/缩放/组合、hold→move→hold、重复帧、1 帧与多帧遮挡、出画、不规则日程、共享相机两对象、相同外观诱饵、相机 hold、无观测端点 | 校准 B-T4/B-T6，检查是否只适配 037 |
| **H** | 封存 seed 的不同形状/颜色/轨迹签名；覆盖遮挡+诱饵+重复帧+相机组合；时间基不与 D 相同但仍在支持域；负例覆盖所有拒绝路径 | 正式验收 |

V/H 真值表至少包含：

```json
{
  "timebase_ticks_per_second": 24,
  "ticks": [0, 2, 4],
  "objects": {
    "object-a": {
      "pose": [{"tick": 0, "translate": [0, 0], "rotation_degrees": 0, "scale": 1}],
      "visibility": [{"tick": 0, "state": "VISIBLE"}],
      "failure_intervals": [],
      "identity": "temporal:..."
    }
  },
  "camera": {"pose": [], "convention": "world-to-view"},
  "decoys": [],
  "repeated_frame_occurrences": [],
  "bindings": []
}
```

### 4.5 B 正向、反向与边界用例

| ID | 类型 | 夹具 | 期望 |
| --- | --- | --- | --- |
| B-P-01 | 正向 | 028 解析 SVG 四 tick | 平移/旋转/缩放/顶点误差 ≤1e-8；四条 Track 目标正确 |
| B-P-02 | 正向 | 035 受控光栅单对象 | 四项 S11B 上限内；Track 目标唯一 |
| B-P-03 | 正向 | 037 双对象 + Camera + hold | S11C 上限内；Camera 与对象分开；12 条 Track |
| B-P-04 | 正向 | 032 重复帧 + hold | 同字节不同 occurrence；不合并身份；静止区间零位移有观测支持 |
| B-P-05 | 正向 | 研究 48 帧平移 | 可见对象覆盖率 ≥0.95；假观测 0；身份不切换 |
| B-N-01 | 反向 | 遮挡期间仍报 `OBSERVED` | 失败；直接判虚构观测 |
| B-N-02 | 反向 | 缺失区间补零运动/上一帧 | 失败 |
| B-N-03 | 反向 | 同一局部 Object ID 跨帧自动合并 | 失败；R1 前不得建立 Temporal Identity |
| B-N-04 | 反向 | 相同外观诱饵在真对象消失后出现 | 不得自动认领；保持 `UNKNOWN` 或拒绝 |
| B-N-05 | 反向 | 交叉绑定/错目标/伪造 selector | 原子拒绝；Revision 不变 |
| B-N-06 | 反向 | 过期 Proposal / 非 head | 原子拒绝 |
| B-N-07 | 反向 | AABB 变化被当作旋转/缩放证据 | 不得产出旋转/缩放；必要时 `UNCERTAIN` |
| B-B-01 | 边界 | 源 FPS 不能整除到 Timebase | 拒绝映射；不得取整 |
| B-B-02 | 边界 | 重复帧共享字节、不同 tick | 两个 occurrence/observation；下游采样正确 |
| B-B-03 | 边界 | 遮挡恰好 1 帧 / 恰好等于窗口 | 按显式缺口策略精确判定 |
| B-B-04 | 边界 | 首帧/末帧无邻帧 | 按 spec/55/61 的端点与缺口规则处理 |
| B-B-05 | 边界 | 静止对象 | 零位移只有在有有效观测支持时成立 |
| B-B-06 | 边界 | 对称形状 | 旋转 `UNCERTAIN`；缩放证据可独立保留 |

### 4.6 B 测试命令

现有可直接运行：

```powershell
New-Item -ItemType Directory -Force build/gt-b | Out-Null
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p "test_synthetic_*.py" -v
python -m unittest discover -s tests -p "test_*raster*.py" -v
python -m unittest discover -s tests -p "test_video_*.py" -v
python -m unittest discover -s tests -p "test_phase1_demo.py" -v
python -B -m research.studio-motion-reconstruction.fixture generate build/gt-b/research
python -B -m research.studio-motion-reconstruction.run --input build/gt-b/research/synthetic.avi --seeds build/gt-b/research/seeds.json --output build/gt-b/research/candidate.json
python -B -m research.studio-motion-reconstruction.fixture evaluate build/gt-b/research/fixture.json build/gt-b/research/candidate.json build/gt-b/research/metrics.json
```

拟议验收入口（**尚未实现，仅作设计**）：

```powershell
python -m tools.acceptance.gt_b --manifest fixtures/acceptance/b-h1/manifest.json --output build/acceptance/b-h1 --report build/acceptance/b-h1-report.json
```

---

## 5. C 领域 · 视频修复

C 内部草案用“A 样本/B 样本”指合成与 Motion 来源，容易与研发领域 A/B 混淆。本文统一记为：

- **C-S**：固定合成样本（24 帧、12/1 fps、256×256 RGB8）。
- **C-M**：SVM Motion 来源样本（真实 Document/Revision、FINAL 当前、连续帧）。

### 5.1 C 的独立 Ground Truth 形态

| ID | 真值形态 | 内容 | 适用现有证据 |
| --- | --- | --- | --- |
| C-GT-C | 离线 clean 参考 | 每帧 clean RGB8、逐帧 `file_sha256`/`pixel_sha256` | R1-001 合成 `evaluation/clean`；R1-002 离线参考 |
| C-GT-I | 注入真值 | 闪烁偏移、拖影 lag/opacity、缺陷帧/矩形/颜色/噪声、漂移参数、随机种子 | `fixture.json`、R1-002 注入记录 |
| C-GT-M | 掩膜/区域真值 | `repair_roi`、`repair` 角色（`defect`/`ghost`）、`donor_valid`、`static_sample`、`photometric_roi`、`feather_px`、评估 `E/B/G/I_t` | 合成 `mask/`、`evaluation/edge`、`evaluation/interior`、管线契约 |
| C-GT-P | 运动/对象真值 | 目标中心逐帧轨迹、目标轮廓、参考质心、边缘带；C-M 的 Document/Revision 与采样 tick | 合成 `target_center_xy_by_frame`、R1-002 Motion |
| C-GT-S | 阶段状态真值 | 预期 `REPAIRED/EXPORTED/SCORED/SUCCESS` 或失败码；预期逐帧 `UNCHANGED/REPAIRED/UNRESOLVED` | 管线契约状态与退出码 |

真值只存放在离线评测树；修复进程只接收退化帧、许可掩膜和配置。

### 5.2 C 指标表

公式与现有 C 草案一致，正式公式 ID 直接沿用，避免另造一套：

| ID | 指标 | 计算方式 | 输入下界 / 判定口径 | 证据等级 |
| --- | --- | --- | --- | --- |
| `cvr-metric-roi-mae@0.1-r1.002` | M1 局部修复 | `mean(t,p∈E,c) abs(r_t(p,c))`；`r=X-ref`；改善率 `1 - M1(out)/M1(in)` | 0.5 DN | E2 |
| `cvr-metric-flicker@0.1-r1.002` | M2 闪烁 | `mean(t=1..T-1,p∈B,c) abs(r_t(p,c)-r_{t-1}(p,c))`；B 为静态背景、距目标/拖影 ≥2 px | 0.2 DN | E2 |
| `cvr-metric-ghost-residual@0.1-r1.002` | M3 拖影残留 | `mean(t,p∈G,c) max(0,abs(r_t(p,c))-1)`；G 在参考物体轮廓之外 | 1.0 DN | E2 |
| `cvr-metric-appearance@0.1-r1.002` | M4 外观稳定 | 每通道 `m_(t,c)=mean(p∈I_t) r_t(p,c)`；`mean(c) population_std(t,m_(t,c))` | 0.5 DN | E2 |
| C-M1b | 组合改善 | M1–M4 各自 `1 - metric(out)/metric(in)`；每项独立判定 | 同上 | E2 |
| C-Q1/Q9 | 授权外不变 | 保护域外每个无损像素与输入相同；变化像素数 = 0 | 精确 | E0 |
| C-Q2 | 轮廓 IoU | 逐帧 `IoU(silhouette_out, silhouette_ref)`；分割规则由 fixture 预定义并独立执行 | 精确 | E2 |
| C-Q3 | 质心误差 | 逐帧输出质心到同索引参考质心的欧氏距离 | 精确 | E2 |
| C-Q4/T3 | 同步 | 同索引参考质心必须是最近匹配之一；检查相邻参考帧且不环绕；相同位置并列需报告；展示索引与 PTS 精确对应 | 精确 | E0 |
| C-Q5 | 边缘保持 | `Ee(out)/Ee(in) ≥0.90`；`Ee` 为参考物体 bbox 内亮度梯度幅值等帧权均值 | — | E2 |
| C-Q6 | 外观残差护栏 | S4/H4：`S(out) ≤0.90×S(in)`；其余含组合：`S(out) ≤1.05×S(in)` | — | E2 |
| C-Q7/Q8 | 变更披露 | 分别披露授权掩膜内、羽化扩展区、掩膜外光度授权内的变化像素数；局部替换不得越过 repair 掩膜 | 精确 | E0 |
| C-Q10 | 变更比例 | 每帧改变 ROI 像素比例 ≤ 配置上限（默认 1/4） | 精确 | E2 |
| C-T1 | 静态亮度时序 | 静态背景评分掩膜 B 逐帧平均亮度总体标准差 ≤ 输入相应指标 +0.2 DN | — | E2 |
| C-T2 | 帧间闪烁 | 静态背景评分掩膜 B 内相邻帧 RGB 变化 MAE 最大值 ≤ 输入相应指标 +1.0 DN | — | E2 |
| C-T4 | 运动真实 | 参考质心轨迹有变化时，输出质心轨迹也必须有变化 | 精确 | E0 |
| C-T5 | 时间对应 | E 区内输出第 t 帧对参考 t 的 MAE ≤ 对参考 t-1 和 t+1 各自的 MAE（只比较存在的邻帧） | 精确 | E0 |
| C-T6 | 静态供体 | B 静态来源 valid 且与目标/拖影距离合格 | 精确 | E0 |
| C-T7 | 端点可用 | 首/末帧需要局部替换时至少两次有效观测，否则 `UNRESOLVED`；正式通过不得有 `UNRESOLVED` | 精确 | E0 |
| C-R1–R3/R7 | 同环境确定性 | PNG 像素与修复语义摘要一致；指标差 ≤ `1e-9`；运行日志时钟不影响身份 | — | E2 |
| C-R4–R6 | 跨平台确定性 | 同一规范 PNG 输入/掩膜/配置下，修复像素与 `pixel_sha256` 一致；指标差 ≤ `1e-9`；逐平台 MP4 解码检查 | — | E2 |
| C-R8 | 真值隔离 | 评测树移走/不可读、输入只读时，修复像素、逐帧结果与语义摘要一致；原始输入 SHA 不变 | 精确 | E0 |
| C-X1–X3 | 无损 PNG | 24 帧、`0000..0023`、256×256 RGB8；文件与像素 SHA 匹配 | 精确 | E0 |
| C-X4–X9 | 媒体结构 | 1 路 H.264 `yuv420p`、0 音轨、BT.709 矩阵、有限范围、sRGB transfer；C-S 单路 256×256、对照 512×256；C-M 单路 W×H、对照 2W×H；逐帧 PTS 精确；时长容差 ±0.01 s | 精确 | E0 |
| C-X10–X11/X15 | 媒体内容 | before/after/comparison 逐 PTS 解码；逐帧 RGB MAE ≤2.0 DN、PSNR ≥40 dB；零误差报正无穷 | — | E2 |
| C-X12–X14 | 可重放与无旧结果 | 摘要重算；run ID 绑定实际输入/配置/算法/候选代码 SHA；标准解码器完整播放；失败不出现 `SUCCESS` | 精确 | E0 |

`METRIC_UNDEFINED` 规则：空 ROI、空 `I_t`、输入低于下界或非有限值时，改善率为 `null`，该用例失败。N0 无退化时，M1–M4 可 `NOT_APPLICABLE` 并写明原因，但 Q1/Q9、编码/解码与同步仍必测。

### 5.3 C 候选阈值表

| ID | 阈值 | 值 | 依据 | 等级 | 状态 |
| --- | --- | --- | --- | --- | --- |
| C-TM | M1–M4 单项改善 | ≥30% | C 验收草案；R1-001/R1-002 开发值均高于此 | E2 | 待 G1 |
| C-TM-C | M1–M4 组合改善 | 每项 ≥20%，不得平均 | C 验收草案 | E2 | 待 G1 |
| C-TQ2 | 轮廓 IoU | ≥0.98 | C 验收草案 | E2 | 待 G1 |
| C-TQ3 | 质心误差 | ≤0.5 px | C 验收草案 | E2 | 待 G1 |
| C-TQ5 | 边缘保持 | `Ee(out)/Ee(in) ≥0.90` | C 验收草案 | E2 | 待 G1 |
| C-TQ6 | 外观残差 | S4/H4 ≤0.90×S(in)；其余 ≤1.05×S(in) | C 验收草案 | E2 | 待 G1 |
| C-TQ10 | 每帧变更比例 | ≤0.25 | C 验收草案 | E2 | 待 G1 |
| C-TT1 | 静态亮度 | ≤输入 +0.2 DN | C 验收草案 | E2 | 待 G1 |
| C-TT2 | 帧间变化 | ≤输入 +1.0 DN | C 验收草案 | E2 | 待 G1 |
| C-TR | 重复性 | 指标差 ≤ `1e-9`；像素/语义摘要一致 | C 验收草案；R1-002 实测逐字节一致 | E2 | 待 G1 |
| C-TX | 媒体内容 | 逐帧 RGB MAE ≤2.0 DN；PSNR ≥40 dB | C 验收草案 | E2 | 待 G1 |
| C-TN0 | 无退化直通 | 全部像素精确不变 | C 验收草案 | E0 | 必测 |
| C-TS | 状态 | 正式 `SUCCESS` 前不得有 `UNRESOLVED`；失败/部分结果不得冒充成功 | C 管线契约 | E0 | 必测 |

**不得直接挪用原型自检阈值**：`defect_after ≤0.5`、`flicker_after ≤0.5`、`ghost_reduced <0.5×`、`appearance == clean`、`edge ±2%`、`outside ROI = 0` 是 R1-002 的原型 profile 门槛（[motion.py](../../prototype/video_restoration/motion.py#L661-L703)），只适用于该 96 帧样例，不是正式 C 验收标准。特别是 R1-002 的拖影残留修复后为 9.98 DN（因供体不足保留 20,237 像素），不能据此要求正式留出“残留必须为 0”。

### 5.4 C 样本设计

| split | 样本 | 目的 |
| --- | --- | --- |
| **D** | R1-001 `S1..S5` 默认 seed `20261109`；R1-002 96 帧 Motion 样例；R1-001 的 `--without` 变体 | 开发校准与现有回归 |
| **V** | 独立 seed 的 `S1..S5`；N0 无退化；反相闪烁、目标穿越供体、持续遮损、首/末帧需修复、重复画面、空/整组空掩膜、掩膜错位、工具失败 | 校准公式/区域/媒体工具，检查实现是否适配默认样例 |
| **H** | 封存不同 seed 的 `H1..H5`；独立 C-M 片段（真实 Document/Revision、FINAL 当前）；clean/reference 与 E/B/G/I_t 区域离线封存 | 正式验收 |

D/V/H 的 C-S 均按 C 契约：24 帧、12/1 fps、256×256 RGB8；C-M 按批准 profile。C-M 样本只用于 C 的修复与媒体验收，不作为 B→C Motion Hint 的观测证据；该边界见 [DOC-003B](../reviews/DOC-003B-motion-hint-video-restoration.md)。每个 clip 的 GT 目录：

```text
<clip>/
  input/            # 退化 RGB8 PNG
  mask/roi|stable|ghost|defect/  # 0/255 灰度 PNG
  config.json
  evaluation/clean|edge|interior/ # 仅离线评分可见
  evaluation/fixture.json         # 注入参数、区域、逐帧中心
  reference-manifest.json         # 文件/像素 SHA、区域 SHA、生成器
```

### 5.5 C 正向、反向与边界用例

| ID | 类型 | 夹具 | 期望 |
| --- | --- | --- | --- |
| C-P-01 | 正向 | S1 局部缺陷 | M1 改善 ≥30%；Q1/Q9 外区不变；媒体完整解码 |
| C-P-02 | 正向 | S2 静态亮度闪烁 | M2 改善 ≥30%；T1/T2 通过 |
| C-P-03 | 正向 | S3 短暂拖影 | M3 改善 ≥30%；未恢复像素明确 `UNRESOLVED` |
| C-P-04 | 正向 | S4 缓慢漂移 | M4 改善 ≥30%；Q6 走 S4 分支 |
| C-P-05 | 正向 | S5 组合 | M1–M4 每项 ≥20%；不允许平均冲销 |
| C-P-06 | 正向 | N0 无退化 | 全部像素不变；M1–M4 `NOT_APPLICABLE`；媒体完好 |
| C-P-07 | 正向 | C-M Motion 片段 | FINAL 当前来源；M/Q/T/X 全部按 profile 通过 |
| C-N-01 | 反向 | 对照视频左右半幅交换但 PTS 不变 | X10–X15 失败；不得 `SUCCESS` |
| C-N-02 | 反向 | 错 PTS / 错序 / VFR / 旋转元数据 | 拒绝；退出码与诊断精确 |
| C-N-03 | 反向 | 损坏 PNG / 缺帧 / 多帧 / 重复索引 | 拒绝；不产生修复帧 |
| C-N-04 | 反向 | 缺授权 ROI / 掩膜全空 / 整组空 | 拒绝或 `BLOCKED`；不得猜测 |
| C-N-05 | 反向 | 越 ROI 写入 / 羽化扩展写入 | Q7/Q8/Q9 失败 |
| C-N-06 | 反向 | 伪造供体 / 不可靠邻域 | 保留原像素并 `UNRESOLVED`，不得硬填 |
| C-N-07 | 反向 | 旧产物/过期运行/中途退出 | 不得发布 `SUCCESS`；保留原运行 |
| C-N-08 | 反向 | 评测树可见或可读 | R8/BLOCKED；正式运行不得开始 |
| C-N-09 | 反向 | 缺 FFmpeg/ffprobe/resvg | `BLOCKED`；不得用近似工具替代 |
| C-B-01 | 边界 | 输入指标恰好等于下界 0.5/0.2/1.0/0.5 DN | 可计算；改善率按未舍入值判定 |
| C-B-02 | 边界 | 改善率恰好 30%/20% | `≥` 判定为通过；不得因展示舍入改变 |
| C-B-03 | 边界 | IoU 恰好 0.98；质心恰好 0.5 px；边缘比 0.90；MAE 2.0；PSNR 40；变更比例 0.25 | 按 `≥`/`≤` 的包含边界精确判定 |
| C-B-04 | 边界 | 1 帧/首帧/末帧需替换 | T7 要求至少两次有效观测，否则 `UNRESOLVED`；正式不得有 `UNRESOLVED` |
| C-B-05 | 边界 | `feather_px = 0` 与 `8` | 保护域与披露规则精确；扩展不授权写入 |
| C-B-06 | 边界 | 同一环境重复运行 / 跨平台 | 像素与语义摘要一致；指标差 ≤1e-9；两平台各自解码检查 |

### 5.6 C 测试命令

现有可直接运行：

```powershell
python -m prototype.video_restoration.synthetic --output build/gt-c/s1 --seed 20261109
python -m prototype.video_restoration.demo --input build/gt-c/s1/input --mask build/gt-c/s1/mask --output build/gt-c/s1-run --ffmpeg ffmpeg --ffprobe ffprobe
python -m prototype.video_restoration.evaluate --run build/gt-c/s1-run --mask build/gt-c/s1/mask --evaluation build/gt-c/s1/evaluation
python -m prototype.video_restoration.motion selfcheck --run build/gt-c/motion --resvg resvg --ffmpeg ffmpeg --ffprobe ffprobe
```

拟议正式入口（**尚未实现，仅作设计**）：

```powershell
python -m tools.acceptance.gt_c --profile c-h1 --input fixtures/acceptance/c-h1/input --masks fixtures/acceptance/c-h1/mask --config fixtures/acceptance/c-h1/config.json --truth fixtures/acceptance/c-h1/evaluation --output build/acceptance/c-h1 --report build/acceptance/c-h1-report.json
```

---

## 6. 统一记录：输入、输出与 SHA

### 6.1 每条用例的记录

| 字段 | 内容 |
| --- | --- |
| `case_id` | 例：`A-P-02`、`B-N-01`、`C-P-05` |
| `profile_id` | 支持域/profile 版本，例：`a-binary-pixel-edge@0.1` |
| `inputs` | 每个输入的相对角色、路径、`file_sha256`、像素类 `pixel_sha256` |
| `truth` | 真值路径、`file_sha256`、`truth_digest`、是否封存 |
| `outputs` | 每个输出的角色、`file_sha256`、像素类 `pixel_sha256` |
| `metrics` | 指标 ID、公式 ID、区域摘要、输入值、输出值、改善率、阈值、状态、原因 |
| `status` | `PASS`/`FAIL`/`NOT_APPLICABLE`/`METRIC_UNDEFINED`/`NOT_RUN` |
| `first_failure` | 首个失败检查 ID、实际/期望、诊断 |
| `environment` | OS、Python、依赖版本、固定外部工具版本与 SHA；不进入语义摘要 |

### 6.2 汇总报告

建议测试侧汇总文件 `acceptance-report.json`（逻辑记录，不是正式契约）：

```json
{
  "schema": "svm-acceptance-run@0.1",
  "domain": "A",
  "candidate_code_sha": "<git sha>",
  "ci_workflow_sha": "<git sha>",
  "baseline_spec_sha": "f4365ffe3f677f88f326d811168e4e6d2779d852",
  "profile_id": "a-h1@0.1",
  "fixture_manifest_sha256": "sha256:...",
  "truth_digest": "sha256:...",
  "sealed": true,
  "environment": {},
  "cases": [],
  "aggregate": {"status": "PASS", "passed": 0, "failed": 0, "blocked": 0}
}
```

### 6.3 哈希与比较规则

- 精确值：整数、布尔、字符串、ID、tick、PTS、尺寸、状态、来源链。
- 浮点：按未舍入值判定；报告保留足够复核精度（展示可六位小数）；确定性复跑允许 `1e-9` 的数值差，但通过判定使用指标公式的未舍入值。
- 像素：RGB8 按 `t,y,x,R,G,B` 固定顺序；灰度按 `t,y,x`；`pixel_sha256` 不含 PNG 行填充与元数据。
- 真值隔离：生产 job 只能拿到 `inputs` 与 `config`；`truth` 只出现在 `score` job。

---

## 7. 同一候选 Commit 下的 CI 运行规划

### 7.1 约束

1. 所有验收 job checkout 显式 `candidate_sha`，并断言 `git rev-parse HEAD` 与输入一致；不允许 `latest`、浮动分支或本地未提交修改。
2. 保留现有 `quality` 四格矩阵（Ubuntu/Windows × Python 3.11/3.12）和 Golden A/B、Proposal 权限回归，不放宽 Ruff/Pyright/unittest。
3. 正式验收的 `produce` 与 `score` 分离；`score` 位于受保护环境，`produce` 无真值访问权限。
4. 所有输出写入全新目录；已有终态目录不得覆盖；失败保留首次证据。
5. 外部工具固定版本与 SHA：resvg、FFmpeg/ffprobe、Python 依赖。缺工具记 `BLOCKED`，不得用不同版本替代后声称通过。

### 7.2 建议 job 结构

| job | 触发 | 执行内容 | 产物 |
| --- | --- | --- | --- |
| `quality` | push/PR | 现有 Ruff/format/lint/Pyright/unittest/Armor/CLI smoke | 现有日志 |
| `gt-a-dev` | push/PR/手动 | A 的 D/V 回归与隔离检查 | `a-report.json`、输入/输出 SHA |
| `gt-b-dev` | push/PR/手动 | B 的 D/V 回归与隔离检查 | `b-report.json` |
| `gt-c-media-dev` | 手动/定时 | C 的 D/V 合成 + 固定工具编码/完整解码 | `c-report.json`、三路媒体 SHA |
| `gt-produce-holdout` | 手动/受保护 tag | 只读 H 输入，运行 A/B/C 生产 | 产物 artifact、`produce-manifest.json` |
| `gt-score-holdout` | 受保护 environment | 下载产物 + 封存真值，独立评分 | `acceptance-report.json`、首次失败 |
| `acceptance-summary` | 所有上述完成 | 汇总同一候选 SHA 的状态；缺 job/缺证据记 `BLOCKED` | 最终状态 |

`gt-c-media-dev` 必须在 Ubuntu 与 Windows 各跑一次以覆盖 C-R4–R6；若平台工具不可得，该平台记 `BLOCKED`，不得用另一平台结果替代。

### 7.3 留出集流程

```text
[protected] 载入 H manifest、封存真值、固定工具版本
      |
      v
[produce] 只读 H 输入/掩膜/配置 -> 产物 artifact（无真值）
      |
      v
[score] 下载产物 -> 读取封存真值 -> 计算指标 -> acceptance-report.json
      |
      v
[summary] 检查 candidate_sha/输入 SHA/工具记录/首个失败 -> PASS/CHANGES_REQUIRED/BLOCKED
```

- `produce` 不挂载真值目录，不注入 truth 环境变量；评分区域、clean 参考与注入参数均不可读。
- `score` 只有在 `produce` 产物封存后才启动；不得在同一进程内先评分再让生产读取结果。
- 第一次正式 H 运行的结果与完整数据保留；后续只能作为复现或缺陷修复后的重新验收，并记录原因与范围。

### 7.4 建议命令序列

```powershell
# 0. 锁定候选
git rev-parse HEAD

# 1. 现有质量门禁
python -m ruff format --check .
python -m ruff check .
python -m pyright
python -m unittest discover -s tests -v

# 2. A/B D/V（拟议入口，未实现）
python -m tools.acceptance.gt_a --manifest fixtures/acceptance/a-v1/manifest.json --output build/acceptance/a-v1 --report build/acceptance/a-v1-report.json
python -m tools.acceptance.gt_b --manifest fixtures/acceptance/b-v1/manifest.json --output build/acceptance/b-v1 --report build/acceptance/b-v1-report.json

# 3. C D/V 与媒体（拟议入口，未实现）
python -m tools.acceptance.gt_c --profile c-v1 --input fixtures/acceptance/c-v1/input --masks fixtures/acceptance/c-v1/mask --config fixtures/acceptance/c-v1/config.json --truth fixtures/acceptance/c-v1/evaluation --output build/acceptance/c-v1 --report build/acceptance/c-v1-report.json

# 4. H（受保护环境，produce 与 score 分离）
python -m tools.acceptance.gt_a --manifest fixtures/acceptance/a-h1/manifest.json --produce-only --output build/acceptance/a-h1
python -m tools.acceptance.gt_a --manifest fixtures/acceptance/a-h1/manifest.json --score-only --input build/acceptance/a-h1 --report build/acceptance/a-h1-report.json
# B/C 同理，C 的 score 需固定 ffprobe 与完整解码
```

所有拟议入口在实现前不得出现在正式 workflow 的必过 job 中；实现后须先通过 D/V 自测，再接入 H。

---

## 8. 失败条件

### 8.1 通用失败

| 条件 | 结果 | 说明 |
| --- | --- | --- |
| 输入/真值/输出 SHA 不符 | `CHANGES_REQUIRED` 或 `BLOCKED` | 输入被篡改/漂移为失败；缺少不可读为阻塞 |
| 生产进程读取了真值/clean/评分区域 | `BLOCKED` | 隔离违规；本次结果作废 |
| 未运行必测项、缺工具、缺批准 | `BLOCKED` | 不得以其他用例通过替代 |
| 旧结果、缓存、上一候选产物冒充本次 | `CHANGES_REQUIRED` | 不以运行成功时间或文件名判定 |
| 指标非有限、分母为空、输入低于下界 | `FAIL`（`METRIC_UNDEFINED`） | 该用例失败 |
| 只在部分指标达标，其他失败 | `CHANGES_REQUIRED` | 不允许平均冲销 |
| 失败后重跑并只保留通过结果 | 流程违规 | 首次结果必须保留 |

### 8.2 分域致命项

| 域 | 致命项 |
| --- | --- |
| A | 错误接受不支持输入并创建 Entity/Track/Render Stack；孔洞/嵌套归属错误；伪造来源被接受；同 bbox 误判层序；身份在重求值中漂移；Split 复用旧 ID |
| B | 遮挡/缺失/未知区间输出 `OBSERVED` 或零运动；同字节不同 occurrence 合并；局部 Object ID 自动成为 Temporal Identity；交叉绑定/错目标被接受；过期 Proposal 被接受；AABB 被当作旋转/缩放证据 |
| C | 授权外像素改变；`UNRESOLVED` 被计为通过；对照半幅错位/错 PTS 未发现；完整解码失败；旧产物发布 `SUCCESS`；真值可见；指标定义域为空仍报通过 |

### 8.3 首失败与重跑

- 每个用例记录首个失败检查、实际值、期望值、诊断；后续检查可继续运行以收集证据，但不得改变首失败结论。
- 确定性复跑只用于确认失败是否稳定或复现缺陷；不得用于“跑到通过”。
- 实现缺陷修复后，使用同一 H 门槛重新验收，记录新 `candidate_sha`、受影响用例和重新运行范围；不得修改 H 样本或阈值。

---

## 9. 待策划批准的阈值汇总

下表是本文需要批准/确认的全部数值门槛。`E0/E1` 已有规范或测试依据，但仍需确认适用于本次验收 profile；`E2/E3` 必须批准后才能用于正式 H。

| 编号 | 域 | 指标 | 候选值 | 等级 | 批准前状态 |
| --- | --- | --- | --- | --- | --- |
| A-01 | A | 受支持二值 Mask/连通域/孔洞/统计 | 精确相等 | E0 | 可回归；确认 profile |
| A-02 | A | 解析矢量 canonical `polygon_set` | 精确相等 | E0 | 可回归；确认 profile |
| A-03 | A | 受控 Trace 几何 | IoU ≥0.99；面积 ≤1%；平均边界 ≤0.5 px；最大 ≤1.0 px | E3 | 待 V 校准 |
| A-04 | A | POP topmost | 逐像素精确；覆盖守恒 | E0 | 可回归 |
| A-05 | A | 渲染可见层 | 标签 ≥0.995；IoU ≥0.99 | E3 | 待 V 校准 |
| A-06 | A | 冻结 SVG | 字节相等 | E0 | 可回归 |
| A-07 | A | 新夹具 SVG | 语义相等；光栅 IoU ≥0.999 | E3 | 待 V 校准 |
| A-08 | A | 拒绝/弃权 | `false_promotion = 0`；原因精确 | E0 | 可回归 |
| B-01 | B | 解析恢复 | ≤1e-8 | E1 | 原夹具回归 |
| B-02 | B | S11B | 1 px / 0.5° / 0.01 / 1.5 px | E1 | 原夹具回归 |
| B-03 | B | S11C | 1 px / 0.2° / 0.005（目标）、0.003（相机）/ 2 px | E1 | 原夹具回归 |
| B-04 | B | 研究平移跟踪 | 平均 ≤0.5 px；最大 ≤1.0 px；覆盖 ≥0.95；假观测 0；IoU ≥0.99 | E2 | 待 H 验证；仅限纯色平移 profile |
| B-05 | B | 身份/不虚构 | 0 错误 | E0 | 零容忍 |
| B-06 | B | 遮挡恢复 | 1 观测内 ≥0.90；错误重识别 0 | E3 | 待 V/H 校准 |
| B-07 | B | Failure Interval | 受控精确；自然无阈值 | E0/E4 | 受控可回归 |
| B-08 | B | 确定性 | 规范摘要一致 | E0 | 可回归 |
| C-01 | C | M1–M4 单项 | ≥30% | E2 | 待 G1 |
| C-02 | C | 组合 | 每项 ≥20% | E2 | 待 G1 |
| C-03 | C | 轮廓 IoU | ≥0.98 | E2 | 待 G1 |
| C-04 | C | 质心误差 | ≤0.5 px | E2 | 待 G1 |
| C-05 | C | 边缘保持 | ≥0.90 | E2 | 待 G1 |
| C-06 | C | 外观残差 | S4/H4 ≤0.90×；其余 ≤1.05× | E2 | 待 G1 |
| C-07 | C | 变更比例 | ≤0.25 | E2 | 待 G1 |
| C-08 | C | T1/T2 | +0.2 DN / +1.0 DN | E2 | 待 G1 |
| C-09 | C | 媒体内容 | MAE ≤2.0 DN；PSNR ≥40 dB | E2 | 待 G1 |
| C-10 | C | 重复性 | 指标差 ≤1e-9 | E2 | 待 G1 |
| C-11 | C | 授权外不变/N0 | 精确 0 变化 | E0 | 必测 |
| C-12 | C | 状态/媒体结构 | 精确；`SUCCESS` 前无 `UNRESOLVED` | E0 | 必测 |

**批准方式建议**：策划线逐项记录“接受/修改/拒绝 + 生效 profile + 批准时的文档 SHA + 冻结日期”。E2/E3 未被明确接受时，对应指标只能报告测量值，不得给出 `PASS`。

---

## 10. 待决定问题

| 编号 | 问题 | 选项 | 建议 |
| --- | --- | --- | --- |
| D-01 | H 集封存方式 | 离线封存 / 封存 seed | 正式 G2/G3 用离线封存；V 用封存 seed |
| D-02 | A 是否纳入自然图像与抗锯齿 | 纳入 / 仅受控 | 首期仅受控；自然图像 E4，不设阈值 |
| D-03 | A 渲染可见层是否纳入首期 | 纳入 / 仅几何 topmost | 先纳入几何 topmost；渲染可见层作 E3 校准 |
| D-04 | B 研究型平移 profile 是否计入正式验收 | 计入 / 仅研究 | 仅研究；正式验收用受控光栅/矢量 |
| D-05 | 遮挡恢复的定义 | 自动重识别 / 显式重锚 | 现有架构只支持显式重锚与端点证据；自动重识别 E4 |
| D-06 | Failure Interval 自然视频容差 | 精确 / 容差 | 首期只做受控/已知日程精确；自然不设 |
| D-07 | C 公式与区域最终版 | 按草案 / 修订 | G1 前用 D/V 校准；修订须保留旧结果 |
| D-08 | C 的 H1–H5 与 C-M 片段选择 | 合成 / Motion / 两者 | 两者都需；任一缺失则 C 板块整体未通过 |
| D-09 | 媒体工具与双平台 | 单平台 / 双平台 | 契约要求跨平台像素一致，建议双平台；缺工具记 BLOCKED |
| D-10 | 阈值批准与变更权限 | 策划线 / REVIEW | 策划线批准；REVIEW 只审查证据 |
| D-11 | 指标展示精度与判定精度 | 六位展示 / 未舍入判定 | 展示六位，判定用未舍入值 |
| D-12 | 报告保留期与访问控制 | 按仓库 / 外部 | 正式结果与首失败长期保留；真值按封存策略控制 |

---

## 11. 附录

### 11.1 现有开发证据（只作校准，不作为正式通过）

| 证据 | 实测/冻结值 | 用途 |
| --- | --- | --- |
| 028 解析 SVG 恢复 | 位姿差 ≤1e-8 | B-T1 依据 |
| 035 S11B | 最大 0.166022 px、0.059408°、0.000469、0.204809 px；组合 0.305979 px、0.027443°、0.000788、0.336113 px；上限 1/0.5/0.01/1.5 | B-T2 依据 |
| 037 S11C | 目标 A/B/Camera 平移 0.678731/0.369452/0.624717 px；旋转 0.085919/0.081817/0.077883°；缩放 0.003163/0.001756/0.000978；几何 0.479816/1.434876/0.585029/0.931734 px；上限 1/0.2/0.005（目标）、0.003（相机）/2 | B-T3 依据 |
| 研究型平移 | 可见平均/最大误差 0 px；可见观测 79/79；遮挡假观测 0/17；首帧 IoU 1.0 | B-T4 候选依据 |
| R1-001 组合样例 | 缺陷 73.772→0；闪烁 std 7.810→0；拖影 26.610→8.170；外观 std 7.810→<1e-6；边缘 6.5→0；全帧 6.537→4.370 | C 开发校准 |
| R1-002 Motion | 缺陷 22.765→0；闪烁 std 5.385→0；拖影 37.087→9.980（改善 73.1%）；外观 std 5.831→2.138（clean 2.138）；边缘 4.497→0；ROI 4.671→0.051；全帧 4.605→1.776；ROI 外变化 0；边缘梯度比 1.0；重复运行逐字节一致 | C 开发校准；说明“残留不要求为 0” |

### 11.2 规范与实现追溯

- A：[spec/12](../../spec/12-path-to-planar-geometry.md)、[spec/13](../../spec/13-bitmap-trace-adapter.md)、[spec/14](../../spec/14-structured-trace-components.md)、[spec/15](../../spec/15-entity-reconciliation.md)、[spec/16](../../spec/16-opencv-artifact-analysis.md)、[spec/17](../../spec/17-component-promotion.md)、[spec/18](../../spec/18-structural-relations.md)、[spec/27](../../spec/27-pop-structure-reconciliation.md)、[spec/28](../../spec/28-conservative-group-candidates.md)、[spec/56](../../spec/56-controlled-raster-observations.md)。
- B：[spec/35](../../spec/35-temporal-correspondence.md)、[spec/36](../../spec/36-temporal-identity-promotion.md)、[spec/37](../../spec/37-observed-translation-motion.md)、[spec/41](../../spec/41-geometry-aware-similarity-motion.md)、[spec/53](../../spec/53-repeated-frame-observation-occurrences.md)、[spec/55](../../spec/55-conservative-sparse-observations.md)、[spec/58](../../spec/58-explicit-multi-object-raster-recovery.md)、[spec/59](../../spec/59-deterministic-video-frame-ingestion.md)、[spec/61](../../spec/61-r2-multi-gap-sparse-evidence.md)、[spec/62](../../spec/62-keyframe-candidate-inference.md)。
- C：[C 验收草案](../c-video-repair/acceptance-criteria-v0.1.md)、[C 管线契约](../c-video-repair/pipeline-contract-v0.1.md)、[C 接入边界](../c-video-repair/integration-boundary.md)、[C 需求](../c-video-repair/requirements-v0.1.md)。
- 现有测试：[test_structured_trace_components.py](../../tests/test_structured_trace_components.py)、[test_opencv_analysis_adapter.py](../../tests/test_opencv_analysis_adapter.py)、[test_pop_structure_adapter.py](../../tests/test_pop_structure_adapter.py)、[test_synthetic_motion_recovery.py](../../tests/test_synthetic_motion_recovery.py)、[test_multi_object_raster_recovery.py](../../tests/test_multi_object_raster_recovery.py)、[test_video_recovery.py](../../tests/test_video_recovery.py)、[test_phase1_demo.py](../../tests/test_phase1_demo.py)。
- 相关评审材料：[DOC-003A](../visual-reconstruction/DOC-003A-mask-geometry-motion-observation.md)、[Ground Truth 计划](GROUND_TRUTH_TEST_PLAN.md)、[覆盖矩阵](ABC_TEST_COVERAGE_MATRIX.md)、[基线报告](CI_BASELINE_REPORT.md)、[质量门禁](SVM_QUALITY_GATES.md)。

### 11.3 明确不改动

- 不修改 `docs/program/CROSS_DOMAIN_INTERFACE_CONTRACT.md` 的任何记录、字段或规则。
- 不新增/修改 Document Schema、Core Operation、Change、Proposal Acceptor、公共 API。
- 不修改现有 spec 的 R0/S0/S4/62 阈值、C 草案公式或现有测试断言。
- 不把本文的 `A-M*`、`B-M*`、`C-M*` 或 `gt-a/b/c` 入口当成正式契约 ID；它们只是 CI_TEST 内部实现约定。
- 不在本提案中实现验收工具、生成器或 workflow；那些必须另立实施任务并通过 D/V 自测与 REVIEW。
