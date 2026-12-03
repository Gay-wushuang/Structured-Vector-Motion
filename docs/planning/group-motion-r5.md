# SVM R5 · Group Motion 收口与后续调度

R5 整合候选 `71f62f3` 的四项修复均通过独立复验。2026-12-03 已将同一提交快进同步到 PR #10，候选和合并检查见第 5 节。维护者依据完整审查和 CI 决定是否合并 #10。Motion Studio 保持最高优先级。

## 1. 固定基线与并行 PR

| 对象 | 2026-12-02 核对 |
| --- | --- |
| 固定策划分支起点 | `aae591d3b67c8dd8452e7305398a52b5e9a4d400`，#5–#9 已合并。#9 含稀疏观测和 Keyframe 候选的 Core/Adapter 变化，已在基线内，R5 复用现有手工创作命令。 |
| 上游最新 `main` | `c059a1dd2376def9039fa9e3e312991f733328c3`，沿固定起点合并了 #13 的项目治理文档，生产代码、Schema 和测试差异均为空。固定策划及集成起点继续用于 R5。 [PR #13](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/13) |
| [PR #10](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/10) | 开放，`codex/r4-group-motion-integration` 已从固定起点 `0ab30d6503bf25fa083feb76c6b015acddc75c4c` 快进至 R5 整合候选 `71f62f3fd265a0c5ed1a378d60746be6989338d5`。固定起点的 [push CI #230](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46813696200) 和 [PR CI #231](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46815404051) 为历史证据。 |
| [PR #11](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/11) | 草稿，`docs/svm-r4-status-cleanup` @ `7702e9217829aadf5aecf9acc6ea91950a365e34`。它刷新上游 Motion/C 状态，与本页只有状态描述重叠。交原文档负责人同步 R4 BLOCKED。专用契约走 R5-002。[CI #234](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46819283928) |
| [PR #12](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/12) | 草稿，`test/svm-armor-unicode-path` @ `3fa094498ed52716b1be6b7dca71005d8ca3c142`。Windows 非 ASCII 目录下 Armor 测试 PNG 读回，单独由测试/维护者处理。[CI #236](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46820254568) |
| R4 契约 | `b7b08236b3998094fc101af336f9b0fd44076899` 为 #10 祖先。四通道、tick 0、普通 Proposal 原子建轨，以及普通、锚定和片段预览边界继续有效。[冻结版](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/docs/technical/group-motion-authoring-r1-frozen.md) |

以 `git ls-remote upstream` 核对 refs，以公开 PR 与 Actions 记录核对状态。#10 的 push 与 PR 运行分别登记。后者的合并测试 SHA 不能直接记为实际 checkout 的候选 HEAD。#11、#12 各四格 CI 成功，草稿状态及入库决定分别跟踪。

## 2. 复测、责任与关闭条件

原始证据来自 Codex「审查线」的 **R4-001 · BLOCKED** 报告，报告以 `d8ea2f088fd9387f3dfa2c9049d44dcb1d2c7e5c` 为本地整合快照，覆盖历史失败、权限和单轴拖动。下表用 Windows 上的独立工作树检测当前 #10 HEAD，沿用现有 Studio HTTP 夹具并另对故障注入点和实际响应作断言。再次执行现有两个 Group 测试模块得到 **32/32 通过**，表内针对性重现额外执行。

| 编号与责任 | #10 HEAD 复测 | R5 验收条件 |
| --- | --- | --- |
| **R5-H1 · Undo/Redo 失败原子性**。实践负责 Session / Studio，CI 独立验证，审查签收。 | 在 Demo 001 接受普通建轨并打开已有位移锚定预览，分别令 Undo、Redo 目标渲染失败。两条 HTTP 请求均返回 400，head 已切换，Redo 路径已增删，活动预览被清除。 | 同锁内先从目标快照准备 Runtime、请求 tick 的求值、渲染和响应。只有全部通过才发布 checkout、Runtime、历史路径和 pending。分别验证 Undo 与 Redo 的求值及渲染失败。失败前后完整 Revision、Document、DAG、路径、Runtime 及活动普通/锚定预览等价，移除故障后可正常重试，正常导航仍 checkout 同一既有 Revision。 |
| **R5-H2 · 有限极端 scale**。实践负责 Studio 候选可渲染域，文档写接口边界，CI 与审查验证。 | Demo 001 内存副本，Signal Group 的 origin 设为 `[3,0]`，去除原 scale Track，旋转 tick 0 为 0°、tick 24 及之后的键设为 45°。建 `scale = 7e307` 在 tick 24 的预览及接受均 200。随后 `GET /api/state?tick=0` 为 400，重开所接受 Document 也为 400。 | Studio 在接受前拒绝越出可渲染范围的候选，已知反例应在预览时返回 400，拒绝保持原工程及已有预览。检查当前 tick、其他可达 tick 和正常保存重开。验证应覆盖受影响的有效区间，允许使用与实际组合变换及渲染相符的保守界定。一两个成功抽样仅作为测试证据。普通正 scale 可预览、接受、在关键 tick 之间取样及保存重开，固定 tick 和相同渲染选项的 FINAL SVG 一致。普通 scale 2.5 对照已在 tick 0/12/24/48 验证保存重开和固定 viewBox 的字节等价。重开仍可按既有行为重新取景。保留 Core 的有限正 scale 和 Spec 31/32。 |
| **R5-H3 · 两类权限的证据分层**。文档提供契约提交，策划批准并交实践与 CI，审查独立核对。 | Spec 31 内存副本分别加入两项 deny，用无补丁的普通 `open` 均在 `edit_permissions.0.actions.0` 被 Schema 拒绝（400）。`add_keyframe` 用 Core 有效的运行时快照走真实 policy 得 403。`create_group_transform_track` 用已登记 intent / Proposal Policy 拒绝夹具得 403。 | 各动作分别有正常 `open` 的 400 证据与运行时 403 证据。预览和接受入口分别覆盖，断言两项拒绝均无部分写入，活动工程和候选保持不变。过期 head/preview 独立验 409。每项报告注明是否注入夹具及所在边界。 |
| **R5-H4 · 单轴移动**。实践负责 `move` Change 组装，CI 和审查复测。 | 默认 Studio 卫星在 tick 48 是 `(400,346)`。横移到 `(510,346)`、纵移到 `(400,400)` 和原位均因未变化轴生成的 no-op Keyframe Change 返回 400。双轴 `(510,400)` 返回 200 且 head 改变。 | 与播放头有效坐标作规范化比较后，只为变化轴创建 Change。覆盖静态参数、已有 Keyframe 和动画区间内未记录 tick。单轴一个真实变更，双轴同一个 Transaction 和一个子 Revision。零轴返回 200 及当前状态，保留 Revision、历史和 pending。保持权限检查与 Core no-op 校验。 |

源码只读定位见 [历史发布顺序](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/svm/editor_motion.py#L351-L370)、[Studio 请求与移动](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/svm/studio.py)、[公开 Schema 动作词表](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/schema/svm-document-v0.1.schema.json#L306-L332)、[Core Policy](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/svm/policies.py#L51-L113)、[既有 HTTP 证据入口](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/tests/test_studio_group_authoring.py#L286-L334)。

## 3. 权限裁决与签收

**保留现有 Schema、公开格式及 Core 权限词表。** 普通文件加载检查规则的合法性，两个动作均在现有公开 Schema 之外，因此在编辑前返回 400。运行时通过 ProposalAcceptor 验证两条已登记的 Change intent。若 policy 拒绝，映射为 403。两项都属于测试夹具可以明确验证的拒绝边界。Core 现有词表包含 `add_keyframe`，仍需绕过公开 Schema 的运行时快照才能通过现有 Studio 加载路径进入该测试。Core 现有词表缺 `create_group_transform_track`，用 Proposal Policy 夹具验证其真实 intent 和独立拒绝传播。过期请求属于原有 409 合同。

若产品需要用户通过正常工程文件配置这两项拒绝，单立审批。范围包括公开 Schema 动作枚举、Core Policy 接受词表与意图对应、Group ID 和未来 Track ID 的 target/通配表示与授权精度、旧版读写和迁移、与已有权限兼容及失败关闭、正常 `open → preview` 的 403 端到端门禁。

2026-12-02 策划线签收 R5-002 文档提交 **`4c68db05a8716be4086baee6d8ccb4811da8e661`** 的 `docs/technical/group-motion-authoring-r1-frozen.md` §7，作为实践及独立 CI 的同一合同。原 R4 冻结稿继续约束 §7 未增补的部分。文档线保留既有历史，归档草案已恢复为 #10 的版本。复核确认仅有冻结契约文字净变更。全区间保守界覆盖实际组合变换、成员几何、渲染与重开取景，scale 端点为正或少量采样不足以通过。

## 4. 五线台账与交接

| 责任人 / 任务 | R4 已知成果 | R5 分支、输出与依赖 |
| --- | --- | --- |
| 策划线 · R5-001 | `agent/planning-r4-group-motion` · `b7b08236b3998094fc101af336f9b0fd44076899` | `agent/planning-r5-group-motion`，本页、合同 SHA 签收、集成归档与优先级。已建立起点，实施和签收各有状态。 |
| 文档线 · R5-002 | `agent/docs-r4-group-contract` · `baf548252bebc76afd3ed4225f6a11168a212e84`。归档草案的修订另由 #10 分支保留。 | `agent/docs-r5-group-motion-contract`，从 `0ab30d6` 起，在 `docs/technical/group-motion-authoring-r1-frozen.md` 增补约定。策划签收完整 SHA 后转实践和 CI。 |
| 实践线 · R5-003 | `codex/group-motion-authoring-r1` · `43505ebf20fa540df7a0f6a7f0c35f620f0afa01` | `codex/r5-group-motion-hardening`，从 `0ab30d6` 起。依赖已签收文档 SHA，修复 H1/H2/H4，维持 H3 既有 Core 界面。按修复点交提交及操作证据。 |
| CI 测试线 · R5-004 | `codex/group-motion-authoring-tests` · `d8ea2f088fd9387f3dfa2c9049d44dcb1d2c7e5c`。它包含 R4 实践祖先，仍保留独立测试提交身份。 | `codex/r5-group-motion-tests`，从 `0ab30d6` 起，先复现与准备夹具，待契约签收定断言，待实践提交和整合 SHA 跑正式门禁。 |
| 审查线 · R5-005 | Codex「审查线」R4 BLOCKED 报告，原预审无 Git 提交。 | `agent/review-r5-group-motion` 为计划只读分支，从 `0ab30d6` 预审。对候选同提交独立复测，并交审核结论及证据。 |

## 5. 集成、门禁与独立跟踪

本地 `codex/r5-group-motion-hardening-integration` 从 `0ab30d6503bf25fa083feb76c6b015acddc75c4c` 建立。起点已含 R4 实践、独立测试和冻结稿。R5 文档、实践、独立测试各自保留原分支及完整 SHA，记录实际纳入的提交与整合 HEAD，对重复祖先或已在 #10 的内容逐路径去重。起点不是 R5 修复候选通过记录。

| 集成证据 | 当前登记 |
| --- | --- |
| R5 文档及策划签收 SHA | `4c68db05a8716be4086baee6d8ccb4811da8e661`，§7 技术签收，已快进纳入本地集成分支 |
| R5 实践 SHA | `f1b4cb550112a332b804f1daea086f59b0d80e74`，直接基于固定 #10，实践交付的 Windows 全量 542 项、Studio 38 项与 Armor 7 项通过 |
| R5 独立测试 SHA | `d9f99661b643fab55eb47c3a065672efb893c607`，独立分支直接基于固定 #10，包含 14 项用例 |
| 已发布集成 HEAD | `71f62f3fd265a0c5ed1a378d60746be6989338d5`，三条父提交分别保留文档、实施、独立测试，固定起点 `0ab30d6503bf25fa083feb76c6b015acddc75c4c` |
| R5 同一候选四格 CI / 审查 | [push CI #241](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908) 四格 PASS。四份 checkout 日志均为完整集成 SHA `71f62f3fd265a0c5ed1a378d60746be6989338d5`。审查线在同一 SHA 独立通过 125 项聚焦测试并复验四项修复，当时以 #10 HEAD 仍旧、缺对应 PR CI 作出 BLOCKED。 |

TRAE 额度用尽后，由策划会话接手测试工作树的未提交草稿，修正静态移动后的原位测试坐标，并独立在 Group 首帧 Proposal 的预览和显式接受入口验证真实 `add_keyframe` 运行时拒绝。相同 14 项用例在 #10 基线有 9 个失败断言（含子测试），实施 SHA 全通过。整合候选在本地 Windows 的全量 556 项通过，两个既有 Group 模块和新增模块合计 52 项通过，单列 Armor 7 项通过。Ruff format/lint、Pyright（以测试运行时为解释器）、JavaScript、CLI 和 Golden D 冒烟通过。Edge `158.0.4370.45` 在同一整合 SHA 走完 Demo 001 与 Spec 31 工作副本，验证四通道 tick 0、正常及极端 Scale、显式接受和固定取景下重开。浏览器记录的 FINAL SVG SHA-256 为 Demo 001 tick 24 `cfe97bf6cce024e1be8dc39a0d724abab407cec8bdba0a9692e803b5aa1be669`，及 Spec 31 tick 0 `8424fcf5a0617970f68b69458ab5ece4a3e3521f1a2cf7e52a642a0a9f91ab45`。独立审查继续由验收门禁跟踪。

原整合分支的四格 push 作业各通过 556 项全量与 7 项 Armor 研究测试。#10 快进后复跑 52 项 Studio Group 专项，全数通过。上游 `main` 为 `c059a1dd2376def9039fa9e3e312991f733328c3`。GitHub 的 #10 合并测试快照 `830419c1f62e683694c4090d3163f811a51e5593` 的两个父提交分别为当前 `main` 和 `71f62f3`，并与本地核对的合并树一致。此次快进触发 [push CI #248](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47126515974) 和 [PR CI #249](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47126531834)。

策划已签收 §7。文档草稿 [#15](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/15) 的 §8 仍单独待签收。审查新发现的 #9 推广轨道在 Studio 普通打开时因 `provenance.type` 被 Schema 拒绝，交原 #9 工作线跟踪。C R1-002 保持 DRAFT，Phase 1 D1 与 C G1 各自验收。

| 平台 | Python 3.11 | Python 3.12 |
| --- | --- | --- |
| Ubuntu | [PASS](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511852252) | [PASS](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511851853) |
| Windows | [PASS](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511852021) | [PASS](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511852323) |


1. 由候选精确 HEAD 的 push CI 在 Ubuntu/Windows × Python 3.11/3.12 四格执行全量 unittest、Armor 研究测试、Ruff format/lint、Pyright、CLI/Golden 冒烟。另核对 JavaScript、业务浏览器流程和冻结的修订/SVG 证据。PR CI 如执行合并快照，独立保存实际 checkout SHA、父提交及每项 run/job 链接，区分失败、跳过和未运行。
2. 用 Demo 001、Spec 31 夹具和相应浏览器工作副本复验四通道 tick 0 原子建轨、两种已有 easing、预览取消、过期冲突、撤销重做和保存重开。保持 Golden A/B、M/N/O、旧 Editor、Studio / Phase 1、普通与锚定 Proposal、片段预览和 accepted FINAL 导出。
3. 审查线在 CI 所测的同一 R5 候选上重跑阻断及回归，并给出 PASS / CHANGES_REQUIRED / BLOCKED。HEAD 或上游基线变化后重新核对受影响证据。维护者持完整证据决定是否更新并合并 #10。

独立跟踪项包括 #11 状态页、#12 Unicode 路径、公开权限配置审批及 Phase 1 工程重开的既有配套包边界。#12 若先进入上游，只按正式合并提交更新后续基线。C R1-002 保持 DRAFT，C G1 的正式冻结证据与 Phase 1 D1 分开验收。原 #9 稀疏观测及候选推广工作走自己的证据路径。#13 的项目路线与 RACI 为另行审批的草案，#14（`39e139b373cbe78df452372a66074a5c26fc33b1`）是开放的 AGENTS.md 变更，单独跟踪领域 Demo 与跨域顺序。Motion Studio 的 R4 修复无需另建 Demo 或等待三域集成。 [PR #14](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/14)

## 6. #10 合并后排程

维护者合并 #10 后，首先从上游重新固定**完整 main SHA**并确认实际纳入修复。再用现有 `AddKeyframeChange` 为 Group 四通道在**非零整数 tick**添加后续关键帧，保持现有首帧、Track ID、预览/显式接受、重复 tick 拒绝与 Undo/Redo。产品验收沿用 Demo 001 与 Spec 31 工作副本。随后依次接入已有 Keyframe 值编辑、Style/Opacity、Camera，沿用 Demo 001–004 和现有 Core。新创作能力的实施以新基线和对应签收为前置。
