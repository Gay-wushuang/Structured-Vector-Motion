# SVM R7 独立审查 · PASS

2026-12-09，Asia/Shanghai。Codex `gpt-6.2-sol` / Extra High（`xhigh`）。审查从干净的独立 detached worktree 运行。**PASS 仅适用于集成候选 `03a983594a31c36d8039a88848e6952be9634909` 及冻结的 R7 E1–E7。** 本轮阻断清单为空。

## 版本证据

| 对象 | SHA |
| --- | --- |
| 上游 main / 派工基线 | `51dabfdcded91570ebb1321e0c653d48cffa037a` |
| 冻结契约 §1–6 | `cfa146d1392680a00abbda4a1df2188f50beb2bb` |
| 实践 | `a0646c4c13a04e2ab2e689bce43b0922d45cf708` |
| 独立测试 | `080c81d9309fd4c1f41914e76db91281454ca652` |
| 实际审查 checkout、集成分支、Edge 和四格 push CI checkout | `03a983594a31c36d8039a88848e6952be9634909` |

前四项均是候选的祖先，候选的契约文件与冻结版本逐字节相同。相对派工基线，生产差异限于 Studio 前端、Studio HTTP 分发和共享 Editor Session。Core Change Authority、Policy、ProposalAcceptor、Revision、Motion、SVG、全区间范围计算、Schema、CI 工作流和 research 路径 diff 为空。未发现该候选关联的 pull_request 运行。[冻结契约](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/cfa146d1392680a00abbda4a1df2188f50beb2bb/docs/technical/group-motion-keyframe-edit-r7.md) · [候选相对派工基线](https://github.com/Gay-wushuang/Structured-Vector-Motion/compare/51dabfdcded91570ebb1321e0c653d48cffa037a...03a983594a31c36d8039a88848e6952be9634909)

## E1–E7 独立复验

| 验收项 | 结果 |
| --- | --- |
| E1 / E2 路由、持久身份、历史 | 普通 Inspector 四通道使用统一命令，覆盖 tick 0 和非零已有键。用正常 HTTP 复跑并观察真实方法，单键位移及旋转和 scale 调用普通 validate/accept，多键位移调用 validate_anchored/accept_anchored。保护同轨其余键，允许范围仅目标键。播放头移到 tick 48 后接受仍只改变原目标 value，保持 Track/Keyframe/tick、其它键、来源及插值。接受生成一个子 Revision。Undo/Redo 返回确切的原父 Revision 与已创建的子 Revision。 |
| E3 错误与权限 | ID 与 tick 不匹配、非 Group 目标、额外确认字段、规范化同值、非正 scale 均失败且保留活动候选。普通 open 加载合法 deny 工程为 200，普通及锚定新预览均命中真实 `set_keyframe_value` Policy 403。接受拒绝夹具仅在准备待选时临时绕过 Policy，恢复后用正常 HTTP 接受，并检查原快照完整保留。 |
| E4 原子性与令牌 | 两类 R7 候选签发独立令牌。复跑替换、取消、并发接受、撤销重做及同文档重开。失效候选返回 409，重复确认最多生成一个修订。故障注入覆盖接受与导航的求值及渲染，失败时保持已接受状态、DAG、Redo、Runtime 和活动候选，撤销故障可重试。 |
| E5 数值与开档 | scale、Group 矩阵、Camera×Group 的有限输入反例均在新预览和接受处返回 400 并保持原状态。复跑静态路径、动态 Transform 和 Clip 成员的正例。额外复跑预审的 tick 0 重开和 tick 25 取样反例，详见下节。 |
| E6 Edge 整链 | Demo 001 与 Spec 31 共 34 条 HTTP UI 操作。两份工程均覆盖 ordinary 和 anchored，预览、取消和接受各阶段的正式下载均对应已接受状态。重开前后各 6 个固定视口 FINAL SVG 样本逐字节一致，共 12 对，0 浏览器错误。 |
| E7 兼容 | 旧两入口仍按原规则执行。普通与 Phase 1 的旧锚定无标识取消、确定性令牌复用、受控对照的锚定接受和来源展示、旧直提许可范围均通过。Phase 1 新命令返回 400。片段令牌保持独立，R1 tick 0 首键和 R6 后续插入保持兼容。 |

新命令只准备现有 `SetKeyframeValueChange`。接受前重新执行同一普通或锚定验证，并在独立 Runtime 准备响应后再提交。直接 scale 沿用 R5 的全区间范围与开档渲染。非 scale 沿用 R6 的目标 Group/Camera 组合范围与普通开档检查。旧非 scale 直接改值和旧锚定的范围按冻结契约的兼容约定保留。 [Inspector 路由](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/editor/studio/studio.js#L339-L403) · [准备与锚定保护](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/svm/editor_motion.py#L385-L447) · [接受与导航](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/svm/editor_motion.py#L493-L550) · [安全门禁](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/svm/studio.py#L359-L425)

### 独立交叉用例

以 Spec 31 的 tick 24 准备旧 `preview-keyframe`，再分别启动新 rotation（ordinary）或 translate.y（anchored）候选。两种情况下，漏令牌的 `clear-preview` 和 `accept-preview` 返回 400，提交原旧令牌返回 409，带覆盖字段的当前确认返回 400。失败的旧预览或直提也保留原活动候选。正常旧预览可以按原约定替换活动候选，成功的旧直提推进 head，之后 R7 旧令牌返回 409。新锚定候选的实际保护集等于同轨全部其它 Keyframe ID，有效范围为当前 Keyframe ID。 [令牌与取消](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/svm/editor_motion.py#L469-L515) · [HTTP 检查](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/svm/studio.py#L447-L516)

用 Spec 31，将静态 `origin` 改为 `[2,0]`、`scale` 改为 `6e307`，将已有 x 键 tick 24 从 `0` 改为 `1e308`。第一组 x 原键仅 tick 24 与 48，旋转 tick 0/24/48 为 180/0/0，候选普通开档取景失败。第二组 x 原键在 tick 0/24/48，旋转在 tick 0/24/25 为 0/0/180，候选在固定取景 tick 25 溢出。两组新锚定预览和显式接受均返回 400。接受复验只在准备候选时隔离开档/仿射检查，随后恢复检查并提交正常 HTTP 接受请求。活动候选和接受状态保持，原文件可重开并在对应 tick 渲染。脚本位于本机临时目录 `svm-r7-review-03a9835-cross.py`，SHA-256 `0c9d61117835997f38a3c26fcfb0fb592035d418a892c2571219e39cf797c58f`。[独立套件的三类数值用例](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/tests/test_studio_group_keyframe_edit_r7.py#L265-L315)

## 命令与结果

| 命令或证据 | 结果 |
| --- | --- |
| `python -B -m unittest -v test_studio_group_keyframe_edit_r7 test_studio_group_keyframes_r6 test_studio_group_authoring test_studio_group_motion_r5 test_studio test_editor_motion test_anchored_regeneration`，`PYTHONPATH=tests` | 104 项通过，115.806 秒 |
| 本机交叉复跑脚本，`PYTHONPATH=.;tests` | 2 项通过，0.760 秒 |
| `node tests/studio_group_keyframe_edit_r7_edge.cjs`，`SVM_R7_EXPECT_SHA=03a983594a31c36d8039a88848e6952be9634909`；Playwright Core 1.58.2，Edge 158.0.4370.61，Python 3.12.10 | 退出 0，两个工程的 HTTP 及 FINAL 下载与重开通过。原始 `report.json` SHA-256 `2d81391b486df1b0af76dcd16cf4516d1c222fdfed75123ad4614bfa1f073010` |
| Ruff format、Ruff check、Pyright、JS 语法及 `git diff --check` | 全部通过 |
| 本机 `python -B -m unittest discover -s tests -v` | 前一会话未返回汇总或退出码。全套结果采用以下四份实际 checkout 日志。 |
| [Push CI #298](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48081711655) | Linux/Windows × Python 3.11/3.12 各通过 597 项全套及 7 项 Armor。逐格核对 `git log -1 --format=%H` 为本候选 SHA。 |

[Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48081711655/job/147531243790) · [Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48081711655/job/147531244261) · [Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48081711655/job/147531244320) · [Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/48081711655/job/147531244501) · [Edge 复跑入口](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/03a983594a31c36d8039a88848e6952be9634909/tests/studio_group_keyframe_edit_r7.md#signed-r7-acceptance)
