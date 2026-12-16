# SVM R8 · Studio Entity Opacity 编辑

## 派工基线和范围

上游 `main` 与派工基线均为 `5103840f3ef6ee7aa6f474a77865576bdb98ccae`。R7
发布的 Windows/Ubuntu × Python 3.11/3.12 四份日志均实际检出该 SHA，每格通过
597 项 unittest 和 7 项 Armor。R7 后续固定采样补验 `37f15bcac09090cb724c6b70861f9fcc8825d6ce`
另在测试分支归档。 [R7 发布 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48313068098) · [R7 补验](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d722dbd89d0170431ba8c9493e65683128f76f1f/docs/planning/group-motion-r7.md)

普通 Studio 的 Entity 已有 `presentation.styles` 记录时，可为 `opacity` 建轨，
在已有轨道的空闲非零整数 tick 补键，或修改已有键值（含 tick 0）。三类操作由
Inspector 启动预览，随后显式接受或取消。建轨使用 `CreateStyleTrackChange` 和
`AddKeyframeChange` 原子产生轨道及 tick 0 首帧，默认取基础 opacity。补键和改值
分别只包含一个 `AddKeyframeChange` 或 `SetKeyframeValueChange`。接受产生一个
子 Revision。沿用 Spec 33 的 `[0,1]`、linear、ease-in-out 和既有样式时间语义。
离散 fill、Camera、移动与删除键、事后切换 easing 留待各自验收。
[Spec 33](../../spec/33-style-opacity-motion.md) · [Core Changes](../../svm/revisions.py) · [Demo 002](../../demo/002-style-rhythm/)

Demo 002 的 `entity:halo` 有 `track:halo-opacity`，用于补键、改值与取样。
`entity:a-face` 有样式且缺 opacity 轨，验证建轨与默认首值。取样只改变临时场景。
接受保持基础样式、几何与构造、其它轨道与键的身份和取景。新建轨使用已有 timebase，
静态文档沿用 Studio 的默认 24。启动 Style Motion 及保留 Camera Motion 版本遵循
现有 Core CreateStyleTrackChange。
[工程文件](../../demo/002-style-rhythm/scene.svm.json) · [Core 回归](../../tests/test_style_motion.py)

## 分工和契约

| 线 | 分支 | 本轮责任 |
| --- | --- | --- |
| ① 策划 | `agent/planning-r8-style-opacity`、`codex/r8-style-opacity-integration` | 基线、契约签收、同提交门禁、直推和台账。 |
| ② 文档 | `agent/docs-r8-style-opacity-contract` | 新预览协议、Session 生命周期、旧接口和 Policy 证据。 |
| ③ 实践 | `codex/r8-style-opacity` | 现有 Session、Studio HTTP 与 Inspector 接线。 |
| ④ CI | `codex/r8-style-opacity-tests` | 夹具基线、独立 HTTP、真实 Edge、四格日志与实际 checkout。 |
| ⑤ 审查 | `agent/review-r8-style-opacity` | 只读预审、同一候选独立验收与报告。 |

策划已签收文档线 `9beef35c7dfc5a9bbe8e43b358fe3372a0dadabb` 的 §1–6。签收涵盖统一命令 `preview-edit-opacity`、三个 operation、`preview.kind=style-opacity` 与完整字段规则。原文 DRAFT 页首记录起草状态。 [R8 冻结契约](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/9beef35c7dfc5a9bbe8e43b358fe3372a0dadabb/docs/technical/style-opacity-authoring-r8.md)普通候选在服务端锁定实体、Track、Keyframe、
写入 tick 与规范化值，用新会话令牌标识每次成功发布。确认的 tick 仅用于取样。
沿用普通 Proposal、`accept-preview` 和 `clear-preview`。旧 `track-keyframe` 对
现有数值轨的直接改值是兼容入口。普通 Opacity UI 使用新流程，受控 Phase 1、分段、
既有 Group、Style fill 和 Camera 路由保持基线。

基线 Policy 词表的三条边界均需独立留证。公开 Schema 与 Core 均接受
`set_keyframe_value`，可经正常 open 和真实运行时 Policy 验证 403。
`add_keyframe` 受 Core Policy 支持，公开 open 禁止该权限声明，使用明确标注的
Core 有效运行时快照验证 403。新轨的首帧意图只能由 wildcard deny 覆盖。
`create_style_track` 是已登记的 Change intent，当前公开 Schema 和 Core 权限定义
均拒绝配置此动作。独立测试核对双 intent 和配置边界。若用拟态 Policy 拒绝验证
Studio 原子性，须写明注入点并保留证据的适用范围。
[变更权威](../../svm/change_authority.py) · [Policy 词表](../../svm/policies.py) · [Schema](../../schema/svm-document-v0.1.schema.json)

## 验收

- 正常 Demo 002 开档，a-face 建轨默认取基础值，初始键为 tick 0。以不同起始播放头
  预览及接受，核对一个有两条已登记 intent 的 Transaction 和一个子 Revision。
  重复目标、无基础样式、非 opacity 轨和非法数值返回 400，留存原会话。
- halo 在空白非零 tick 补键，保留其它键、Track ID、插值与 timebase。
  在 tick 0 与非零已有键改值，保留原 ID 和 tick。同值改值及重复 tick 按冻结契约
  拒绝。固定输出验证 linear、ease-in-out、相邻区间和末键保持。
- 候选活动时，顶层 Document、SVG 及 Revision 仍为已接受快照。覆盖保存、正式导出、
  取消、重开、Undo/Redo 和固定 viewBox 的 FINAL SVG。验收比较构造、几何和基础样式记录。
- 覆盖 400/403/409、并发确认、重复预览的新令牌、重开/导航回旧 head 后的迟到请求。
  模拟求值/渲染/响应准备失败，检查 Revision DAG、Document、历史、Runtime、
  活动候选、取景与独立片段保持。撤除故障后可重试。
- 签收完整契约 SHA 后派给③和④。集成候选就绪后发送同一 SHA 给④和⑤。
  同一 SHA 的 Windows/Ubuntu × Python 3.11/3.12 四格、真实 Edge、独立审查都通过
  后刷新上游，在干净本地 main 汇入候选并完成最终检查，再非强制直推。上游变动则
  同步后复验。发布后核对远端 SHA 和 main 的实际 CI checkout。

## 并行事项

A 线 PR #16/#17 保留来源证据，#19 与 #21 为 A-013.1 的独立草案，#20 为 A 线资料。
#14 的治理讨论与 R8 分开管理，遵循已生效的 #18。#9 的 provenance 读入问题独立跟踪。
A、B、C 各自验收。C R1-002 保持 DRAFT，G1 和 Phase 1 D1 分开。
[A 线 #19](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/19) · [A 线 #20](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/20) · [A 线 #21](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/21) · [#18](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/18) · [C 派工](video-repair-v0-dispatch.md)

## SHA 台账

| 项目 | 证据 |
| --- | --- |
| 冻结契约 | `9beef35c7dfc5a9bbe8e43b358fe3372a0dadabb` §1–6 |
| 实践 | `36eb43a8b00d127cdf377f20d748878f2bdfb0cf` |
| 独立测试 | 夹具 `8c97bcfa5879cbb53b43b6f04a6a3d586fbd5048` · 测试 `d41ab057817f57decdcffe736b6e7b3187ed00ae` |
| 集成候选 | `88443f930ff69a0b5c578c0bdd543238e7662dd9` · [四格 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49283490826) |
| 独立审查 | `c8d4910d32902edc6b7a1df5328cfe12434bd18c` · PASS · [审查报告](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c8d4910d32902edc6b7a1df5328cfe12434bd18c/docs/reviews/r8-style-opacity-88443f9.md) |
| 上游 main | `2fc3ff34720ffdf53eb609a0cc57f95836dca348` · [main 四格 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49772461833) |

实践提交的策划复测覆盖原版 Demo 002 的三类操作，以及把 a-face 作为静态
CreatePath 且基础 opacity 为 0.65 的真实 Edge 用例。halo 在 tick 12 以当前
采样值 0.55 补键后，tick 6 和 18 的 ease-in-out 样本分别为 0.425 和 0.675。
两套复测均核对原键/目标不随播放头移动以及固定取景重开。正式验收以整合候选
SHA 为准。

## 候选签收与发布复验

`88443f930ff69a0b5c578c0bdd543238e7662dd9` 的四格 Actions 均实际检出此候选，各
通过 611 项 unittest、7 项 Armor 及格式、类型和 CLI/Golden 检查。独立 CI 的
14 项 HTTP 和 Edge 均通过。独立审查签收 O1–O6，复跑 88 项专项及两项附加 HTTP。
Edge 在 Demo 002 派生工程验证带 Style 的 CreatePath 建轨、halo 补键和改值，
完成 22 个界面操作及 9 组下载。8 对固定取景 FINAL SVG 在重开前后逐字节一致。
[候选四格](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49283490826) · [独立签收](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c8d4910d32902edc6b7a1df5328cfe12434bd18c/docs/reviews/r8-style-opacity-88443f9.md)

签收后重新拉取上游 `main`，确认发布基线一致。专用本地 `main` 快进到已签收
候选，并汇入本文的签收记录。发布前对该提交重跑完整的本地检查和 Edge，发布后以
远端 SHA 与同提交的 main CI 复核。

## 上游发布复核

2026-12-16（Asia/Shanghai），干净本地 `main` 的发布提交
`2fc3ff34720ffdf53eb609a0cc57f95836dca348` 通过 611 项 unittest、7 项 Armor、
14 项 CLI/Golden 冒烟、Ruff、Pyright、JS 语法和真实 Edge。Edge 完成 22 个操作，
8 个固定取景 FINAL SVG 样本在重开前后逐字节一致。该发布提交相较已审候选的唯一
文件差异为本台账的签收记录。再次确认上游派工基线后，非强制直推并核对远端 SHA。
[发布提交](https://github.com/Gay-wushuang/Structured-Vector-Motion/commit/2fc3ff34720ffdf53eb609a0cc57f95836dca348)

`main` 的 push CI 四格全部通过。四份日志的实际 checkout 均为发布 SHA，每格通过
611 项 unittest 和 7 项 Armor。已签收整合候选为
`88443f930ff69a0b5c578c0bdd543238e7662dd9`。
[main CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49772461833) · [Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49772461833/job/153334433186) · [Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49772461833/job/153334433363) · [Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49772461833/job/153334433452) · [Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49772461833/job/153334433189)

## Halo 时间轴补验

实践线在 `36eb43a8b00d127cdf377f20d748878f2bdfb0cf` 上用 Edge 159.0.4402.55
打开 Demo 002 工作副本，从时间轴选中 `track:halo-opacity`。三个 tick 的
Inspector 数值和预览入口如下。

| Tick | 显示值 | 预览入口 |
| --- | --- | --- |
| 24 | 0.8 | 修改已有键 |
| 12 | 0.55 | 添加关键帧 |
| 0 | 0.3 | 修改已有键 |

实践复现还在 tick 12 预览以 0.45 补键，移动播放头到 tick 48 后接受，
新键保留在 tick 12。证据文件为 `edge/timeline-selection.json`，SHA-256
为 `a032a07d288fdd97990ce664950ebf57dc70e9c48c24ff336dd2ed8b2903d80e`。正式发布 SHA 为 `2fc3ff34720ffdf53eb609a0cc57f95836dca348`。
[Demo 002](../../demo/002-style-rhythm/scene.svm.json) · [发布 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49772461833)
