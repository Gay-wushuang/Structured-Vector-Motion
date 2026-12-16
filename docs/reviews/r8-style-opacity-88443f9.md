# SVM R8 独立审查 · PASS

**审查对象 `88443f930ff69a0b5c578c0bdd543238e7662dd9`，阻断清单为空。** 2026-12-14 独立执行复验，2026-12-16 核对完整 CI 作业日志并签收。平台为 Codex，模型 `gpt-6.2-sol`，推理档位 Extra High（`xhigh`）。

| 对象 | SHA |
| --- | --- |
| 实际审查 checkout、集成分支、Edge 及四格 Push CI checkout | `88443f930ff69a0b5c578c0bdd543238e7662dd9` |
| 派工基线与签收时上游 main | `5103840f3ef6ee7aa6f474a77865576bdb98ccae` |
| 签收契约 §1–6 | `9beef35c7dfc5a9bbe8e43b358fe3372a0dadabb` |
| 实践 | `36eb43a8b00d127cdf377f20d748878f2bdfb0cf` |
| 独立测试 | `d41ab057817f57decdcffe736b6e7b3187ed00ae` |

基线、契约、实践和独立测试均为候选祖先。候选中的契约文件与策划签收版本逐字节一致。生产改动集中在 Studio 前端、Studio HTTP 和共享 Editor Session。Core Motion、Change Authority、ProposalAcceptor、Revision、Policy、SVGRenderer、范围计算、Schema、research 和工作流与派工基线一致。候选证据使用 Push CI #313。 [策划签收](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/docs/planning/style-opacity-r8.md#L35-L42) · [签收契约](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/9beef35c7dfc5a9bbe8e43b358fe3372a0dadabb/docs/technical/style-opacity-authoring-r8.md)

## O1–O6 独立复验

| 验收 | 结果 |
| --- | --- |
| O1 原子建轨 | Demo 002 `entity:a-face` 在 tick 24 预览，移动到 tick 48 确认后仅建一条轨与一枚 tick 0 首键。普通 Proposal 含 `CreateStyleTrackChange` 和 `AddKeyframeChange`，仅一条子 Revision。默认基础 opacity、显式 0/1、两种插值、timebase 和 Motion 版本回归通过。无 Style、重复目标及不兼容的 v0.1 版本升级均失败并保留原状态。 |
| O2 补键、改值与身份 | halo 在空白 tick 12 补键，在 tick 24 及 tick 0 改值，接受取样 tick 独立于目标 tick。已有 ID、其它键和插值保留。重复 tick 和规范化同值改值返回 400。等于采样的显式补键通过。tick 6/12/18 从 `0.378125 / 0.55 / 0.721875` 变为 `0.425 / 0.55 / 0.675`。另验两种插值的相邻区间、首尾保持和身份冲突后缀。 |
| O3 权限三层 | `create_style_track` 与 `add_keyframe` 的 deny 普通开档返回 Schema 400。`add_keyframe` 另以 Core-valid 工程装载夹具临时绕过 Schema，随后真实 Policy 在独立补键及建轨首键处拒绝并保持原态。`set_keyframe_value` deny 正常开档 200，真实 Policy 预览和接受均返回 403。`create_style_track` 的 403 由 Policy 层注入，逐入口断言已登记的建轨 intent 及无部分写入。 |
| O4 历史、令牌与失败 | 复跑替换、取消、重开、Undo/Redo、并发接受和同令牌重试。三个操作分别注入响应投影错误，失败取消及失败接受均保留已接受状态、DAG、Runtime、Redo、viewBox 和活动候选。撤去故障后原令牌可取消，重新预览获得新令牌及相同持久 ID，接受后可重开。 |
| O5 Edge | 同候选 Edge 使用 Demo 002 的工作副本，将 a-face 改成有 Style 的 `CreatePath`。界面建轨可达。分别在建轨、补键、改值的活动预览中、取消后和接受后核对已接受状态的工程与正式 SVG 下载。22 个操作、9 组下载、8 对固定取景 FINAL 样本重开前后逐字节一致，0 个浏览器错误。 |
| O6 回归 | 旧数值直提、R1 Group 首键、R5 原子性与 scale、R6 插键、R7 改值与锚定、独立片段均通过。真实 Phase 1 recovery 拒绝三类新命令，旧锚定仍可提交并保留来源对照。 |

三类新候选复用普通 Proposal 验证。接受用隔离 Runtime 重验 Policy、普通开档渲染和当前取样响应，再提交原 Proposal。Inspector 为有 Style 的 Entity 提供 opacity 控件，随后才处理数值构造参数。 [Session 组装](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/svm/editor_motion.py#L238-L351) · [取消与接受](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/svm/editor_motion.py#L604-L665) · [安全检查](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/svm/studio.py#L349-L431) · [Inspector](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/editor/studio/studio.js#L411-L490)

## 附加 HTTP 复现

1. 正常打开 Demo 002，用旧 `track-keyframe` 将 halo 的 tick 0 改为 `0.25`，Undo 回到带 Redo 的原 head。分别准备 a-face 建轨、halo tick 12 以 `0.55` 补键、halo tick 24 改为 `0.55`。在 `Studio._project` 注入投影失败后，以当前令牌确认或取消均返回 400，原状态和候选保留。恢复后同令牌取消成功。相同输入重新预览得到新令牌和相同目标 ID，接受清空普通 Redo 并保留旧修订分支。重开取 tick 0/6/12/18/24/48/200，三个操作共 21 对固定取景 FINAL SVG 逐字节相同。
2. 删除 Demo 002 的 halo 轨原 tick 0 键。正常开档后 tick 0 保持 tick 24 的 `0.8`。新入口在空白 tick 0 补键返回 400，在 tick 12 补 `0` 成功。预览期顶层 SVG 仍为 `0.8`，候选 SVG 显示 `0`。接受重开后 tick 0 保持新首键 `0`，其它键和基础 Style 保留。

附加用例脚本为本机临时 `svm-r8-review-88443f9-cross.py`，SHA-256 `9c55bbe1c018548953d47dd4b266fcae2cb7a5874b7f13a4d9031e54b9bcfa6c`。 [权限夹具](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/tests/test_studio_style_opacity_r8.py#L351-L403) · [Phase 1 夹具](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/tests/test_studio_style_opacity_r8.py#L483-L500)

## 命令及证据

| 命令或证据 | 结果 |
| --- | --- |
| `python -B -m unittest -v test_studio_style_opacity_r8 test_style_motion test_motion_revision test_studio test_studio_group_motion_r5 test_studio_group_keyframes_r6 test_studio_group_keyframe_edit_r7 test_anchored_regeneration`，`PYTHONPATH=tests` | 88 项通过，95.969 秒 |
| 附加 HTTP 脚本，`PYTHONPATH=.;tests` | 2 项通过，2.019 秒 |
| `python -B -m unittest discover -s tests -v` | 611 项通过，542.685 秒，最终汇总 `OK` |
| `python -B -m unittest -v research.studio-motion-reconstruction.test_armor_validation` | 7 项通过，0.976 秒 |
| `node tests/studio_style_opacity_r8_edge.cjs`，`SVM_R8_EXPECT_SHA=88443f930ff69a0b5c578c0bdd543238e7662dd9` | Edge 159.0.4402.55，Playwright Core 1.58.2。原始 `report.json` SHA-256 `9535e4bba41526fc2fb94680786b6add6d633ce4c718e333e633cba355614381` |
| Ruff format、Ruff check、Pyright、JS 语法、`git diff --check` | 全部通过 |
| [Push CI #313](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49283490826) | 四个作业均成功。逐格核对 `git log -1 --format=%H` 为审查 SHA，每格 611 项全量及 7 项 Armor 通过。 |

[Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49283490826/job/151632045600) · [Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49283490826/job/151632045937) · [Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49283490826/job/151632046223) · [Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/49283490826/job/151632046248) · [Edge 复跑入口](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/88443f930ff69a0b5c578c0bdd543238e7662dd9/tests/studio_style_opacity_r8.md)
