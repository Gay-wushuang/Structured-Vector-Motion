# SVM-A-R02 · PR #16 领域范围整理与拆分计划

**结论：整包暂缓合并，提交策划线确认拆分。** PR 标题指向 A-013.1/A-014，实际包含 A、B、C、共享验收工具、SVG 导入行为变更、CI 和跨域决策草案。三个领域均有不经其他两域产品即可执行的入口。A → B → C 只约束后续真实产物集成。本文是 2026-12-06 的静态范围审查，没有在 PR head 上重新运行产品验收，历史报告中的计数均保留其原候选含义。[逐文件矩阵，182 行](SVM-A-R02-pr16-file-matrix.md)

## 审查对象与两个 main

| 角色 | 核实的对象 | 对范围的影响 |
|---|---|---|
| 来源仓库 | Aqua210/Structured-Vector-Motion，main 为 `a72b9962e78b6b1abbf3d0f188f5b6ac14f5056b` | 与 PR head 比较只有 **1 提交、7 文件**。另 175 个 PR 路径与来源 main 内容一致 |
| 实际 PR | Gay-wushuang/Structured-Vector-Motion#16，来源 Aqua210 的 `codex/a-013.1-a-014`，head 为 `cbf74d2494b2107aff4e89366d7672d7844ed2de` | Aqua210 自身的 #16 查询返回 404。上游 PR 的 head 仓库、分支和 SHA 三者均吻合 |
| 接收方 main | `c3f02a69ef3b9b16e10d3a1e7b843be54a0f83cc` | 共同祖先 `7c1cde91e04c21691c9e10f300cf416f8da1970a`。三点 diff 为 **11 提交、182 文件，179 新增、3 修改，+37,375/−4 行** |
| GitHub 合并预览 | `14a42569eb2ea91bcbf1fe7d8c4165bc346d958d` 的两个父提交为上述接收方 main 和 PR head | 对第一父节点的净变更路径与三点 diff 的 182 条完全一致。PR 元数据返回的 base SHA `1b52511` 与现时远端 main 有别，两者对 head 的 merge-base 相同 |
| 本地工作分支 | 审查开始时 `282bcb1`，在 PR head 后另有 `fdac46f` 和 `282bcb1` | 后续 A 准入修补及 CI-011-F 复审文件不属于 #16，不用来抵销 head 上的缺口 |

核对了完整 Git diff（含二进制补丁）、路径状态、head 文件对象、提交序列及双方目录树。`prototype/`、`svm/`、`tests/`、`docs/` 与 `.github/workflows/` 均按接收方 main 和 PR head 对照；另纳入范围外溢出的 `tools/`。接收方 main 已有 R4/R5 Studio、Group Motion、C 路线与 Armor 回归的独立变更。拆分应基于接收方 main 保留这些内容。PR 没有更改 `schema/`、`spec/`、注册表或既有 Document 格式。[上游 PR](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/16) · [完整差异](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/16/files) · [提交记录](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/16/commits) · [来源 main 快照](https://github.com/Aqua210/Structured-Vector-Motion/tree/a72b9962e78b6b1abbf3d0f188f5b6ac14f5056b) · [接收方 main 快照](https://github.com/Gay-wushuang/Structured-Vector-Motion/tree/c3f02a69ef3b9b16e10d3a1e7b843be54a0f83cc)

### 全部提交，按祖先顺序

| 提交 | 该提交变更路径数 | 实际归属与拆分影响 |
|---|---:|---|
| `deef4dc57138` | 8 | A 视觉重建规范、能力与缺口文档 |
| `f4365ffe3f67` | 4 | 共享测试覆盖、真值、集成计划与 CI 基线 |
| `0ac8b65eff68` | 96 | B 时序模块/夹具/报告、C7 实现/证据、共享 SVG 防护、跨域文档。标题只提 B |
| `831cc73a5dde` | 30 | A 初始 Mask 原型、共用验收工具与域入口、C7 独立复审及策划草案 |
| `37328c99314b` | 7 | A-009、B-009 报告及策划决策审查 |
| `f1be0d4a8ddc` | 20 | B-010 光栅对应生产/评分、机器证据、共享测试，以及 A 实验和文档 |
| `b133638d6416` | 6 | A-011 实验、照片准入文档与独立决策复核 |
| `29675244270e` | 18 | A-012、internal-only 策略、共享候选绑定修复与审查文件 |
| `70a401f81755` | 9 | A-013、CI 专项发现与日志、A 报告 |
| `a72b9962e78b` | 8 | A-013.1 实现/测试、CI 证据更新及策划材料 |
| `cbf74d2494b2` | 7 | A-013.1 复审补丁和 A-014 同提交，应分别核验 |

路径数按单提交相对其父节点计算，跨提交重复修改的文件在总矩阵只占一行。可用 `git log --reverse c3f02a6..cbf74d2` 与 `git diff --name-status c3f02a6...cbf74d2` 重建清单。

## 各域独立变更与验收边界

| 主责 | 独立变更清单 | 本候选能验证的范围 | 尚缺的验收证据 |
|---|---|---|---|
| A · 39 路径 | 8 份视觉重建文档、`prototype/mask_geometry/` 全部 30 路径、`gt_a.py` | 二值 Object Mask、连通分量、pixel-edge 与 native 轮廓、完整性选择与回退、准入校验；A-010 标注与 A-011/012 内部材料按各自政策使用 | 图片矢量化、前后景分层、Layer Candidates、Editable Shapes、SVG/Primitive 及短视频帧 Mask 在文档中分别有既有能力或规划。A-014 仅交付单帧几何实验。真实照片 admission 正例、独立复审与阈值批准仍缺 |
| B · 23 路径 | `svm/temporal_evidence.py`、10 个 frozen observation JSON、B 专项测试、`gt_b` 及 4 个 B 专用工具/数据、B-009/010/Task6 文档与机器证据 | 从已声明可见性、计划 tick、ObservationBinding 得到遮挡/追踪失败区间和覆盖；利用既有适配器评估显式身份、平移/旋转/等比缩放与关键帧候选。新模块只产生证据，不建 Track | 双对象交换时两个分集各有 2 条错误对应，遮挡后首帧正确恢复为开发 1/1、验证 0/1。自然视频持续追踪、自动失踪原因分类与重识别质量均不能签收 |
| C · 85 路径 | `prototype/video_restoration/c7/` 10 文件、`evidence/c7/` 65 文件、C7 专项测试、Task7 报告、REVIEW-C7-008 及日志、`gt_c.py` | 固定 RGB8 序列上的局部遮损/拖影修复、受限光度稳定、供体选择、逐帧结果、MP4 导出；C 拥有 ROI、写授权和 mock Hint 的拒绝/降级规则 | 归档独立复核为 CHANGES_REQUIRED。自受测 SHA `0ac8b65` 到本 PR head 的 C7 实现目录 diff 为空。导出成功不能替代授权、时间与异常输入复验 |

**公共入口的归属。** `svm/adapters/svg_import.py` 是既有共享 SVG Import Adapter。改动只在 XML 接受边界：由前缀扫描改为 Expat 声明处理器，再交给原有解析器；变更配套 `tests/test_svg_import_adapter.py`。它改变现有入口对输入的可观察行为，需由 Adapter 维护方单审。`svm/temporal_evidence.py` 位于安装包，新增可直接导入的 Python 类型、函数和版本化 payload，仅依赖既有规范化函数；它需要由 B 审查兼容性。两者均不能随 A 的 Mask 原型或文档自动入库。[SVG 变更](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/16/files) · [B 模块](https://github.com/Aqua210/Structured-Vector-Motion/blob/cbf74d2494b2107aff4e89366d7672d7844ed2de/svm/temporal_evidence.py)

## 共享基础设施与跨域依赖矩阵

共享主责 35 路径包括 SVG 2、CI 2、验收工具和回归 17、策划与接口草案 14。域专属工具仍列入所属域。特别是 DOC-003A 讨论 Mask→观测、DOC-003B 讨论 Hint→修复、DOC-003C 讨论 Gray8/RGB8 映射、DOC-003D 讨论留出集与门槛，涉及多方批准。分包不能以文件所在目录代替接口归属。

| 消费者 | 对 A 的依赖 | 对 B 的依赖 | 对 C 的依赖 | 对既有基础或共享工具的依赖 |
|---|---|---|---|---|
| A 原型/本域验收 | A 自有 Mask、夹具、标注与选择器 | 无 | 无 | 原型复用 polygon_set、OpenCV 等。gt_a 走既有 OpenCVAnalysis/ComponentPromotion，不能覆盖 A-014 选择器 |
| B 证据/本域验收 | 冻结几何或 B 自制分层光栅可替代真实 A 产物 | 已观察身份、可见性声明、R0/S0/S4 与候选证据 | 无 | Artifact、Revision、既有适配器及 GT 工具；光栅真值只供评估 |
| C7/本域验收 | 自有掩膜足够 | 可无 Hint，或 C 私有 mock | RGB8、掩膜、配置、sequence 与媒体工具 | C7 自有 pipeline；gt_c 使用既有 synthetic、repair.py、media.export_media。两个入口分别验收 |
| 共用 GT | A producer/scorer 分支 | B 分支延迟加载 b_scene、b_scores，fixtures 使用审阅过的推断 ID | C 分支调用既有修复原型 | stages/cli/status/util 封存与核验。summary 读取三份报告，仅在汇总时要求同一候选 |
| 未来真实 A→B→C | A 的来源、坐标、掩膜/几何 profile | B 的 occurrence、时间、置信度、弃权及遮挡语义 | C 核验帧映射与供体可用性，写权限由 C 决定 | 需要批准的接口、同源帧映射与独立留出证据。三个单域结果都不能代签 P3 |

## 推荐 PR 拆分

建议策划确认下列包及主责后，再从**接收方当时的 main** 新建候选分支。保留原 PR 和全部原提交。对混合提交按路径或函数取差异，新提交注明来源 SHA；每包对照固定矩阵核对漏项与重复。不要把来源分支整个合回或整提交挑入。下列“前置”仅指该包运行所需的技术依赖。

| 包 / 主责 | 纳入内容 | 前置与独立签收点 |
|---|---|---|
| A 文档与原型 / A | 视觉能力文档、A-008 至 A-013.1、数据政策、对应 tests；A-014 另列后续候选 | 复用 main 既有几何。先独审数据准入，再审 A-014 完整性和回退；各阶段的历史报告注明原 SHA |
| B 证据 / B | temporal_evidence、专属 JSON/单测、Task6 报告 | 仅依赖现有 SVM 能力和 B 夹具。可与 A、C 平行 |
| C7 / C | C7 代码、专测、合成证据及两份相互制约的报告 | C 自有输入和媒体环境。缺陷修复与独立复验一起提交 |
| SVG 导入防护 / Adapter 维护方 | svg_import 与其专测共 2 文件 | 单独回归输入接受行为，保留已有 Proposal 语义 |
| GT 公用基础 / 测试线 | 包标记、候选绑定、CLI、阶段封存、状态、PNG/像素工具及相应负控；CI-010 报告 | 用受控桩验证候选、产物和真值；未装某业务域时，基础入口仍可运行 |
| 各域 GT 增量 / A、B、C 分别负责 | 各自 gt 入口及域专属 fixture、producer、scorer、负控和证据。B-009/010 放 B 包 | 依赖 GT 公用基础及本域受测入口。A/C 历史生产路径与新原型各自报告覆盖 |
| CI / 测试线 | workflow 中 A 专项发现及失败日志、ci-011 报告 | 等 A 测试树在候选中可用。可与 A 包一起试跑，独立复核四平台日志 |
| 跨域文档与汇总 / 策划、文档、测试线 | DOC-003 系列、PLANNING-008、决策复审、覆盖/GT/集成计划、summary 与汇总测试 | 文档先按草案审议，汇总用合成报告单测；真实集成另行立项 |

**混合文件的切法。** `fixtures.py` 保留通用 manifest/分集逻辑，A/B/C 场景构造归各域；B 的 scene_case 使用其中的 CaseSpec/StagedFile。对 `producers.py`、`scorers.py` 保留通用分派，将域分支和延迟导入作为各域增量。`stages.py` 目前导入两者，将通用分派与阶段编排一起核验。`test_acceptance_binding.py` 随公用绑定；`test_acceptance_fixtures.py` 的 B 字节隔离随 B；`test_acceptance_pipeline.py` 的 A/B 用例分别随域、篡改与候选校验随基础、AcceptanceSummaryTest 随汇总；`test_acceptance_scoring.py` 的 StatusPolicyTest 随基础、AcceptanceCScoringTest 随 C。各包在干净 checkout 实际导入、发现并执行测试后，再确定切分是否成立。

## 独立测试与验收建议

以下为各候选建立后的验收命令与判据。本次仅编制范围计划。

| 对象 | 独立入口 | 要保留的证据 |
|---|---|---|
| A | `python -m unittest discover -s prototype/mask_geometry/tests -v` | 分开记录 A-013.1 的准入拒绝、外部可见 Mask 摘要与授权正例，A-014 的孔洞、细线、面积、采样和回退。历史 120/120 只记录合成样本测试。源码与未授权照片分别管理 |
| B | `python -m unittest tests.test_b_temporal_motion -v`，另跑 gt_b 的 dev/validation | 分列观测、插值、失败与遮挡区间、候选到来源链、诱饵错配及重现延迟。结构 PASS、质量 MEASURED、缺证 BLOCKED 各自保留 |
| C | `python -m unittest tests.test_c7_video_restoration -v`，另用 `python -m prototype.video_restoration.c7 fixture` 和 `run` 子命令重建六案 | 使用可实际编码及 PyAV 解码的环境；保存退出码、输入哈希、授权外变化、逐帧 PTS、媒体摘要、二次运行比较。含媒体跳过的绿灯不满足解码签收 |
| 共享 SVG、GT 与 CI | `python -m unittest tests.test_svg_import_adapter -v`；四个 test_acceptance 模块按上表归属运行；全量 `python -m unittest discover -s tests -v` 后单独发现 A 测试树 | SVG 的合法输入和声明拒绝；GT 的不同候选、真值泄漏及产物篡改负控；Ubuntu/Windows × Python 3.11/3.12 分列 pass/skip/fail，并记录候选 SHA、Ruff 与 Pyright |

各域 GT 的共同复跑方式为 `python -m tools.acceptance.fixtures --domain <a|b|c> --split all --check-splits --output <新目录>`。对输出的每个分集 manifest，先用对应 `python -m tools.acceptance.gt_<域> --manifest <manifest> --require-clean --produce-only --output <run>` 封存，再用同入口 `--require-clean --score-only --input <run> --report <新报告>`（继续传同一 manifest）。可分别签收工具的结构与确定性，质量阈值和正式 holdout 须由策划另行批准。

## 当前不允许合并的变更与解除条件

| 当前扣留项 | 原因及解除条件 |
|---|---|
| 整个 #16 作为 A-014 或 A 域独立交付 | 候选包含 143 个不以 A 为主责的路径，且有混合提交。策划先确认范围和负责人，各包在接收方新基线上独立复验 |
| A-013.1 作为正式准入、A-014 作为已验收生产能力 | head 记录仓库内 visible_mask 缺 SHA、路径替换窗口及真实授权正例缺口；A-014 阈值未批准。须独立复核候选，另行确认后续分支修正是否纳入 |
| C7 按现状签收 | REVIEW-C7-008 已复现掩膜摘要未核验、异常/越界 Hint、写域与帧状态计数偏差、非单位 tick 预览误标。修复后以原负例、六案及实际媒体重验 |
| B 作为自动持久追踪、可靠遮挡恢复或面向 C 的公共 Hint API | 现有显式观察和已知错配只支持受控证据。需要独立质量复验、批准阈值；公共接口另走策划与域双方审查 |
| 共享 SVG、GT、CI 跟随 A 功能自动过审 | Adapter 改变公开输入行为；GT 同时含生产、评分和汇总；CI-011-F 记录的是 `70a401f` 的四格结果，每格主套件有一次 C7 媒体跳过。需按各包在新 SHA 重跑 |
| 把草案写成正式 Schema/Core/API，或以历史 CI、mock Hint、汇总报告放行 P1/P3/P3-H | DOC-011 记录 32 项待批准、0 项已批准。保留 DRAFT 与原决策状态，待策划签收接口、独立证据及真实集成方案 |

**待策划确认**：接收方基线、八类拆分包及主责、混合 GT 文件的分签方式，以及 A/C 修复证据和 B 质量限制的复审条件。R02 停在本地文档交付。
