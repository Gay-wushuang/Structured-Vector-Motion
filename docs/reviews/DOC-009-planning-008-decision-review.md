# DOC-009 · PLANNING-008 决策材料核对报告

| 项目 | 内容 |
| --- | --- |
| 状态 | **审查材料 · DRAFT · 未批准 · 非规范** |
| 日期 | 2026-12-02 |
| 工作线 | DOCUMENTATION |
| 任务基线 | `831cc73a5dde1e418315299e665da839bab7fbcc` |
| 被审材料 | [PLANNING-008](../planning/PLANNING-008-p1-interface-freeze-p3-readiness.md)（任务基线 `0ac8b65`） |
| 核对范围 | PLANNING-008 全部 32 项决策；来源、引用、批准角色、依赖、重复、遗漏、冲突、可追溯性 |
| 用途 | 供策划线逐项核对、登记和安排签收；不修改任何正式契约，不宣布 P1/P3 通过 |

本报告只提交审查材料。文中“建议”“宜”不是现行规范条款，也不把任何推荐方案改成 `MUST`。已冻结的 spec、Schema、Core、公共 API 和跨域契约保持原样。

---

## 0. 结论摘要

1. **32 项决策在数量上齐全**：A 领域 6 项、B→C 13 项、共源帧 Profile 6 项、验收门禁 7 项，合计 `6 + 13 + 6 + 7 = 32`。
2. **没有任何一项已在决策日志中登记为“已批准”**。`SVM_DECISION_LOG` 仍只有 DOC-001…DOC-008；DOC-003…DOC-008 均为“待策划决定”。
3. **PLANNING-008 的状态列混合了“能力状态”和“决策状态”**。`已规范/部分规范/冲突/缺口/DRAFT 提案/研究证据` 描述的是底层能力或证据，不是“该决策是否已批准”。文中没有 `待批准`、`已批准` 两个决策状态。
4. **32 项全部处于未批准状态**（DRAFT 提案或形式确认），当前应视为“待批准”。其中 G-01 的底层 E0/E1 规则是“已规范”，但 G-01 自身（确认首期 profile 适用性）仍需批准；这不等于 G-01 已批准。
5. **发现四类结构性问题**：
   - 重复/重叠：`A-06≈CS-03`、`A-03≈CS-05`、`DQ-04≈CS-05`、`DQ-05≈CS-03/CS-04`、`CS-01≈DL-DOC-004` 等。
   - 遗漏/未独立表决：`D-A9/D-A10/D-A11` 只列为“关联项”；`D-A6/D-A8` 的映射未完全承载原问题；DOC-003D 的 12 个 D 项中多项没有一对一的 G 决策。
   - 冲突：A、CS、DQ 三组依赖关系存在循环；计数表 P3-H 为 31 而实际分组合计为 32；P1 计数含条件项但未标注口径；ITP INT-03 仍包含 Hint，与 DQ-01 推荐不同。
   - 无法追溯：32 项没有决策日志 ID；批准记录模板缺少决策状态、替代关系、生效 commit、排除/延后选项。
6. **推荐方案与来源材料存在三处实质漂移**：
   - `A-02`：DOC-003A D-A2 原推荐“Adapter”，PLANNING-008 改推“Artifact Processor 派生 + Adapter 提升”。
   - `A-06`：DOC-003A D-A7 原推荐“occurrence ID 统一含 tick”，PLANNING-008 改推两级身份（source occurrence 不含 tick + observation occurrence 含 tick）。
   - `DQ-B2C-07`：DOC-003B 原建议“B 另立证据切片”，PLANNING-008 改推“首期只用显式缺口政策，正式化延后”。
   这些漂移不一定是错误，但必须作为“推荐方案变更”显式记录，不能当作对来源材料的原位复述。
7. **当前基线已推进到 `831cc73`**。该提交已包含 PLANNING-008、`prototype/mask_geometry/`、`tools/acceptance/` 和 `tests/test_acceptance_*`。PLANNING-008 仍以 `0ac8b65` 为基线，并称 `prototype/mask_geometry/` “未跟踪”；DOC-003D 称验收工具“尚未实现”。这些表述在当前基线已过期。
8. **C7 证据状态未完整引用**。PLANNING-008 引用 C7R 作为实现证据，但未引用 [REVIEW-C7-008](review-c7-008/README.md) 的 `CHANGES_REQUIRED` 结论（授权掩膜摘要未校验、非法 Hint 未全部回退、统计与预览 tick 问题）。这不否定 C7 的实验价值，但影响 DQ-B2C-01/10/11/13 与 CS-06 的 P3-H 就绪判断。
9. **总体判断**：32 项均为待批准；0 项已批准；PLANNING-008 的推荐方案不能直接作为接口冻结或 P1/P3 通过依据。是否进入下一阶段仍应由策划线逐项表决后另作决定。

### 0.1 状态统计

| 状态 | 数量 | 说明 |
| --- | ---: | --- |
| 已批准（有决策日志批准记录） | 0 | 32 项均无批准记录 |
| 待批准（决策状态：DRAFT 提案/形式确认） | 32 | 全部决策行；含 G-01 形式确认 |
| DRAFT（材料性质） | 5 份 | PLANNING-008 与 DOC-003A/B/C/D 均为 DRAFT/非规范；不等于决策状态 |
| 已规范（底层能力/规则） | 1 组 | G-01 引用的 E0/E1 底层行为与精确检查已有规范/测试依据；G-01 决策未批准，E0/E1 分类本身仍是 DOC-003D 的测试侧约定 |
| 部分规范（底层能力/规则） | 2 项 | A-02（S05 已命名 Artifact Processor 角色）、A-04（S14 已规范 Trace 拓扑） |
| 研究/实现证据（非正式契约） | 多项 | B6R、C7R、REVIEW-C7-008、mask_geometry 原型等 |

---

## 1. 核对范围、基线与方法

### 1.1 被审材料

| 材料 | 路径 |
| --- | --- |
| PLANNING-008 | [PLANNING-008](../planning/PLANNING-008-p1-interface-freeze-p3-readiness.md) |
| DOC-003A | [DOC-003A](../visual-reconstruction/DOC-003A-mask-geometry-motion-observation.md) |
| DOC-003B | [DOC-003B](DOC-003B-motion-hint-video-restoration.md) |
| DOC-003C | [DOC-003C](../planning/DOC-003C-gray8-rgb8-common-frame-mapping.md) |
| DOC-003D | [DOC-003D](../program/DOC-003D-ground-truth-holdout-acceptance-thresholds.md) |
| 跨域契约 | [CROSS_DOMAIN_INTERFACE_CONTRACT.md](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md) |
| 集成测试计划 | [INTEGRATION_TEST_PLAN.md](../program/INTEGRATION_TEST_PLAN.md) |
| 决策日志 | [SVM_DECISION_LOG.md](../program/SVM_DECISION_LOG.md) |
| 质量门禁 | [SVM_QUALITY_GATES.md](../program/SVM_QUALITY_GATES.md) |
| 责任矩阵 | [OWNERSHIP_AND_RACI.md](../program/OWNERSHIP_AND_RACI.md) |
| B6 实现报告 | [b-temporal-motion-task6-report.md](b-temporal-motion-task6-report.md) |
| C7 实现报告 | [c7-video-restoration-task7-report.md](c7-video-restoration-task7-report.md) |
| C7 独立审查 | [REVIEW-C7-008](review-c7-008/README.md) |

### 1.2 基线层次

| Commit | 内容 | 与本报告的关系 |
| --- | --- | --- |
| `f4365ff` | DOC-003A/B/C/D | 决策材料的原始基线 |
| `0ac8b65` | B6R、C7R 及相应实现 | PLANNING-008 的任务基线 |
| `831cc73` | PLANNING-008、`prototype/mask_geometry/`、`tools/acceptance/`、`tests/test_acceptance_*` | 本报告的任务基线 |

PLANNING-008 的“基线增量说明”只覆盖到 `0ac8b65`，没有覆盖 `831cc73`。因此本报告对“当前状态”的判断以 `831cc73` 的**已提交内容**为准，并单独标注 PLANNING-008 过期之处。工作区中若存在其他并行任务的未提交修改，不计入本核对。

### 1.3 方法

1. 逐项读取 32 个 Decision ID，核对决策摘要、选项、推荐方案、来源、依赖、批准角色、阻塞标记。
2. 对每个决策回溯到 DOC-003A/B/C/D 的原始问题或决策 ID，判断是一对一、合并、拆分还是新增。
3. 对照 `SVM_DECISION_LOG`、`OWNERSHIP_AND_RACI`、PLANNING-008 §6.4，核对状态与批准角色。
4. 对“依赖任务”列构建有向图，检查环、悬空引用和顺序矛盾。
5. 检查 PLANNING-008 与输入材料的相对链接；44 个链接全部可解析。
6. 检查当前基线相对 PLANNING-008 基线的增量，识别文档漂移。
7. 只输出审查材料，不修改任何被审文件。

### 1.4 不修改声明

- 不修改 `schema/svm-document-v0.1.schema.json`。
- 不修改 `svm/`、Core Operation、Change、Proposal Acceptor、CLI 或公共 API。
- 不修改 `CROSS_DOMAIN_INTERFACE_CONTRACT.md` 的任何记录、字段或规则。
- 不修改 PLANNING-008 或 DOC-003A/B/C/D。
- 不把任何“推荐方案”写成 `MUST`，不冻结 E2/E3 数值，不宣布 P1/P3 通过。
- 本报告只新增 `docs/reviews/DOC-009-planning-008-decision-review.md`。

---

## 2. 文档核对报告

### 2.1 决策数量与分组

| 分组 | ID 范围 | 数量 | P1 前（PLANNING-008 表） | P3 核心 | P3-H | 核对结果 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| A 领域 | A-01…A-06 | 6 | 6 | 6 | 6 | 数量齐全；A-02 状态与来源需修正 |
| B→C | DQ-B2C-01…13 | 13 | 12（其中 2 条件） | 1 | 12 | 数量齐全；P3-H 计数与 DQ-07 条件口径需说明 |
| 共源 Profile | CS-01…CS-06 | 6 | 6 | 6 | 6 | 数量齐全；CS-04 来源不是一对一 |
| 验收门禁 | G-01…G-07 | 7 | 1 | 7 | 7 | 数量齐全；G-04 角色与 D 项覆盖需修正 |
| **合计** |  | **32** | **25** | **20** | **31** | 32 项齐全；列合计存在口径问题 |

**计数问题：**

- A + DQ + CS + G 的分组合计是 `6 + 13 + 6 + 7 = 32`；但 P3-H 列写 31，DQ 行只写 12。差异来自 `DQ-B2C-07` 的“条件阻塞”是否计入，以及 `DQ-B2C-13` 的“仅 P3-H”归类。表格没有脚注说明，读者无法复算。
- P1 列 25 = A 6 + DQ 12 + CS 6 + G-01 1。DQ 的 12 含 2 个条件项（DQ-07、DQ-10）；如果按推荐方案把 P3-H 排除在首期 profile 之外，DQ-10 不应成为 P1 阻塞，P1 计数应为 23 或 24。当前 25 的口径需要明确写成“含条件项上限”。
- 第 6.1 节把 `DQ-B2C-13` 列在“条件 P1 阻塞”下，但同一节文字明确说它“不阻塞 P1 接口文本，但阻塞 P3-H 签收”。这不是 P1 条件阻塞，应移到 P3-H 组。

### 2.2 状态词汇

PLANNING-008 §0.2 定义的是**能力/证据状态**，不是**决策批准状态**：

| PLANNING-008 词汇 | 实际含义 | 是否能表示“决策已批准” |
| --- | --- | --- |
| `已规范` | 有现行 spec 或测试约束，行为可回归 | 否 |
| `部分规范` | 既有路径有规范，目标接口未完整覆盖 | 否 |
| `冲突` | 多个 producer/文档规则不一致 | 否 |
| `缺口` | 规范与实现均未覆盖 | 否 |
| `DRAFT 提案` | 建议未批准 | 否 |
| `研究/实现证据` | 有原型或报告，不是正式契约 | 否 |

本报告建议的**两轴状态**（仅审查建议，不修改 PLANNING-008）：

| 轴 | 取值 | 含义 |
| --- | --- | --- |
| 决策状态 | `DRAFT` / `待批准` / `已批准` | 决策是否已进入表决、是否有批准记录 |
| 能力状态 | `已规范` / `部分规范` / `冲突` / `缺口` / `研究证据` | 底层行为或证据的成熟度 |
| 规范状态（可选） | `已冻结` / `未冻结` | 正式 spec/契约是否冻结；与决策批准不同 |

按此模型：

- **已批准：0 项。** `SVM_DECISION_LOG` 中没有 A-01…G-07 的批准记录。DOC-001 是“已由任务说明确认”，DOC-002 是“现有约束”，都不属于这 32 项。
- **待批准：32 项。** 全部决策行仍是 DRAFT 提案或形式确认。
- **已规范：** 仅指 G-01 引用的 E0/E1 底层行为与精确检查；G-01 自身仍待批准。A-02、A-04 的部分底层行为已规范，但决策未批准。E0/E1 分类本身是 DOC-003D 的测试侧约定，不是正式 spec 条款。
- **DRAFT：** PLANNING-008 与 DOC-003A/B/C/D 全部是 DRAFT/非规范材料。

### 2.3 来源追溯

| 决策组 | 来源 | 追溯质量 | 说明 |
| --- | --- | --- | --- |
| A-01…A-05 | DOC-003A D-A1…D-A5 | 一对一 | 摘要与推荐方向基本一致 |
| A-06 | DOC-003A D-A7 + DOC-003C CS-03 | 合并/漂移 | 原 D-A7 是“统一含 tick”，A-06 改为两级身份 |
| A-02 | DOC-003A D-A2 | 漂移 | 原推荐 Adapter，现推荐 Artifact Processor + Adapter |
| DQ-B2C-01…13 | DOC-003B DQ-B2C-01…13 | 一对一 | 13 项齐全；DQ-07 推荐方案改变 |
| CS-01、CS-02、CS-03、CS-05、CS-06 | DOC-003C 签收项 1–5 | 基本一对一 | CS-03 增加 observation occurrence；CS-04 无独立来源项 |
| CS-04 | DOC-003C 签收项 1/2/3 | 非一对一 | 时间基是新增独立决策，需确认来源 |
| G-01 | DOC-003D §1.2/§9 + QG | 程序性新增 | 没有 DOC-003D D-ID，来源是“确认适用 profile”的要求 |
| G-02…G-07 | DOC-003D D-01…D-12 的子集 | 聚合/拆分 | 多个 D 项被压入一个 G 决策，或多个 D 项只落入 gate 表 |
| G-04 | D-02/D-05/D-06 + E4 表 | 聚合 | 一个决策覆盖多域 E4 排除 |

### 2.4 批准角色核对

PLANNING-008 §6.4 的矩阵：

| 决策组 | 主批准 | 共同签署 | 审查/记录 |
| --- | --- | --- | --- |
| A-01…A-06 | `P` | `DA`；A-03/A-05/A-06 加 `DB`/`DC` | `REV` 审查；`DOC` 记录 |
| DQ-B2C-01…13 | `P` | `DB` + `DC`；DQ-10/11/13 加 `CI` | `REV` 审查；`DOC` 记录 |
| CS-01…CS-06 | `P` | `DA` + `DB` + `DC`；CS-02/03/04/05 加 `CI` | `REV` 审查；`DOC` 记录 |
| G-01…G-07 | `P` | `CI`；域相关项加 `DA`/`DB`/`DC` | `REV` 审查 |

逐项核对发现：

1. **角色列语义混合。** 每项表的“需要批准”列把批准、共同签署、审查、记录混在一起。例如 A-01 把 `REV` 和 `DOC` 列为“需要批准”，而 §6.4 说它们是审查/记录。建议拆成四列，避免把“记录者”误读为“批准者”。
2. **DQ-10 缺少 `P`。** §6.4 规定 `P` 是 DQ 组主批准；DQ-10 的“需要批准”是 `DC + DB + CI + REV`，没有 `P`。这是最明确的角色冲突。
3. **CS-02 缺少 `DC`，CS-04 缺少 `DA`。** §6.4 规定 CS 组共同签署为 `DA + DB + DC`；这两项各缺一个域负责人。
4. **G-04 缺少域负责人。** G-04 覆盖 A 自然图像、B 自动遮挡/重识别、C 配准/泛化等域相关 E4 项，但批准角色只有 `P + CI + REV`，没有 `DA`/`DB`/`DC`。
5. **`CI` 的加入规则不一致。** §6.4 只给 DQ-10/11/13 和 CS-02/03/04/05 加 `CI`，但 DQ-01、DQ-05、DQ-06、DQ-07 和 CS-01 也列了 `CI`。
6. **`DOC` 既被当批准者又被当记录者。** A-01/A-02/A-06、DQ-02、CS-01/CS-02/CS-03 列了 `DOC`，而 §6.4 说 DOC 只记录。
7. **与 RACI 不一致。** [RACI](../program/OWNERSHIP_AND_RACI.md) 把“全项目范围、优先级、接口决议”设为策划 `A/R`，域负责人为 `C`（咨询），文档为 `A/R`（记录）。PLANNING-008 要求域负责人共同签署，强于 RACI 的 `C`。这可能是合理的升级，但必须由策划线确认，不能默认生效。
8. **底层依赖未批准。** RACI、五工作线和 P1 流程本身依赖 `DL-DOC-003`，该决策日志条目仍是“待策划决定”。在 DOC-003 未批准前，PLANNING-008 的批准角色表没有正式依据。

### 2.5 依赖关系核对

PLANNING-008 的“依赖任务”列不是有向无环图。逐项读取后可确认以下循环：

| 循环 | 证据 | 影响 |
| --- | --- | --- |
| A-01 ↔ A-02 | A-01 依赖 A-02…A-06；A-02 依赖 A-01 | 无法按列排序 |
| A-03 ↔ A-04 | A-03 依赖 A-04；A-04 依赖 A-03 | 无法按列排序 |
| A-03 ↔ CS-05 | A-03 依赖 CS-05；CS-05 依赖 A-03 | 跨组循环 |
| A-06 ↔ CS-03 ↔ CS-04 | A-06 依赖 CS-03/CS-04；CS-03 依赖 A-06/CS-04；CS-04 依赖 CS-03 | 跨组循环 |
| CS-01 ↔ CS-03 ↔ CS-04 | CS-01 依赖 CS-03/CS-04；CS-03 依赖 CS-04；CS-04 依赖 CS-01/CS-03 | 组内循环 |
| DQ-01 ↔ DQ-03/10/13 等 | DQ-01 依赖 DQ-02…13；DQ-03、DQ-10、DQ-13 又依赖 DQ-01 | DQ 图高度循环 |
| DQ-02 ↔ DQ-10 | DQ-02 依赖 DQ-10；DQ-10 依赖 DQ-02 | 组内循环 |
| DQ-03 ↔ DQ-09 | DQ-03 依赖 DQ-09；DQ-09 依赖 DQ-03 | 组内循环 |
| DQ-06 ↔ DQ-13 | DQ-06 依赖 DQ-13；DQ-13 依赖 DQ-06 | 组内循环 |
| DQ-07 ↔ DQ-08 | DQ-07 依赖 DQ-08；DQ-08 依赖 DQ-07 | 组内循环 |
| DQ-11 ↔ CS-06 | DQ-11 依赖 CS-06；CS-06 依赖 DQ-11 | 跨组循环 |
| DQ-13 ↔ CS-06 | DQ-13 依赖 CS-06；CS-06 依赖 DQ-13 | 跨组循环 |

PLANNING-008 §6.3 的表决顺序是一个**人工排序**，不是从依赖列推导出的拓扑序。建议把“依赖任务”拆成“硬前置（必须先生效）”和“相关/可并行”，或在表中明确注明“依赖列表示影响关系，不是排序依据”。否则评审者会误以为按依赖列即可排序。

### 2.6 文档引用与基線漂移

**链接检查：** PLANNING-008 的 44 个相对链接全部可解析；DOC-003A/B/C/D、CDC、ITP、QG、RACI 的链接也全部可解析。没有断链。

**引用错误/不精确：**

| 位置 | 问题 | 证据 |
| --- | --- | --- |
| A-05 | “D3D（A-B-02、M-G-05）”把 `M-G-05` 归到 DOC-003D | `M-G-05` 在 DOC-003A §7.1，不在 DOC-003D |
| A-02 | “Artifact Processor 只见于 C 文档” | [S05 §12](../../spec/05-system-boundaries.md) 已定义 Artifact Processor 角色 |
| A-03 | “D3C §4” | DOC-003C 没有编号 §4 标题；应写“转换和时间检查第 4 条” |
| A-06 | “D3C” | 未指明 DOC-003C 的具体小节/条目 |
| 多处 | “D3A-Q2/Q3”等非正式编号 | DOC-003A 的 Q1…Q7 是问题编号，不是章节号；可接受但不精确 |

**基线漂移（当前 `831cc73` 相对 PLANNING-008 的 `0ac8b65`）：**

| 漂移 | 影响 |
| --- | --- |
| `prototype/mask_geometry/` 已在 `831cc73` 提交 | PLANNING-008 §0.4 仍称其“未跟踪”；A-01/A-03 的“当前状态”需要补充该原型证据，但不改变“缺口/冲突”判定 |
| `tools/acceptance/` 与 `tests/test_acceptance_*` 已在 `831cc73` 提交 | DOC-003D 多处“拟议入口（尚未实现，仅作设计）”已过期；G-01…G-07 的证据状态应更新为“harness 存在，阈值未批准” |
| `docs/reviews/review-c7-008/` 已在 `831cc73` 提交 | PLANNING-008 未引用 C7 的 `CHANGES_REQUIRED` 结论 |
| 主测试套件包含 acceptance 测试 | CI 仍只跑 `unittest discover -s tests`，没有 P3/P3-H 专项 job；G-05/G-07 仍未被正式 CI 覆盖 |

**C7 证据状态：**

- C7R 自述“12 项全部通过、COMPLETE”。
- REVIEW-C7-008 的结论是 `CHANGES_REQUIRED`，列出 2 个 P1、2 个 P2 问题。
- PLANNING-008 在 DQ-B2C-01/10/11/13、CS-06 中引用 C7R 作为实现证据，但没有引用该审查结论。
- 这不否定 C7 的实验价值，但 P3-H 的就绪判断不能把 C7R 视为已签收证据。

### 2.7 冻结规范与不改动核对

- 本报告没有修改 `spec/`、`schema/`、`svm/`、`tests/`、CDC、ITP、QG、RACI、决策日志或 PLANNING-008。
- 所有现有 `MUST`/`SHALL` 保持原样。
- 本报告没有把 PLANNING-008 的推荐方案提升为 `MUST`。
- 本报告没有宣布 P1/P3/P3-H 通过。
- 本报告没有冻结任何 E2/E3 阈值。

---

## 3. 决策差异清单

严重度：`高` = 直接阻塞逐项表决或造成可执行歧义；`中` = 需要澄清/登记，但可在表决时一并处理；`低` = 文档一致性问题。

### 3.1 重复与重叠

| ID | 严重度 | 涉及决策 | 差异 | 证据/影响 | 建议处理 |
| --- | --- | --- | --- | --- | --- |
| DR-01 | 高 | A-06、CS-03 | 两项都提出两级 occurrence 身份，推荐内容几乎相同；批准角色、依赖、阻塞标记各自独立 | PLANNING-008 §2.2、§4.2；A-06 与 CS-03 的推荐公式一致 | 合并为一项，或明确“A-06 只负责 A 侧 selector，CS-03 负责跨域 source/observation 键”，并建立主从关系 |
| DR-02 | 高 | A-03、CS-05 | 两项都规定 `sample_convention`、像素边界空间和首期无变换；A-03 还依赖 CS-05 | A-03 推荐 (a)+强制声明；CS-05 推荐“首期同网格、无 crop/rotate/scale/letterbox” | 明确 A-03 管“采样约定”，CS-05 管“跨域坐标变换”；删除重复条款或建立主从 |
| DR-03 | 中 | DQ-04、CS-05 | 两项都涉及 origin、坐标空间、变换系数和可逆性；DQ-04 是 B→C 局部，CS-05 是共源 Profile | DQ-04 推荐显式 `frame_of_reference`/`transform_semantics`/origin；CS-05 推荐首期无变换 | 明确 DQ-04 的坐标记录继承 CS-05；不得各自定义第二套 origin 语义 |
| DR-04 | 中 | DQ-05、CS-03、CS-04 | 三项都覆盖 tick/frame/PTS/occurrence 联接；DQ-05 是 B→C，CS-03/04 是共源 Profile | DQ-05 推荐精确有理时间+整数 tick；CS-03 推荐两级 occurrence；CS-04 推荐共同时钟 | 先批准 CS-03/CS-04，再批准 DQ-05；DQ-05 只引用，不重复定义 |
| DR-05 | 高 | CS-01、DL-DOC-004 | CS-01 与决策日志 DOC-004“P3 选共同素材及媒体 profile”范围重叠；DOC-004 仍待策划决定 | [SVM_DECISION_LOG](../program/SVM_DECISION_LOG.md) DOC-004 | 将 CS-01 登记为 DOC-004 的子决策，或明确 CS-01 取代 DOC-004 的媒体部分（需策划确认） |
| DR-06 | 高 | A-01…A-06、DL-DOC-005 | DOC-005 要求冻结 Mask 交换类型、原点与映射、Layer Candidate、单帧 Object ID；A 组只覆盖其中一部分 | DOC-005 仍待策划决定；A-01/A-03/A-04/A-06 与 D-A9/A10/A11 分散 | 建立 DOC-005 → A-01…A-06 + D-A9/A10/A11 的分解表；不得让两组各自批准 |
| DR-07 | 中 | DQ-01…13、DL-DOC-006；G-01…07、DL-DOC-008；DQ-12/G-02/G-07、DL-DOC-007 | DQ 组与 DOC-006、G 组与 DOC-008、DQ-12/G-02/G-07 与 DOC-007 范围重叠 | 决策日志 DOC-006/007/008 仍待策划决定 | 建立“日志条目 → 子决策”映射；日志条目保留最终签收地位 |

### 3.2 遗漏与未独立表决

| ID | 严重度 | 涉及决策 | 差异 | 证据/影响 | 建议处理 |
| --- | --- | --- | --- | --- | --- |
| DR-08 | 高 | D-A9、D-A10、D-A11 | DOC-003A 的三项决定只列为“关联项”，没有 Decision ID、批准角色或阻塞标记 | PLANNING-008 §2.3；DOC-003A §8 | 至少给出“延后/另立任务/拒绝”的明确处置，不能只写“另立项”而无负责人和时间 |
| DR-09 | 高 | D-A6 → CS-05 | D-A6 的问题是“像素→Document 映射记录位置”；CS-05 只决定“首期同网格/无变换”，没有回答记录位置 | PLANNING-008 §2.3 映射；CS-05 推荐 (a) | 在 CS-05 中增加子项：记录在 Reference import_metadata、Proposal provenance 还是新 canvas；若决定后者，需另立 Schema 评审 |
| DR-10 | 中 | D-A8 → DQ-B2C-03 | D-A8 的问题是“B 是否消费 Mask”；DQ-03 只写“仅同源观测证据”，没有明确 Mask/AABB 的处置 | PLANNING-008 §2.3；DQ-03 行 | 在 DQ-03 的允许/禁止清单中显式写入“Mask 只可作来源引用，不参与匹配/几何”；否则 D-A8 未被承载 |
| DR-11 | 高 | DOC-003D D-02…D-06、D-08、D-11、D-12 | 这些 D 项没有一对一的 G-01…G-07 决策，只落到 gate 表或 G-05/G-06 的宽泛描述 | PLANNING-008 §8.4；DOC-003D §10 | 为每项标注“由哪个 G 决策承载/仅作为 gate 分类/明确延后”；特别是 D-03（A 渲染可见层是否纳入首期）、D-04（B 研究 profile 是否计入正式验收）、D-08（C H1–H5/C-M 选择）、D-11（指标精度）、D-12（报告保留/访问）目前没有独立表决 |
| DR-12 | 中 | CS-04、G-01 | CS-04 在 DOC-003C 的 6 个签收项中没有独立来源；G-01 在 DOC-003D 的 12 个 D 项中没有独立 ID | DOC-003C“策划签收前需逐项决议”1–6；DOC-003D §10 | 标记为“派生决策/程序性决策”，并写明来源条款；不要伪装成一对一映射 |
| DR-13 | 中 | DOC-005、DOC-007、DOC-008 | DOC-005 还要求 POP 行程/LayerD alpha；DOC-007 还要求 C 摄取/导出清单与 CI 覆盖；DOC-008 还要求三域 Demo/GT；32 项未完整覆盖这些 | 决策日志 DOC-005/007/008 | 将这些剩余项列入“未纳入 32 项”的清单，避免读者误以为 32 项已覆盖全部日志义务 |

### 3.3 冲突与循环

| ID | 严重度 | 涉及决策 | 差异 | 证据/影响 | 建议处理 |
| --- | --- | --- | --- | --- | --- |
| DR-14 | 高 | A-01/A-02、A-03/A-04 | 依赖列存在直接互相依赖 | A-01 依赖 A-02…A-06；A-02 依赖 A-01；A-03 依赖 A-04；A-04 依赖 A-03 | 拆成“架构边界（A-01/A-02）”与“拓扑策略（A-03/A-04）”，按 6.3 的人工顺序表决，并在表中注明循环 |
| DR-15 | 高 | A-03/CS-05、A-06/CS-03/CS-04、CS-01/CS-03/CS-04 | 跨组/组内循环 | 见 §2.5 | 先冻结“源 occurrence/timebase/坐标”共用键，再冻结 A 几何；把 CS-01 的子项拆开 |
| DR-16 | 高 | DQ-01…13 | DQ-01 依赖 DQ-02…13，而 DQ-03/10/13 等又依赖 DQ-01；另有 DQ-02↔DQ-10、DQ-03↔DQ-09、DQ-06↔DQ-13、DQ-07↔DQ-08 | PLANNING-008 §3.1–3.4 | 把 DQ-01 改为“范围门”，不依赖全部字段决策；其余 DQ 按“范围→载体→证据→映射→状态→身份→授权→评估”分层 |
| DR-17 | 中 | CS-06、DQ-11、DQ-13 | CS-06 依赖全部 DQ，DQ-11/13 又依赖 CS-06 | PLANNING-008 §3/§4 | 把 CS-06 拆成 C 授权、失败输出、A/B 非授权三部分；避免“全依赖” |
| DR-18 | 高 | DQ-01、ITP INT-03 | ITP INT-03 的通过条件仍写“有效提示和独立授权 ROI”；DQ-01 推荐 P3 核心排除 Hint | [ITP](../program/INTEGRATION_TEST_PLAN.md) INT-03；PLANNING-008 §3.5 已承认需拆分 | 将 ITP 修订列为独立任务，并在 P3 核心签收前完成；否则 P3 核心无法按 DQ-01 执行 |
| DR-19 | 中 | DQ-01/10/11/13、CS-06、C7R | C7R 自述 COMPLETE，REVIEW-C7-008 判 CHANGES_REQUIRED；PLANNING-008 只引 C7R | [REVIEW-C7-008](review-c7-008/README.md) | 在决策材料中并列引用 C7R 与 REVIEW-C7-008；P3-H 签收前关闭 P1/P2 或明确接受残余风险 |
| DR-20 | 中 | 计数表 | P3-H 合计 31 与 32 不一致；P1 25 含条件项；DQ-13 被列在“条件 P1”但实际不阻塞 P1 | PLANNING-008 §0.3、§6.1 | 增加脚注：P3-H 31 = 32 − DQ-07（条件不计）；P1 25 = 无条件 23 + 条件 DQ-07/DQ-10；DQ-13 移到 P3-H |
| DR-21 | 中 | 状态词汇 | 没有 `待批准`/`已批准`；`已规范` 容易被读成“已批准” | PLANNING-008 §0.2；决策日志 | 采用本报告 §2.2 的两轴状态；在每项决策中分别记录决策状态与能力状态 |
| DR-22 | 高 | 32 项 | 32 项没有 `SVM_DECISION_LOG` ID；只有 §6.5 的模板 | 决策日志 DOC-001…008 | 建议登记为 DOC-005/006/007/008 的子项（如 `DOC-005/A-01`），或在日志中新增 A-01…G-07 行；本报告不修改日志 |
| DR-23 | 中 | 批准模板 | 模板只有“接受/修改/拒绝”，没有“排除/延后/仅用于诊断”；缺少决策状态、替代关系、生效 commit、生效 profile 版本 | PLANNING-008 §6.5 | 扩展模板；见 §5.2 |
| DR-24 | 高 | DQ-10 | §6.4 规定 `P` 是 DQ 组主批准；DQ-10 的“需要批准”没有 `P` | PLANNING-008 §3.4、§6.4 | 补 `P`；若有意由 `DC` 主批，需在 §6.4 单独说明 |
| DR-25 | 中 | CS-02、CS-04、G-04 | CS-02 缺 `DC`，CS-04 缺 `DA`，G-04 缺 `DA/DB/DC` | §6.4 vs §4.1/§5.7 | 按 §6.4 补齐，或修改 §6.4 说明例外 |
| DR-26 | 中 | 全部 | “需要批准”列混合批准/共同签署/审查/记录；`CI` 加列规则与 §6.4 不一致；`DOC` 被列为批准者 | §2.4 | 拆成 `主批准/共同签署/审查/记录` 四列 |
| DR-27 | 中 | 全部 | RACI 把域负责人设为 `C`（咨询），PLANNING-008 要求共同签署；RACI 本身依赖未批准的 DOC-003 | RACI；决策日志 DOC-003 | 由策划线确认“共同签署”是否升级 RACI；在 DOC-003 批准前，角色表只能作为建议 |

### 3.4 推荐漂移与追溯

| ID | 严重度 | 涉及决策 | 差异 | 证据/影响 | 建议处理 |
| --- | --- | --- | --- | --- | --- |
| DR-28 | 高 | A-02 | DOC-003A D-A2 推荐 Adapter；PLANNING-008 推荐 Artifact Processor + Adapter；A-02 状态写“缺口”，但 S05 §12 已命名 Artifact Processor | DOC-003A §8 D-A2；[S05 §12](../../spec/05-system-boundaries.md)；PLANNING-008 §2.1 | 把 A-02 状态改为“部分规范”；把“推荐变更”写入决策说明，要求策划确认 |
| DR-29 | 高 | A-06 | DOC-003A D-A7 推荐“occurrence ID 统一含 tick”；PLANNING-008 改为两级身份（source occurrence 不含 tick） | DOC-003A D-A7；PLANNING-008 §2.2/§4.2 | 明确这是“对 D-A7 的修订/合成”，不是原位复述；与 CS-03 一起表决 |
| DR-30 | 中 | DQ-B2C-07 | DOC-003B 建议“B 另立证据切片”；PLANNING-008 建议“首期只用显式缺口政策，正式化延后” | DOC-003B DQ-B2C-07；PLANNING-008 §3.3 | 记录推荐变更；明确 P3-H 是否声称覆盖正式遮挡/失败区间 |
| DR-31 | 中 | CS-03、CS-04 | CS-03 在 DOC-003C 的 source occurrence 之上新增 observation occurrence；CS-04 是新增独立决策 | DOC-003C 签收项 3/转换与时间检查 2；PLANNING-008 §4.1 | 标记“合成/派生”；不要写成 DOC-003C 的原位条款 |
| DR-32 | 中 | G-02/G-03/G-04 | 多个 DOC-003D D 项被压入一个 G 决策，或只落入 gate 表；D-03/D-04/D-08/D-11/D-12 没有独立裁决 | PLANNING-008 §5/§8.4；DOC-003D §10 | 为每个 D 项增加“承载决策/仅 gate/延后”列；不要让 gate 表替代决策 |
| DR-33 | 中 | G-07 | 只说“固定 resvg/FFmpeg/ffprobe 版本与 SHA”，没有给出具体版本/SHA 或选择程序 | DOC-003D §7.1/§7.2；C7R §9 | 增加“工具版本选择由谁批准、何时冻结”；在 P3 前记录实际值 |
| DR-34 | 中 | A-05 | 引用“D3D（A-B-02、M-G-05）”；M-G-05 在 DOC-003A §7.1，不在 DOC-003D | DOC-003A §7.1；DOC-003D §3.5 | 修正引用；把 A-B-02 与 M-G-05 分开列 |
| DR-35 | 低 | A-03、A-06 | “D3C §4”“D3C”不是可解析的章节号；DOC-003C 没有编号 §4 标题 | DOC-003C 目录结构 | 改用具体小节名/条号 |

### 3.5 证据与范围缺口

| ID | 严重度 | 涉及决策 | 差异 | 证据/影响 | 建议处理 |
| --- | --- | --- | --- | --- | --- |
| DR-36 | 中 | B6R 相关 DQ-07/08 | B6R 是 B 领域自述实现报告，没有独立 REVIEW 结论；其 §8 仍列 8 个未决问题 | B6R §7/§8 | 把 B6R 标为“自述实现证据，未独立审查”；P3 前安排 REVIEW 或明确接受 |
| DR-37 | 中 | CS-06、DQ-01 | 两项范围过宽（CS-06 覆盖 C 授权/失败/A/B 非授权；DQ-01 覆盖 P3 范围/载体/门禁），不适合原子表决 | PLANNING-008 §3.1、§4.1 | 拆分为可独立签收的子决策，或明确“整包接受/整包拒绝” |
| DR-38 | 低 | G-05/G-06 | D-08（C H1–H5/C-M 选择）、D-11（指标精度）、D-12（报告保留/访问）没有在 G-05/G-06 中逐项落地 | DOC-003D §10；PLANNING-008 §8.4 | 在 G-05/G-06 中增加子项或另立决策 |
| DR-39 | 低 | 全部 | PLANNING-008 的“MUST”只出现在推荐方案内部，且 §0 已声明不构成现行 MUST；这一点没有违反“不得把推荐改成 MUST” | PLANNING-008 §0 | 保持；在批准记录中继续使用“建议/接受方案”，不要复制为规范 MUST |

### 3.6 基线与登记

| ID | 严重度 | 涉及决策 | 差异 | 证据/影响 | 建议处理 |
| --- | --- | --- | --- | --- | --- |
| DR-40 | 中 | A-01/A-03；G-01…G-07；DOC-003D 引用 | PLANNING-008 以 `0ac8b65` 为基线；当前基线 `831cc73` 已提交 `prototype/mask_geometry/`、`tools/acceptance/`、`tests/test_acceptance_*` 和 `docs/reviews/review-c7-008/`。PLANNING-008 仍称 mask_geometry “未跟踪”；DOC-003D 仍称验收入口“尚未实现” | `git show --stat 831cc73`；PLANNING-008 §0.4；DOC-003D §3.6/§4.6/§5.6 | 在 PLANNING-008 的下一修订或独立附录中更新基线说明；把 acceptance harness 标为“已实现、阈值未批准”；不要改写历史 DOC-003D 原文，另加勘误/附录 |
| DR-41 | 中 | DQ-10、DQ-13、G-02、G-03 | DQ-10 说“具体字段由 C G1 决定”、DQ-13 说“阈值归 C G1”，但两项的依赖列都没有引用 G-02/G-03；G-02/G-03 也没有引用这两项 | PLANNING-008 §3.4、§5.7 | 在 DQ-10/DQ-13 的依赖中加入 G-02/G-03，或在 G-02/G-03 的输入中列入这两项；避免 C G1 字段和阈值各自漂移 |

---

## 4. 决策登记表（32 项）

### 4.1 图例

- **决策状态**：`待批准（DRAFT）` = 决策本身未批准；`待批准（形式确认）` = 底层规则已规范，但首期适用性未确认；`已批准` = 有决策日志批准记录（本表 0 项）。
- **能力状态**：沿用 PLANNING-008 §0.2，并标注本报告的修正（A-02）。
- **角色核对**：`一致` / `部分一致` / `不一致`；详细差异见 §2.4 与 DR-24…DR-27。
- **差异项**：对应 §3 的 DR ID。

### 4.2 A 领域

| ID | 决策摘要 | 决策状态 | 能力状态 | 来源 | 依赖（文件） | 文件批准角色 | 角色核对 | 差异项 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A-01 | Mask→Geometry 两阶段（证据→显式提升） | 待批准（DRAFT） | 缺口 | D3A D-A1；S05/S12/S13/S14/S16/S17/S56；CDC-12 | A-02…A-06；DOC-005；CDC-12 | P + DA + REV + DOC | 部分一致（REV/DOC 混为批准） | DR-06、DR-14、DR-26、DR-40 |
| A-02 | 纯派生归 Artifact Processor，提升归 Adapter/Change | 待批准（DRAFT） | **部分规范**（S05 §12 已命名角色；本报告修正 PLANNING-008 的“缺口”） | D3A D-A2；S05；C-INT | A-01；S05；DOC-005 | P + DA + REV + DOC | 部分一致 | DR-06、DR-14、DR-26、DR-28 |
| A-03 | pixel-edge（Document 填充）/ pixel-center（观测）分层声明 | 待批准（DRAFT） | 冲突 | D3A D-A3；S13/S16/S27/S56；D3C 转换与时间检查 4 | A-01、A-04、CS-05 | P + DA + DB + DC + CI | 不一致（REV 缺失，CI 增列） | DR-02、DR-14、DR-15、DR-35、DR-40 |
| A-04 | 孔洞/嵌套岛/断开轮廓沿用 S14 拓扑 | 待批准（DRAFT） | 部分规范（S14 已规范 Trace；Mask→Geometry 未覆盖） | D3A D-A4；S12/S14/S16/S17/S56；Golden F | A-01、A-02、A-03 | DA + P + REV + CI | 不一致（DOC 缺失，CI 增列） | DR-06、DR-14 |
| A-05 | 触边/裁剪成分标记 clipped 并降级，或拒绝 | 待批准（DRAFT） | 缺口 | D3A D-A5；S13/S16/S56；D3D A-B-02；D3A M-G-05 | A-03、A-04；B 状态词汇；D3D | P + DA + DB + DC + CI | 不一致（REV 缺失，M-G-05 引用错误） | DR-21、DR-26、DR-34 |
| A-06 | 两级 Frame Occurrence ID（source + observation） | 待批准（DRAFT） | 冲突 | D3A D-A7；D3C source occurrence；S53/S56/S59/S42/S45；CDC-2/3/5 | CS-03、CS-04 | P + DA + DB + DC + DOC + CI | 不一致（REV 缺失；与 CS-03 重复） | DR-01、DR-15、DR-29、DR-31 |

### 4.3 B→C

| ID | 决策摘要 | 决策状态 | 能力状态 | 来源 | 依赖（文件） | 文件批准角色 | 角色核对 | 差异项 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DQ-B2C-01 | Hint 是否进入 P3 核心 / 覆盖哪个 C profile | 待批准（DRAFT） | DRAFT 提案；C7 mock 证据（REVIEW 未关闭） | D3B DQ-01；C-REQ §3；ITP INT-03；CDC B→C；C7R §11 | DQ-02…13；CS-01…06 | P + DB + DC + CI + REV | 不一致（CI 增列） | DR-07、DR-16、DR-18、DR-19、DR-37 |
| DQ-B2C-02 | 独立自包含 Bundle vs 读 Document | 待批准（DRAFT） | DRAFT 提案；C7 mock sidecar | D3B DQ-02；CDC-2/5/13；C7R §4.2 | DQ-05/10/13；CS-03 | P + DB + DC + DOC | 不一致（REV 缺失，DOC 批准） | DR-07、DR-16、DR-26 |
| DQ-B2C-03 | 哪些 B 证据可进 repair | 待批准（DRAFT） | DRAFT 提案；C7 mock；C 禁止真实运动 | D3B DQ-03；C-REQ §3；S35/36/37/41/49/55/61/62；C7R §3 | DQ-01/09；CS-06 | P + DB + DC + REV | 部分一致（DOC 缺失） | DR-10、DR-16 |
| DQ-B2C-04 | 坐标/变换/origin；compensated similarity 缺 world origin | 待批准（DRAFT） | DRAFT + 数据缺口 | D3B DQ-04；S37/S41/S49；CDC-6 | DQ-05/06；CS-05 | DB + DC + P + REV | 部分一致（DOC 缺失） | DR-03、DR-16 |
| DQ-B2C-05 | tick/frame/PTS/occurrence 精确联接 | 待批准（DRAFT） | DRAFT 提案；S11D 精确计时 | D3B DQ-05；S59；C-PIPE §3；CDC-2–5 | A-06、CS-03/04 | P + DB + DC + CI | 不一致（CI 增列，REV/DOC 缺失） | DR-04、DR-16 |
| DQ-B2C-06 | 状态/置信门槛归谁 | 待批准（DRAFT） | DRAFT 提案；B 分项状态，C 自有护栏 | D3B DQ-06；S35/S41；C7R §4.2 | DQ-03/07/13 | DB + DC + P + CI | 不一致（CI 增列，REV/DOC 缺失） | DR-16、DR-26 |
| DQ-B2C-07 | 是否正式化 Occlusion Evidence / Failure Interval | 待批准（DRAFT） | 研究/实现证据（B6R；无独立 REVIEW） | D3B DQ-07；S55/S61；CDC-15/16；B6R §3/§7 | DQ-03/08/13；B6R | P + DB + DC + CI | 不一致（CI 增列，REV/DOC 缺失） | DR-16、DR-30、DR-36 |
| DQ-B2C-08 | 同一/新 identity 重现 | 待批准（DRAFT） | DRAFT 提案；R1 显式提升；研究人工重锚 | D3B DQ-08；S36/S53；B6R §5 | DQ-03/07/09 | DB + DC + P | 不一致（REV/DOC 缺失） | DR-16、DR-36 |
| DQ-B2C-09 | Track/Keyframe Candidate 是否可用于 C | 待批准（DRAFT） | DRAFT 提案；Track 已实现；Keyframe Candidate 部分实现 | D3B DQ-09；S21/S22/S62；C-REQ §3；C7R §3 | DQ-01/03 | P + DB + DC + REV | 部分一致（DOC 缺失） | DR-16 |
| DQ-B2C-10 | Hint 摘要是否进入 C run identity | 待批准（DRAFT） | DRAFT 提案；C7 run_id 已含 Hint digest/status | D3B DQ-10；C-PIPE §6；C7R §10 | DQ-01/02/13；C G1 | **DC + DB + CI + REV** | **不一致（P 缺失）** | DR-16、DR-19、DR-24、DR-41 |
| DQ-B2C-11 | Hint 是 OPTIONAL 还是 REQUIRED | 待批准（DRAFT） | DRAFT 提案；C7 支持 off/optional；无 Hint 独立运行已通过 | D3B DQ-11；C-REQ §3；C7R §5 | DQ-01/10；CS-06 | P + DC + DB + CI | 部分一致（REV/DOC 缺失） | DR-17、DR-19 |
| DQ-B2C-12 | 移动相机支持范围 | 待批准（DRAFT） | DRAFT + 能力缺口；C 固定相机；C7 整数 VIEW_SPACE 平移 | D3B DQ-12；C-REQ；C-INT；S49/S57；C7R §11 | DQ-04/05/06 | P + DC + DB + REV | 部分一致（DOC 缺失） | DR-07、DR-13 |
| DQ-B2C-13 | 如何评估 Hint 收益/危害 | 待批准（DRAFT） | DRAFT 提案；C7 6 例对照，无正式指标/阈值 | D3B DQ-13；ITP INT-03/05；D3D §5；C7R §8 | DQ-01/06/10；CS-06 | CI + DC + DB + P | 部分一致（DOC 缺失） | DR-17、DR-19、DR-41 |

### 4.4 共源帧 Profile

| ID | 决策摘要 | 决策状态 | 能力状态 | 来源 | 依赖（文件） | 文件批准角色 | 角色核对 | 差异项 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CS-01 | RGB8 无损帧包为主，FFV1 作派生回归 | 待批准（DRAFT） | DRAFT 提案；C7/R1-002 有 RGB8 证据 | D3C 签收项 1；S59；C-PIPE §3/§7；ITP 首个夹具 | CS-02…06；DQ-05 | P + DA + DB + DC + CI + DOC | 不一致（CI 增列，DOC 批准，REV 缺失） | DR-05、DR-07、DR-13、DR-15 |
| CS-02 | 定点 BT.709 Gray8 公式与极性 | 待批准（DRAFT） | DRAFT 提案 | D3C 签收项 2；S16；D3C 转换与时间检查 3 | CS-01/04/05；S16 | DA + DB + P + CI + DOC | **不一致（DC 缺失）** | DR-25、DR-26 |
| CS-03 | 两级 Frame Occurrence 唯一标识 | 待批准（DRAFT） | 冲突 | D3C 签收项 3；S53/S56/S59；D3A Q4；CDC-2/3/5 | A-06、CS-04 | P + DA + DB + DC + DOC + CI | 部分一致（DOC 批准，REV 缺失） | DR-01、DR-04、DR-15、DR-29、DR-31 |
| CS-04 | 共同时钟与 tick 映射 | 待批准（DRAFT） | DRAFT 提案；S11D 精确计时 | D3C 签收项 1/2/3（非一对一）；S59；C-PIPE §3；ITP | CS-01、CS-03 | P + DB + DC + CI | **不一致（DA 缺失，REV/DOC 缺失）** | DR-12、DR-15、DR-31 |
| CS-05 | 坐标转换规则与首期同网格 | 待批准（DRAFT） | 缺口 | D3C 签收项 4；S08/S27/S56；C-PIPE §4；D3A Q3 | A-03、A-06、CS-03/04 | DA + DB + DC + P + CI | 部分一致（DOC/REV 缺失） | DR-02、DR-03、DR-09、DR-15 |
| CS-06 | C 独立授权与失败边界 | 待批准（DRAFT） | DRAFT 提案；C7 授权/Hint 分离（REVIEW 未关闭） | D3C 签收项 5；C-REQ §3；C-PIPE §4/§5；C-INT；C7R §4.1 | DQ-01…13；CS-01…05 | P + DC + DB + DA + CI + REV | 部分一致（DOC 缺失；范围过宽） | DR-17、DR-19、DR-37 |

### 4.5 验收门禁

| ID | 决策摘要 | 决策状态 | 能力状态 | 来源 | 依赖（文件） | 文件批准角色 | 角色核对 | 差异项 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G-01 | 确认 E0/E1 对首期 profile 的适用性 | 待批准（形式确认） | **已规范**（E0/E1 底层行为有规范/测试依据；分类本身是测试侧约定）；profile 适用性未逐项记录 | D3D §1.2/§9；QG P2/P3 | CS-01、A-06、G-E0/E1 | P + DA + DB + DC + CI | 一致 | DR-12、DR-21、DR-40 |
| G-02 | E2 候选门槛的 G1 批准 | 待批准（DRAFT） | DRAFT；E2 有开发证据，无正式留出 | D3D §5.3/§9；C-ACC；D-07 | G-E2；C G1；DQ-13 | P + DC + CI + REV | 一致 | DR-32、DR-40、DR-41 |
| G-03 | E3 候选门槛的 V 校准 | 待批准（DRAFT） | DRAFT；E3 未校准 | D3D §1.5/§3.3/§4.3 | G-E3；CS-01；CI | CI + DA + DB + P + REV | 一致 | DR-12、DR-32、DR-40、DR-41 |
| G-04 | E4 指标排除与 out-of-scope 声明 | 待批准（DRAFT） | 无可靠依据（E4） | D3D §1.2/§10；QG P3；D-02/D-05/D-06 | G-E4；ITP | P + CI + REV | **不一致（DA/DB/DC 缺失）** | DR-25、DR-32、DR-38、DR-40 |
| G-05 | H 集封存方式与访问控制 | 待批准（DRAFT） | DRAFT | D3D §2.3/§7.3；QG；D-01/D-08/D-12 | G-01…G-04；CI 环境 | P + CI + REV | 一致 | DR-13、DR-38、DR-40 |
| G-06 | 阈值变更权限与首失败保留 | 待批准（DRAFT） | DRAFT | D3D §1.5/§7/§8；QG；D-10/D-11 | G-02/G-03；DL | P + REV + CI | 一致 | DR-13、DR-23、DR-38、DR-40 |
| G-07 | 固定工具与双平台媒体验证 | 待批准（DRAFT） | DRAFT；C 契约要求跨平台，当前无正式 C job | D3D §7.1/§7.2；C-PIPE §7；QG；D-09 | CS-01；C G1；CI | CI + DC + P + REV | 一致 | DR-19、DR-33、DR-40 |

---

## 5. 待签收事项

### 5.1 签收前置（按阶段）

#### P1 前（接口与登记）

| ID | 事项 | 主责 | 依赖 | 完成判据 |
| --- | --- | --- | --- | --- |
| S-01 | 确认 RACI/DOC-003 与 PLANNING-008 §6.4 的批准角色 | P | DL-DOC-003 | 角色表获批；批准/共同签署/审查/记录四列分离 |
| S-02 | 为 32 项分配决策日志 ID 或子项 ID | P + DOC | S-01 | 每项有 `DOC-00x` 父项和唯一 Decision ID |
| S-03 | 解决 A-01/A-02 依赖与 A-02 推荐漂移 | P + DA + REV | S-01 | A-02 状态改为“部分规范”；两项按人工顺序表决 |
| S-04 | 合并/排序 A-03/A-04/CS-05，回答 D-A6 记录位置 | P + DA + DB + DC | S-03 | A-03 与 CS-05 主从明确；D-A6 有记录位置 |
| S-05 | 合并/排序 A-06/CS-03/CS-04，确认两级 occurrence | P + DA + DB + DC + DOC | S-04 | 只保留一个 occurrence 主决策；CS-04 标记派生 |
| S-06 | 处置 D-A9/D-A10/D-A11 | P + DA | S-03 | 明确“延后/另立任务/拒绝”，含负责人和时间 |
| S-07 | 修正 A-05 引用与 clipped 状态词汇 | DA + DOC | S-04 | M-G-05/A-B-02 引用正确；状态词表统一 |
| S-08 | 确认 CS-01 与 DOC-004 的关系 | P + DA + DB + DC | S-01 | CS-01 登记为 DOC-004 子项或明确取代范围 |
| S-09 | 确认 G-01 的首期 profile 适用性 | P + DA + DB + DC + CI | S-08 | 逐项记录“适用/不适用/仅原夹具” |
| S-10 | 修正 25/20/31 计数与条件项口径 | P + DOC | S-02 | 表格脚注可复算；DQ-13 不再列 P1 条件项 |
| S-11 | 并列记录 C7R 与 REVIEW-C7-008 状态 | P + DC + DB + REV | S-01 | 决策材料引用 `CHANGES_REQUIRED` 及 P1/P2 问题 |
| S-12 | 把基线更新到 `831cc73` 并吸收新证据 | DOC | 无 | PLANNING-008 基线说明、DOC-003D “尚未实现”表述更新；mask_geometry/acceptance 状态登记 |

#### P3 核心前

| ID | 事项 | 主责 | 依赖 | 完成判据 |
| --- | --- | --- | --- | --- |
| S-13 | 确认 P3 核心排除 Hint，并排期 ITP INT-03 拆分 | P + DB + DC + CI | S-01、S-11 | DQ-01 批准；ITP 修订任务立项（不直接改 ITP） |
| S-14 | 批准 DQ-02…06、08、09、11、12 | P + DB + DC | S-13 | 每项有批准记录；DQ-05 继承 CS-03/04 |
| S-15 | 批准 CS-01…06 并试跑首期 profile | P + DA + DB + DC + CI | S-04、S-05、S-08 | 首期尺寸/帧数/帧率/时基/坐标记录为试跑候选，不冻结未批准值 |
| S-16 | 批准 G-01…G-04；E2/E3 只报告测量值 | P + CI + REV | S-09 | 无 E2/E3 被用于 `PASS`；G-04 含域负责人批准 |
| S-17 | 完成 C 无 Hint/无 B/无 Document 独立验收 | DC + CI | S-15 | C 独立验收通过；P3-H 不替代 |
| S-18 | 关闭或明确接受 C7 REVIEW 的 P1/P2 问题 | DC + REV | S-11 | 每项有“修复/不阻塞 P3 核心/阻塞 P3-H”结论 |

#### P3-H 前（可选 Hint 扩展）

| ID | 事项 | 主责 | 依赖 | 完成判据 |
| --- | --- | --- | --- | --- |
| S-19 | 若 P3-H 声称覆盖正式遮挡/失败区间，批准 DQ-07 正式化 | P + DB + DC | S-14 | B 证据记录有持久化/Change/端点语义，或明确排除 |
| S-20 | 批准 DQ-10/11/13 与 C G1 字段 | P + DC + DB + CI | S-13、S-18 | Hint digest/usage 进入 C run identity；OPTIONAL 默认；评估矩阵冻结 |
| S-21 | 建立 B 在同一 RGB8 退化输入上的观测生产者 | DB | S-15 | 产出可核验 R0/R1/S0/S4/Camera；不是 Document/Track 采样 |
| S-22 | 产出真实 B Motion Hint Bundle（非 C7 mock） | DB + DC | S-21、S-19 | Bundle 自包含、同源 lineage、无授权字段 |
| S-23 | 定义 P3 vs P3-H 测试用例与 hint-off 对照 | CI | S-13、S-22 | INT-03 拆分；正例含授权/像素/供体审计；负例覆盖伪造/越权/缺口 |
| S-24 | 完成 G-05/G-06/G-07 的 H 封存、阈值变更与双平台工具固定 | P + CI + REV | S-16 | 工具版本/SHA 记录；缺工具记 `BLOCKED`；首失败保留 |

### 5.2 建议的决策记录模板

PLANNING-008 §6.5 的模板可用，但不足以区分本报告要求的状态。建议扩展为：

```text
Decision ID:
父级日志条目: DOC-00x
决策状态: DRAFT / 待批准 / 已批准 / 已规范
决定: 接受 / 修改 / 拒绝 / 排除 / 延后 / 仅用于诊断
选择方案:
生效 profile / 版本:
生效 commit:
依据文档 SHA:
批准角色（分列）:
  主批准:
  共同签署:
  审查:
  记录:
批准日期:
影响条目:
替代/被替代:
未决条件:
首失败/证据链接:
```

规则：

- 未按此记录的决定，仍视为未批准。
- `已规范` 只描述底层规则，不等于 `已批准`。
- `排除/延后/仅用于诊断` 是合法结果；不允许用“拒绝”笼统替代“明确排除”。
- `替代/被替代` 用于记录 A-02、A-06、DQ-07 这类推荐漂移。
- 每个 E2/E3 阈值批准记录必须附 V manifest SHA 与显式余量；未记录者不得用于 `PASS`。

### 5.3 建议的第一轮表决顺序（修正版）

PLANNING-008 §6.3 的顺序可作为起点，但需要按循环拆分。建议：

```text
0. 程序项
   S-01 角色表 + S-02 决策登记 ID + S-12 基线更新

1. 共用键（先解决跨组循环）
   CS-01（源类型） -> CS-03（source occurrence） -> CS-04（timebase/tick）
   -> CS-05（坐标/采样） -> CS-02（Gray8 公式）

2. A 几何边界
   A-02（层） -> A-01（两阶段） -> A-03（采样） -> A-04（拓扑） -> A-05（裁剪） -> A-06（observation occurrence）

3. B→C 范围与载体
   DQ-01（P3 范围） -> DQ-02（Bundle） -> DQ-03（允许清单） -> DQ-04/05（坐标/时间）
   -> DQ-06（状态） -> DQ-08/09/11/12（身份/禁止/模式/相机）

4. 门禁形式确认
   G-01（profile 适用性） -> S-16（G-02…G-04） -> S-10（计数修正）

5. P3-H（若批准）
   DQ-07/10/13 -> C G1 字段 -> S-19…S-24
```

注意：这个顺序仍是人工建议，不是从“依赖任务”列自动推导的拓扑序。若策划线选择不同顺序，应在批准记录中写明“为打破循环而人工排序”。

### 5.4 待签收结论（供策划线填写）

| 项目 | 当前结论 | 待填 |
| --- | --- | --- |
| 32 项数量是否齐全 | 是 |  |
| 32 项是否全部有来源 | 否（D-A9/A10/A11、CS-04、G-01 等需补） |  |
| 批准角色是否一致 | 否（DR-24…DR-27） |  |
| 依赖是否可拓扑排序 | 否（DR-14…DR-17） |  |
| P1 是否可冻结 | 未作出决定；本报告不建议在修正前冻结 |  |
| P3 核心是否可签收 | 未作出决定；本报告不建议在 S-13…S-18 完成前签收 |  |
| P3-H 是否可签收 | 未作出决定；本报告不建议在 S-19…S-24 完成前签收 |  |

---

## 6. 附录

### 6.1 复核命令（只读）

```powershell
git rev-parse HEAD
git status --short
python -m unittest discover -s tests -q
```

文档核对可运行：

```powershell
Get-ChildItem docs\planning, docs\program, docs\reviews, docs\visual-reconstruction
```

链接检查（PowerShell 示例）：

```powershell
$doc = 'docs\planning\PLANNING-008-p1-interface-freeze-p3-readiness.md'
$dir = Split-Path $doc
[regex]::Matches((Get-Content -Raw $doc), '\]\(([^)#]+)') |
  ForEach-Object { $_.Groups[1].Value } |
  Sort-Object -Unique |
  ForEach-Object {
    if ($_ -notmatch '^https?:') {
      $p = Join-Path $dir $_
      if (-not (Test-Path $p)) { "MISSING: $_" }
    }
  }
```

### 6.2 核对证据

| 检查 | 结果 |
| --- | --- |
| PLANNING-008 相对链接 | 44 个，0 缺失 |
| DOC-003A 相对链接 | 47 个，0 缺失 |
| DOC-003B 相对链接 | 38 个，0 缺失 |
| DOC-003C 相对链接 | 24 个，0 缺失 |
| DOC-003D 相对链接 | 40 个，0 缺失 |
| CDC/ITP/QG/RACI 链接 | 0 缺失 |
| 32 项分组合计 | 6 + 13 + 6 + 7 = 32 |
| 已批准决策 | 0 |
| 当前基线新增文件 | `prototype/mask_geometry/`、`tools/acceptance/`、`tests/test_acceptance_*`、`docs/reviews/review-c7-008/` |

### 6.3 明确不改动

本报告没有修改：

- `docs/planning/PLANNING-008-p1-interface-freeze-p3-readiness.md`
- `docs/visual-reconstruction/DOC-003A-mask-geometry-motion-observation.md`
- `docs/reviews/DOC-003B-motion-hint-video-restoration.md`
- `docs/planning/DOC-003C-gray8-rgb8-common-frame-mapping.md`
- `docs/program/DOC-003D-ground-truth-holdout-acceptance-thresholds.md`
- `docs/program/CROSS_DOMAIN_INTERFACE_CONTRACT.md`
- `docs/program/INTEGRATION_TEST_PLAN.md`
- `docs/program/SVM_DECISION_LOG.md`
- `docs/program/SVM_QUALITY_GATES.md`
- `docs/program/OWNERSHIP_AND_RACI.md`
- `schema/`、`spec/`、`svm/`、`tests/`、`.github/`

本报告只新增审查材料，等待策划线确认。当前工作区中若存在其他并行任务的未提交修改，不属于本报告，也未由本报告修改。
