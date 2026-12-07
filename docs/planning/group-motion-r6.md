# SVM R6 · Group Motion 后续关键帧

## 1. 立项与契约签收

派工基线与立项时上游 `main` 均为 `c3f02a69ef3b9b16e10d3a1e7b843be54a0f83cc`。四格 [基线 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47519843389) 通过。PR #10 最终 HEAD 为 `71f62f3fd265a0c5ed1a378d60746be6989338d5`，R5 通过 `12a0737cf53c4155edb07e8ecef46e847a408a32` 入库，该合并提交有独立的 [main CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47179367230)。

策划签收文档线提交 **`c877f0c9a28c6e357d2426cdbffc4643d14ea1bd`** 的第 1–6 节为 R6 冻结契约，包括动作名 `preview-add-group-keyframe` 和 `preview.kind = group-keyframe-add`。该提交的 DRAFT 页首为起草记录，本节是针对该确切 SHA 的签收记录。普通候选沿用 `accept-preview` 和 `clear-preview`。 [R6 契约](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c877f0c9a28c6e357d2426cdbffc4643d14ea1bd/docs/technical/group-motion-keyframe-authoring-r6.md)

R5 §7 已签收版本为 `4c68db05a8716be4086baee6d8ccb4811da8e661`。PR #15 文档头 `97aece0763ded8e34539364a7c7d73bc44698e2e` 随派工基线入库，保留 §8 的 DRAFT 状态并作为历史证据索引。 [R1 冻结契约与 R5 记录](../technical/group-motion-authoring-r1-frozen.md)

## 2. 产品范围与责任

Studio 已经支持 Group 四通道建轨和 tick 0 首帧。基线复测使用 Spec 31 四通道工程，在空白 tick 1 对每种轨道发出已有改值动作和拟新增动作，均返回 HTTP 400，已接受状态保持一致。Core 已能借助 `ProposalAcceptor` 无副作用地验证单项 `AddKeyframeChange`。 [Spec 31](../../spec/31-group-transform-motion.md) · [Demo 001](../../demo/001-group-motion/) · [Core 实现](../../svm/revisions.py) · [Studio Session](../../svm/editor_motion.py)

R6 在普通工程的已有 Group 数值轨道于 `1..1_000_000` 的空闲整数 tick 插入一枚关键帧。用户在 Inspector 输入 `translate.x`、`translate.y`、`rotation_degrees` 或 `scale` 的值，获取候选，随后明确接受或取消。候选锁定位置，即使播放头移动。接受通过现有 Studio Session、`ProposalAcceptor` 和 `RevisionStore` 落一个 Change、一个 Transaction、一个子 Revision。运行时、历史和保存分别使用同一个 Session 的已接受状态与候选状态。

| 职责 | 分支 | 文件及交付 |
| --- | --- | --- |
| 策划与集成 | `agent/planning-r6-group-keyframes`、`codex/r6-group-keyframes-integration` | 本台账、确切 SHA 签收、集成与发布。 |
| 文档 | `agent/docs-r6-group-keyframe-contract` | 冻结契约与验收案例。 |
| 实践 | `codex/r6-group-keyframes` | Session 候选、Studio HTTP 与 Inspector 接线。复用已有 Core、Schema、Studio scale 检查和 UI 控件。 |
| CI | `codex/r6-group-keyframes-tests` | 独立 HTTP 回归、真实浏览器脚本及验收证据。 |
| 独立审查 | `agent/review-r6-group-keyframes` | 审核候选与冻结契约、先前边界及并行任务的差异，提供针对确切候选的审核提交。 |

## 3. 验收门禁

| 验收 | 通过条件 |
| --- | --- |
| 四通道 | 复用 Demo 001 和 Spec 31。覆盖区间内和末键后添加、碰撞时稳定 Keyframe ID、插入值等于该 tick 当前采样值、原有 linear／ease-in-out 记录与样式保持。 |
| 两阶段提交 | 预览使用真 Proposal 校验且无持久写入。接受仅消费当前预览，插入位置保持不变。在预览时保存和导出得到已接受快照；接受后、取消后，以及重开后分别验证。 |
| 失败原子性 | 无效字段、重复 tick、Phase 1 对照工程和正常 open 的 Schema 拒绝返回 400。Core 有效的注入夹具触发真实 Policy 403。过期 Revision 或候选返回 409。逐项检查 Document、head、历史、DAG 和活动候选。 |
| 并发与历史 | 替换、取消、重开、历史导航后旧 token 失效。并发接受同一候选只提交一次。Undo/Redo 回放确切 Revision，准备阶段错误可原态重试。 |
| Scale | 预览和接受都使用 R5 §7 全区间证明，覆盖插入点、两相邻区间、末键后保持、Camera、组合变换和重开渲染。至少一例候选只在其它有效时点失败。 |
| 回归 | 锚定预览、R5 建轨、已有键编辑、片段、普通/受控开档、正式导出与 Core Golden 保持已验收行为。 |
| 候选证据 | 同一完整 SHA 通过 GitHub Actions 的 Ubuntu/Windows × Python 3.11/3.12 四格、真实浏览器、独立审查。 |
| 发布 | 重拉 upstream `main` 并检查完整差异，在干净的本地 `main` 汇入候选并完成最终验证。遇上游前进时先同步并对新候选重验。门禁全绿后直接非强制推送上游，再核对远端 SHA 和 main CI。 |

## 4. 并行任务与后续顺序

- #9 单独跟踪 `KeyframeCandidateTrack` provenance 的正常 open 缺口。Core 与候选推广器已认识该来源，公开 JSON Schema 仍拒绝。 [推广器](../../svm/adapters/keyframe_candidates.py) · [Schema](../../schema/svm-document-v0.1.schema.json)
- PR #14 在 `39e139b373cbe78df452372a66074a5c26fc33b1` 处理 A、B、C 协作说明，按其自身 CI 和审查验收。 [PR #14](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/14)
- PR #16 在 `cbf74d2494b2107aff4e89366d7672d7844ed2de` 验收 Mask → Geometry 的 A-013.1／A-014，保留其独立视觉门禁。 [PR #16](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/16)
- C R1-002 保持 DRAFT，G1 与 Phase 1 D1 分别验收。后续 Motion Studio 顺序为已有关键帧编辑统一、Style/Opacity、Camera。继续复用 Demo 001–004 与现有 Core。

## 5. 提交与证据

| 项目 | 完整 SHA 或状态 |
| --- | --- |
| 冻结契约 | `c877f0c9a28c6e357d2426cdbffc4643d14ea1bd` |
| 实践 | 初次 `5eb490b332e0ab431975bcc80d6b9ed900881b85` · 溢出修复 `d88f5c32e83792b08c0234c76d9e076ddd9506ba` · 最终组合变换边界 `725ea38577b58192299453a15c88e8d9367a59b5` |
| 独立测试 | 初次 `677c923653baec2c4bde35aa11843d7001313709` · 溢出回归 `4b2cd1d9d5dbc19af7a03d17f384180b291c0888` · 静态路径回归 `8f21c0a0ff7a64160aa6220549db490c9d1505be` · 动态包装回归 `ecb491b764398e06ecd9ea6380ad60d88669a52a` |
| 集成候选 | `c77b0968c4c3ec8d892e61fa06be8a322d9f6f99` · [四格 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47743123266) |
| 独立审查 | `d1813bb699332b80c78050a947b5f1e8be4c0601` · PASS · [审查报告](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d1813bb699332b80c78050a947b5f1e8be4c0601/docs/reviews/r6-005-group-keyframes-c77b096.md) |
| main | `5a99e344febd0994955f7457a1ad2a3a05590e9b` · [main 四格 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47793451786) |

### 首个候选审查

`a010c3a852b8843374c24152b79b978577741a85` 的四格 CI、16 项 HTTP 回归和两套真实 Edge
工程通过。独立审查复现有限 `translate.x` 追加在插入时刻可接受，却导致 tick 0
和正常重开失败。候选据契约 §5 阻断。实践线负责修复启动取景与渲染边界，CI 线负责
独立负向回归，策划线保留原候选并重新固定 SHA，完整复跑同候选四格、浏览器和审查。
[首个候选四格运行](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47655985192)

独立审查提交 `582daa214fa166dd2f4930d95d489ec0a67a6dd5` 保留两组精确反例。一组早于
轨道原首键，失败于 tick 0 和正常 open；一组在两枚既有键之间插入，普通 open 成功，
但 tick 25 在重开前后均不可渲染。修复为平移和旋转追加分别检查正常开档取景和
受影响 Group 的组合变换范围，涵盖成员几何及 Camera，按成员依赖收窄构造检查。
Scale 继续使用 R5 的全景范围证明。两道检查在预览发布和显式接受前执行。
[首个候选审查](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/582daa214fa166dd2f4930d95d489ec0a67a6dd5/docs/reviews/r6-005-group-keyframes.md)

### 第二个候选审查

`385abe7f4a3f0096c4de8394f13c0be953182094` 的四格 CI 通过。两组溢出反例都会拒绝新增键并
保留原状态，18 项独立 HTTP 测试与 Demo 001、Spec 31 两套 Edge 回放通过。独立复审
发现一个兼容性阻断：安全的已有 Group 数值轨道若绑定普通静态 SVG 路径，新的范围
证明会拒绝位移插键。目标组内合法的矩形 Operation 动画后接 Transform 或 Clip
也出现同类拒绝。两种情况都超出了非 scale 通道的冻结目标约束。
[第二个候选审查](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/553a95867e7c374a21bfdc4de5a3a41a346f3669/docs/reviews/r6-005-group-keyframes-385abe7.md) · [第二个候选四格运行](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47741734365)

修复边界按实际渲染路径划定。非 scale 通道在预览及接受前证明候选 Group 仿射系数
与 Camera 组合在全时域有限，并按普通 open 规则精确取样、取景和渲染起始帧。
Studio 固定取景播放时按嵌套矩阵渲染。源几何和它的构造动画仍使用已有执行路径。
CI 对照静态路径、动态 Transform、动态 Clip 三类正例及原两组溢出负例。
直接编辑 scale 继续使用 R5 的全景范围证明。

### 第三个候选签收

`c77b0968c4c3ec8d892e61fa06be8a322d9f6f99` 通过四格 Actions，各 job 日志的实际
checkout 均与候选一致，各通过 583 项全量 unittest 和 7 项 Armor。独立 CI 复跑
21 项 HTTP、两套 Edge、全量测试和 14 项 CLI/Golden 冒烟。Edge 使用 Demo 001 与
Spec 31 验证四通道、预览期正式保存与导出、取消、显式接受、Undo/Redo 和普通重开，
12 份固定时刻的 FINAL SVG 重开前后逐字节一致。独立审查额外复跑两组原溢出、
Camera 组合溢出和 16 组正例，记录 112 对重开前后相同的 FINAL SVG，签收 PASS。
[候选四格](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47743123266) · [独立签收](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d1813bb699332b80c78050a947b5f1e8be4c0601/docs/reviews/r6-005-group-keyframes-c77b096.md)

门禁通过后再次从上游拉取 `main`，仍为固定派工基线。专用本地 `main` 快进到
已验证候选，随后汇入本文件的签收记录。相较已审候选，发布待验的树仅多了该策划
文档的更新。以发布提交进行本地全量复验后直推上游，并在策划分支记录远端 SHA
及其四格 main CI。

## 6. 上游发布复核

2026-12-07（Asia/Shanghai），本地 `main` 发布提交
`5a99e344febd0994955f7457a1ad2a3a05590e9b` 通过 583 项 unittest、7 项 Armor、
14 项 CLI/Golden 冒烟、Ruff、Pyright、JS 语法检查和真实 Edge 两套工程验收。
Edge 记录 34 个动作、零浏览器错误。该提交相对已审候选的唯一文件差异为本台账。
核对上游未前进后，经非强制推送更新 `main`，远端核验与本地提交一致。
[发布提交](https://github.com/Gay-wushuang/Structured-Vector-Motion/commit/5a99e344febd0994955f7457a1ad2a3a05590e9b)

`main` 的 push CI 四格全部通过。四份作业日志的实际 checkout 都为发布提交，
每格通过 583 项 unittest 和 7 项 Armor。集成分支保留独立审查签收的
`c77b0968c4c3ec8d892e61fa06be8a322d9f6f99`。
[main CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47793451786) · [Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47793451786/job/146541204054) · [Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47793451786/job/146541204280) · [Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47793451786/job/146541204365) · [Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47793451786/job/146541204253)

## 7. 插值补测

独立测试提交 `25d097891f938671cf0fb0a46e351bee6161dc8d` 用四分之一和四分之三
区间的固定采样区分 `linear` 与 `ease-in-out`，同时覆盖区间插键、尾部追加、既有
关键帧 ID、末端保持及播放头移动后仍按预览 tick 插入。该测试分支的四格 CI 各
通过 584 项 unittest 和 7 项 Armor。发布复核纳入此测试与说明，生产代码沿用
经独立签收的 R6 发布版本。
[测试提交](https://github.com/Gay-wushuang/Structured-Vector-Motion/commit/25d097891f938671cf0fb0a46e351bee6161dc8d) · [四格 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47804322951)
