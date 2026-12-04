# R5-004 · Group Motion 独立 CI 测试线验证说明

日期 2026-12-03。本记录属 CI 测试线（R5-004），基线为 [PR #10](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/10) 固定 HEAD `0ab30d6503bf25fa083feb76c6b015acddc75c4c`，在独立工作树 `D:\codex\svm-r5-group-motion-tests` 的 `codex/r5-group-motion-tests` 分支执行。本线范围为独立测试和验证说明。TRAE CN / GLM-5.3 额度中断后，按用户确认使用 Codex（GPT-6.2 Sol）接手核验。

2026-12-04 同步记录。独立分支的 [CI #246](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47125404607) 在提交 `f74ba17` 上复现下文的 9 个失败断言。[PR #10](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/10) 随后合入 R5 实现与独立测试。测试分支已同步合并提交 `12a0737cf53c4155edb07e8ecef46e847a408a32`，以下旧基线与候选记录留存为对应提交的历史证据。[合并后的主分支 CI](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47179367230)

## 契约与基线

| 对象 | 记录 |
| --- | --- |
| 签收契约 | `4c68db05a8716be4086baee6d8ccb4811da8e661` 的 [group-motion-authoring-r1-frozen.md §7](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/4c68db05a8716be4086baee6d8ccb4811da8e661/docs/technical/group-motion-authoring-r1-frozen.md)（R1 冻结稿 + R5-002 增补） |
| 策划签收记录 | `052933e864e7cb78fd59ee578454230b8773925c` 的 `docs/planning/group-motion-r5.md`，载明复现与门禁 |
| 固定 main | `aae591d3b67c8dd8452e7305398a52b5e9a4d400` |
| 测试基线 | `0ab30d6`（R4 实践候选 `43505eb` 已为其祖先；R4 两个 Group 测试模块随基线在位） |
| 实践线提交 | `f1b4cb550112a332b804f1daea086f59b0d80e74` |
| 独立测试提交 | `d9f99661b643fab55eb47c3a065672efb893c607`，直接基于固定 R4 候选 |
| 整合候选 | `71f62f3fd265a0c5ed1a378d60746be6989338d5`，三个父提交分别为签收契约、实践和独立测试 |

## 独立复现（旧候选 `0ab30d6`）

通过正常 Studio HTTP 入口（`create_server` loopback Handler）独立复现四项阻断，运行日志与复现脚本存于 `D:\codex\svm-r5-repro\`：

| 编号 | 复现结果（均为缺陷证据） |
| --- | --- |
| R5-H1 | 在 Demo 001 副本接受普通建轨并打开锚定位移预览后，注入渲染故障令 `undo`：HTTP 400，但 head 已切到父修订、Redo 路径已追加、活动预览被清除。与策划复测一致。 |
| R5-H2 | Demo 001 信号组 `origin=[3,0]`、去除原 scale 轨、旋转 tick 0 为 0° / tick ≥ 18 为 45°：`scale=7e307` 在 tick 24 预览与接受均 200；随后 `GET /api/state?tick=0` 400（对象组变换超出可渲染范围），重开所接受 Document 亦 400（画布范围包含无效坐标），活动工程保持原 head。 |
| R5-H3 | 边界分层已与契约一致：两份 deny 工程（`create_group_transform_track` / `add_keyframe`）经普通 `open` 均在 `edit_permissions` 被 Schema 拒绝（400）；`add_keyframe` 经绕过 Schema 的运行时快照走真实 policy 得 403；`create_group_transform_track` 经已登记 intent + Proposal Policy 注入夹具得 403。 |
| R5-H4 | 默认 Studio 卫星在 tick 48 有效坐标 `(400, 346)`：单轴 `(510,346)`、`(400,400)` 与原位均因未变化轴的 no-op Keyframe Change 返回 400（`SetKeyframeValueChange must change the canonical value`）；双轴 `(510,400)` 200。静态参数单轴（`op:planet` → `(410,240)`）虽 200，但事务内混入未变化轴的 no-op `SetOperationParameterChange`。 |

## 新增独立测试

唯一新增测试文件 [tests/test_studio_group_motion_r5.py](../../tests/test_studio_group_motion_r5.py)，14 个用例方法，与 §7.7 验收表对应。测试经同锁 HTTP 会话断言，不触生产代码：

| 用例（方法） | 验收项 | 判据 |
| --- | --- | --- |
| `test_undo_failure_preserves_everything_and_retries`（渲染/求值两种故障 subTest） | U1 | 故障期间 undo 400；head、Document、DAG、undo/redo 路径、Runtime 渲染与活动普通预览全等；移除故障后同一请求成功，redo 仍 checkout 同一既有子修订 |
| `test_redo_failure_preserves_everything_and_retries`（两种故障 subTest） | U1 | 对 redo 对称：失败后状态全等可重试，重试回到同一既有子修订 |
| `test_pending_preview_stays_usable_after_failed_undo` | U1 | 失败后锚定预览不只保留，仍可成功接受成真实子修订 |
| `test_known_unrenderable_scale_is_rejected_before_writes` | S1/S3 | §7.3 复现形（7e307 @ tick 24）在预览边界 400；工程、DAG 与已有普通预览不变，且被保留预览仍可接受 |
| `test_normal_scale_samples_saves_and_reopens_with_fixed_view_box` | S2 | scale 2.5 预览接受，在 tick 0/12/24/48 取样；保存重开后固定 viewBox 下 FINAL SVG 字节等价，`data-svm-quality` 为 FINAL |
| `test_public_open_rejects_both_deny_actions_and_preserves_the_active_project` | P1/P2 | 两动作 deny 工程普通 `open` 均 400（错误指向 `edit_permissions`）；活动工程与已有预览不变 |
| `test_group_track_policy_fixture_denies_preview_and_accept_separately` | P3 | 已登记 intent + 注入夹具在预览、接受两个入口分别 403；均无部分写入，候选保留 |
| `test_add_keyframe_real_policy_denies_preview_and_accept_separately` | P4 | Core 有效快照绕过公开 Schema。建轨预览使用真实 policy 返回 403；临时允许准备候选后，显式接受恢复真实 policy 并返回 403。两次均无写入 |
| `test_stale_head_and_preview_requests_are_conflict_errors` | P5 | 过期 head/preview 409（含无 pending 时格式正确标识）；畸形标识 400；有候选时其他标识 409 且候选保留 |
| `test_move_submits_only_changed_axes_at_a_recorded_keyframe_tick` | M1/M2 | 零轴 200 无提交；单轴仅一 Change；双轴同一 Transaction 同一子修订 |
| `test_move_covers_unrecorded_ticks_and_static_parameters` | M1 | 区间内未记录 tick 仅变化轴得 AddKeyframeChange；静态参数单轴不含 no-op Change；静态零轴 200 无提交 |
| `test_move_keeps_policy_and_core_noop_guards` | M1 | 轴去重不得绕过 Proposal Policy（注入 403）与 Core no-op 校验（track-keyframe 同值 400） |
| `test_four_channel_first_frame_commit_stays_atomic` | T1 | Spec 31 副本四通道逐个预览接受：每通道一次 commit、两 Change 同 Transaction、tick 0 首帧取静态基值、链式单亲修订 |
| `test_anchored_accept_save_reopen_and_final_export_survive` | T1 | 锚定位移预览经 `accept_anchored` 接受、保存重开 SVG 等价、FINAL 导出来自已接受状态 |

普通/锚定/片段分发、Golden O 与既有 Studio/Phase 1 回归由随基线在位的 R4 两模块及全量套件覆盖（`tests/test_studio.py` 含 `accept-segment` 流程、`tests/test_anchored_regeneration.py` 含 Golden O），本线不重复建用例。

## 在旧候选上的预期红

本测试文件按签收合同编码修复后语义。在 `0ab30d6` 上独立运行得 **14 方法：7 绿 / 7 红（含 subTest 共 9 项失败）**，红项对应 H1、H2、H4 的未修复行为，失败原因与复现一致：

| 红项 | 在 `0ab30d6` 上的失败原因 |
| --- | --- |
| `test_undo_failure_preserves_everything_and_retries`（render/evaluation 两个 subTest） | 400 后 head 已切换、状态 SVG 不等（U1 缺陷） |
| `test_redo_failure_preserves_everything_and_retries`（render/evaluation 两个 subTest） | 400 后 head 已切到子修订、Redo 路径已消费（U1 缺陷） |
| `test_pending_preview_stays_usable_after_failed_undo` | 失败 undo 后状态不等、锚定预览被清除（U1 缺陷） |
| `test_known_unrenderable_scale_is_rejected_before_writes` | `200 != 400`：7e307 预览被放行（S3 缺陷） |
| `test_move_submits_only_changed_axes_at_a_recorded_keyframe_tick` | 零轴移动 `400 != 200`（M2 缺陷） |
| `test_move_covers_unrecorded_ticks_and_static_parameters` | 事务混入未变化轴的 no-op `AddKeyframeChange`（M1 缺陷） |
| `test_move_keeps_policy_and_core_noop_guards` | 单轴移动 `400 != 200`（M1/M2 缺陷；守卫项本身通过） |

绿项包括正常 scale、独立权限和过期标识检查、首帧原子性与锚定回归。2026-12-03 按测试提交在固定基线复跑 14 项，仍有 9 个预期失败断言。旧候选完整套件的留存日志为空，该次完整套件无可核对结果。

## 整合候选门禁

[Push CI #241](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908) 的事件为 push。四个作业的 checkout 日志均指向 `71f62f3fd265a0c5ed1a378d60746be6989338d5`。各作业通过 Ruff 格式检查和 lint、Pyright、全量测试、Armor 研究测试与 CLI/Golden 冒烟。

| Runner | unittest | Armor | 跳过 |
| --- | --- | --- | --- |
| [Ubuntu / Python 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511852252) | 556 通过 | 7 通过 | 0 |
| [Ubuntu / Python 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511851853) | 556 通过 | 7 通过 | 0 |
| [Windows / Python 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511852021) | 556 通过 | 7 通过 | 0 |
| [Windows / Python 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46895839908/job/143511852323) | 556 通过 | 7 通过 | 0 |

PR #10 的分支 HEAD 为 `0ab30d6503bf25fa083feb76c6b015acddc75c4c`。历史 [PR CI #231](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46815404051) 四个作业实际 checkout 的测试合并提交均为 `ce1c6cde2e3fcbaaca5d15a4ebec9124d484c5b9`，各通过 536 项 unittest 和 7 项 Armor，跳过 0。[Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46815404051/job/143235654914) · [Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46815404051/job/143235654918) · [Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46815404051/job/143235654900) · [Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46815404051/job/143235654466)

R5 整合候选的 PR merge CI 为 NOT RUN。#231 是 R4 的历史合并快照，#241 是 R5 精确整合 HEAD 的 push 记录，R4 保持 BLOCKED。

本地 Windows / Python 3.12.10 对同一整合候选执行了以下命令。日志在 `D:/codex/svm-r5-repro/resume-20261202/`。

| 命令 | 结果 |
| --- | --- |
| `python -m unittest discover -s tests -p test_studio_group_motion_r5.py -v` | 14 通过 |
| `python -m unittest discover -s tests -p test_studio_group*.py -v` | 52 通过，含 14 项独立测试 |
| `python -m unittest discover -s tests -v` | 556 通过 |
| `python -m unittest -v research.studio-motion-reconstruction.test_armor_validation` | 7 通过 |
| `python -m ruff format --check .`、`python -m ruff check .`、`python -m pyright`、`python -m compileall -q svm tests` | 退出 0 |
| `node --check editor/studio/studio.js` | 退出 0 |

补充的 3 项本地 HTTP 检查另存为 `r5-continuation-probes.py` 和 `continuation-probes.log`，均通过。Undo/Redo 的求值、渲染故障均检查到同一 Runtime 对象、相同 Redo 路径和同一 pending 对象，公开状态、Document 和 DAG 保持，去除故障后 checkout 同一既有目标。另验证有活动预览时零轴移动返回 200 且不调用 commit，以及预览期间已接受 FINAL SVG 与候选 SVG 分离。补充检查属于本地证据，四格计数沿用实际 checkout 中的 14 项 R5 测试。

## 浏览器原始证据

Codex Windows 内置浏览器，HTTP User-Agent 标识为 Chromium `158.0.0.0`，Studio 服务器运行于 Python `3.12.10`。服务器 checkout 为 `71f62f3fd265a0c5ed1a378d60746be6989338d5`。Demo 001 副本使用签收反例的 Signal Group 夹具，Spec 31 副本清空动画 Track 以逐条验证首帧。

- **Demo 001**。浏览器在 Tick 24 提交 `7e307` Scale 预览，返回 400，随后普通 Scale 预览及取消仍在原 Revision。接受 Scale `2.5` 后，按 Tick 0 取景并在 Tick 24 下载 SVG，保存工程并从下载的文件重新打开后，以同一 viewBox 和 tick 再次下载。两份文件均标记 FINAL，且逐字节相同。
- **锚定预览**。Demo 001 重开后，在 Tick 60 将既有 Group 位移 Y 由 `-0.02` 调整至 `0.03`。预览期间导出的 SVG 逐字节匹配已接受的响应，和候选 SVG 不同。接受后新 Revision 为 `revision:36d106a44692dbfeb3a6c15a7ecef13c7894924167607a51d93738aefb634735`，实际下载的 FINAL SVG 随之变化。
- **Spec 31**。播放头位于 Tick 17 时，依次接受位移 X、位移 Y、旋转角度、正 Scale。每次建立一个新 Revision 和一条仅含 Tick 0 首帧的 Track，插值交替使用 `linear` 和 `ease-in-out`。撤销回到旋转提交，重做回到同一个 Scale 子 Revision。保存并重开下载的工程后，按同一 viewBox 和 Tick 17 下载的 FINAL SVG 逐字节相同。
- **过期候选**。在第二个浏览器标签页取消普通建轨预览后，第一个标签页提交旧标识得到 409。刷新后仍是原 Revision，预览已清除。
- **单轴与历史**。在整合候选的另一独立 Studio 实例中，Tick 48 将卫星沿 X 轴从 `(400, 346)` 横拖到约 `(510.08, 346)`。Revision 从 `55aceb224d80` 切到 `b87a3b75df0c`。撤销还原原坐标及原 Revision，重做还原拖动后的同一个 Revision。纵移、双轴、零轴和故障注入另由 HTTP 独立测试覆盖。

| 固定采样 | 下载前 Revision（省略 `revision:` 前缀） | 重开 Revision（省略前缀） | 两份 FINAL SVG 的 SHA-256 |
| --- | --- | --- | --- |
| Demo 001 · Tick 24 | `496c2d26a07e1be9604bde18d7d925b1790bd2cac4d57c352bc2bbc626765bc9` | `488f50396f46d3bdf35efa389f61fc25e4ead7e86f49d3ba3c1c7abdc3d7d40a` | `204267e3a5c8934661a05e395f3ee1f24d851b509d1d3926d2d68a56bdc83321` |
| Spec 31 · Tick 17 | `d758c32f0b74d95ba178006c8e754a4b003316a6f82035045d757ae2f67e0c63` | `20904fbe35d087b2c330e19dd118b427966c62cb43e0f7876a8527d4a78f57bb` | `00dc6b9ad84f8fbe4506a9ff9d514823f93e7ad036a52ff24c6b3cc61209a4dc` |

本地证据目录 `D:/codex/svm-r5-repro/resume-20261202/browser-r5-codex/` 包含真实的 `browser-http.jsonl` 请求与响应、浏览器下载的工程和 SVG、`browser-validation.json` 校验结果及 `github-checkouts.json`。校验程序比对浏览器下载和原始响应的 FINAL SVG 字节，并核对保存文件内容与实际重开请求。

## 交付

独立测试完整 SHA 为 `d9f99661b643fab55eb47c3a065672efb893c607`。测试分支提交这份验证说明，整合候选与远端运行的对应关系见上表。R5-005 独立审查与 PR #10 合并决定仍待签收。
