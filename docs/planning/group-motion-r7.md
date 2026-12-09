# SVM R7 · Studio 已有 Group 关键帧改值

## 派工基线与范围

上游 `main` 与派工基线均为 `51dabfdcded91570ebb1321e0c653d48cffa037a`。R6
发布提交 `5a99e344febd0994955f7457a1ad2a3a05590e9b` 已是其祖先，四格 main CI
实际检出此发布 SHA。随后入库 R6 固定区间采样回归、发布复核与 #18 治理说明。派工基线四格各通过 584 项 unittest 与 7 项 Armor。
[R6 发布 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47793451786) · [派工基线 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48005335515) · [R6 台账](group-motion-r6.md)

普通 Studio 工程的 Inspector 统一预览、取消和显式接受已有 Group `translate.x`、
`translate.y`、`rotation_degrees`、`scale` 键值变更，包括 tick 0。已有键绑定
Track ID、Keyframe ID 和原整数 tick，单次接受仅使用注册的
`SetKeyframeValueChange` 并产生一个子 Revision。保留 Track 与 Keyframe 身份、
tick、timebase、插值、来源以及其他键和轨道。移动关键帧、删除、改 easing、
Style/Opacity 和 Camera 轨道编辑排在后续。复用 Demo 001、Spec 31/32 和 R6 取样证据。
[Core 改值](../../svm/revisions.py) · [Spec 31](../../spec/31-group-transform-motion.md) · [Demo 001](../../demo/001-group-motion/)

## 契约与分工

基线的 `preview-keyframe` 在已有多键 Group 位移轨上构建锚定 Proposal，保护同轨其它
键并走 `accept_anchored`。普通 rotation、scale、单键位移在 Inspector 直接写入。
旧 HTTP `track-keyframe` 对普通数值轨仍是直接改值，Phase 1 受控路径拒绝直接位移、
保留旧锚定预览。Phase 1 现有测试在取消后重做同一请求并复用相同候选 ID，R7 须隔离
新候选令牌的生命周期与旧端点行为。普通 `open` 已支持 `set_keyframe_value` deny，
可在正常工程验证真实 Policy 403。R6 的 `add_keyframe` Schema 边界单独沿用。
[Studio 分发](../../svm/studio.py) · [Phase 1 回归](../../tests/test_studio.py) · [公开 Schema](../../schema/svm-document-v0.1.schema.json)

候选通过同一 `DocumentEditorSession` 的 Proposal 验证、预览槽和接受路径。普通
Inspector 发一个统一动作，服务端保留多键位移的锚定范围与提交路径，由单键位移、
rotation、scale 的普通 Proposal 补齐其余改值。既有 HTTP 端点和 Phase 1 Inspector
保留旧行为。新候选固定写入目标并各自使用会话级新令牌；播放头仅改变取样。
策划签收了 `cfa146d1392680a00abbda4a1df2188f50beb2bb` 的 §1–6，实践和 CI 均已收到此确切版本。文档线草案为 `c0eee45a07d8b83a215d7017d29bf361d0eebfb3`。文档续接环境报错后，策划在自己的分支上完成定稿，保留文档分支原提交。 [R7 冻结契约](../technical/group-motion-keyframe-edit-r7.md)

| 线 | 分支 | 本轮责任 |
| --- | --- | --- |
| ① 策划 | `agent/planning-r7-group-keyframe-edit`、`codex/r7-group-keyframe-edit-integration` | 基线、契约签收、同提交门禁、直推和发布台账。 |
| ② 文档 | `agent/docs-r7-group-keyframe-edit-contract` | 既有接口对照、请求和候选协议、状态与错误、验收。 |
| ③ 实践 | `codex/r7-group-keyframe-edit` | 现有 Session、HTTP 和 Inspector 改值路径；复用现有范围证明。 |
| ④ CI | `codex/r7-group-keyframe-edit-tests` | 先准备夹具，后按签收契约验证 HTTP、真实 Edge 和四格实际 checkout。 |
| ⑤ 审查 | `agent/review-r7-group-keyframe-edit` | 先只读预审，后对确切候选独立验收并交报告 SHA。 |

## 验收门禁

- 四个通道及 tick 0。覆盖普通单键位移、锚定多键位移和普通 rotation/scale，
  保持同轨其他键、插值和来源记录。显式接受只产生一个子 Revision，Undo/Redo 恢复
  确切修订和已接受 FINAL。
- 多键位移继续以同轨其它键为 anchors，其余保护范围、Proposal 审计和 Revision
  提交遵循已有 `accept_anchored` 路径。普通 Phase 1 之外的既有直接写 API 本轮
  继续兼容，受控 Phase 1 入口和权限基线独立回归。
- 复用 R5 scale 全区间、渲染和正常开档证明。非 scale 沿用 R6 Group 仿射与外层
  Camera 组合范围及真实 tick 0 开档渲染，覆盖插入点以外失效。静态 Path 与后接
  Transform、Clip 的动态构造仍能正常改值。
- 预览发布和显式接受各自验证。覆盖同值、错误 Track/Keyframe/tick、非法值、真实
  Policy 403、过期 head/候选、重新制作同样候选、双请求竞争和响应投影失败。失败留存
  head、文档、修订 DAG、Redo、已接受 Runtime、活动候选和独立片段。候选不影响
  正式保存与导出，接受后按固定 viewBox 对比重开前后 FINAL SVG。
- 契约签收后派给实践与 CI；集成实际交付提交后发送确切候选给 CI 与独立审查。候选
  的 Windows/Ubuntu × Python 3.11/3.12、浏览器和独立审查均绑定同一完整 SHA。
- 全绿后刷新上游 `main`、核对完整差异，在干净本地 `main` 汇入候选并最终测试，
  通过后非强制直推；上游前进时同步并重验。再核对远端 SHA 与 main 的实际 CI checkout。

## 并行任务

- #9 的 `KeyframeCandidateTrack` provenance 正常读入问题独立跟踪。只在 R7
  案例保存已支持格式，R7 保留已有 provenance 数据。
- PR #16 历史素材与混合候选、#17 A-013.1 修复、#19 仅 A-013.1 的草案及 #20
  A 线资料由 A 独立验收。#14 仍打开，已生效规范以入库的 #18 / `AGENTS.md` 为准。
  [PR #16](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/16) · [PR #17](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/17) · [PR #19](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/19) · [PR #20](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/20) · [PR #18](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/18)
- A、B、C 可并行独立开发与验收。跨域集成才使用 A → B → C 的交接顺序。C R1-002
  仍为 DRAFT，G1 与 Phase 1 D1 各有独立签收。 [域管控](../../AGENTS.md) · [C 派工](video-repair-v0-dispatch.md)

## SHA 台账

| 项目 | 最新证据 |
| --- | --- |
| 冻结契约 | `cfa146d1392680a00abbda4a1df2188f50beb2bb` |
| 实践 | `a0646c4c13a04e2ab2e689bce43b0922d45cf708` |
| 独立测试 | 夹具 `42a5a62b55b563f722c8606c0ab9aaf6bba6056f` · HTTP / Edge `080c81d9309fd4c1f41914e76db91281454ca652` |
| 集成候选 | `03a983594a31c36d8039a88848e6952be9634909` · [四格 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48081711655) |
| 独立审查 | `f8243f71c68216291a63605db5d137e7173aaea6` · PASS · [审查报告](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/f8243f71c68216291a63605db5d137e7173aaea6/docs/reviews/r7-group-keyframe-edit-03a9835.md) |
| 上游 main | `5103840f3ef6ee7aa6f474a77865576bdb98ccae` · [main 四格 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48313068098) |

只读预审在固定基线上证实，旧接口允许某些当前帧可用、后续帧或开档失败的有限
值。旧锚定重做相同请求还会复用候选标识。R7 的两类新候选包含范围证明和新令牌，
以隔离这些旧行为。兼容入口继续按冻结契约保留，尤其 Phase 1 已有的确定性令牌回归。
实践 SHA 的真实 Edge 预检覆盖 Demo 001 的四通道和 Spec 31 的两条单键位移，
含 tick 0、移动播放头后接受、Undo/Redo 和固定取景重开。

## 候选签收

`03a983594a31c36d8039a88848e6952be9634909` 的四格 Actions 均实际检出候选 SHA，各
通过 597 项全量 unittest、7 项 Armor 及静态检查和 CLI/Golden 冒烟。独立 CI
通过 13 项 HTTP 与 Edge 回放。审查报告记录 104 项专项和 2 项交叉测试通过。
两类候选分别实际经过普通与锚定接受。旧令牌和无令牌取消无法操作 R7 候选。
Scale、刚体和 Camera 溢出在预览和接受处均原子拒绝。Demo 001 和 Spec 31 的
12 对固定取景 FINAL SVG 重开前后逐字节一致。
[候选四格](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48081711655) · [独立签收](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/f8243f71c68216291a63605db5d137e7173aaea6/docs/reviews/r7-group-keyframe-edit-03a9835.md)

签收后重新拉取上游 `main`，仍为派工基线。候选改动覆盖本文、冻结契约、Studio
Session/HTTP/Inspector 及独立测试。Core、Schema、既有范围证明、Spec、Demo、
#18 和 CI workflow 保持基线。专用本地 `main` 快进到候选并汇入本签收记录，
发布提交相较已审候选的唯一文件差异为此台账。发布后在策划分支登记远端 SHA
和 main 四格复核结果。

## 上游发布复核

2026-12-09（Asia/Shanghai），干净本地 `main` 的发布提交
`5103840f3ef6ee7aa6f474a77865576bdb98ccae` 通过 597 项 unittest、7 项 Armor、
14 项 CLI/Golden 冒烟、Ruff、Pyright、JS 语法与两套真实 Edge 回放。该提交相对
已审候选的唯一差异为本文档的签收记录。推送前再次确认上游仍是派工基线，随后
非强制直推。远端 ref 与已验证发布 SHA 一致。
[发布提交](https://github.com/Gay-wushuang/Structured-Vector-Motion/commit/5103840f3ef6ee7aa6f474a77865576bdb98ccae)

`main` 的 push CI 四格全部通过。四份日志实际 checkout 均为发布 SHA，每格通过
597 项 unittest 和 7 项 Armor。集成分支继续指向同提交独立审查已签收的
`03a983594a31c36d8039a88848e6952be9634909`。
[main CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48313068098) · [Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48313068098/job/148335089690) · [Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48313068098/job/148335090452) · [Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48313068098/job/148335090343) · [Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48313068098/job/148335090224)

## 固定数值采样补验

独立测试分支在已签收候选 `03a983594a31c36d8039a88848e6952be9634909` 上追加
`37f15bcac09090cb724c6b70861f9fcc8825d6ce`。该提交只涉及测试与验证说明。
正常 Studio HTTP 在 Spec 31 旋转轨改动中间键及末键后，验证相邻插值段的
linear 与 ease-in-out 固定数值，并覆盖末键后至 tick 1,000,000 的保持值。
接受时移动播放头仍只改变取样位置。
[补测提交](https://github.com/Gay-wushuang/Structured-Vector-Motion/commit/37f15bcac09090cb724c6b70861f9fcc8825d6ce)

补测的四格 CI 均实际检出补测 SHA，每格通过 598 项 unittest 和 7 项 Armor。
同 SHA 的 Edge 复跑覆盖 Demo 001 与 Spec 31，各 6 个固定取景的 FINAL SVG 样本在
重开前后逐字节一致。补验记录归独立测试分支，正式发布记录仍绑定上游
`main` 的 `5103840f3ef6ee7aa6f474a77865576bdb98ccae` 及其四格 CI。
[补验 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48316843977)
