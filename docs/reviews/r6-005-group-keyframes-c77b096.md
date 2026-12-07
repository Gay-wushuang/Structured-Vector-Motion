# SVM R6 第三候选独立复审 · PASS

2026-12-07，Asia/Shanghai。Codex `gpt-6.2-sol` / Extra High（`xhigh`）。审查使用干净的独立 detached worktree。

**结论为 PASS，仅适用于集成候选 `c77b0968c4c3ec8d892e61fa06be8a322d9f6f99` 的 R6 Group Motion 后续关键帧验收。** 旧报告中的两组溢出反例仍被原子拒绝。第二候选的五组普通几何兼容性回归已关闭。第三候选的独立复测中没有新增阻断。

## 版本证据

| 对象 | SHA |
| --- | --- |
| 实际审查 checkout、集成分支、Edge 记录和 Push CI 四个作业实际 checkout | `c77b0968c4c3ec8d892e61fa06be8a322d9f6f99` |
| 派工基线 | `c3f02a69ef3b9b16e10d3a1e7b843be54a0f83cc` |
| 冻结契约 §1–6 | `c877f0c9a28c6e357d2426cdbffc4643d14ea1bd` |
| 最终实践 | `725ea38577b58192299453a15c88e8d9367a59b5` |
| 独立测试头 | `ecb491b764398e06ecd9ea6380ad60d88669a52a` |
| 两个旧阻断候选 | `a010c3a852b8843374c24152b79b978577741a85`、`385abe7f4a3f0096c4de8394f13c0be953182094` |

派工基线、契约、实践、测试和两次旧候选均是审查 SHA 的祖先。契约文件与冻结版本逐字节相同。R5 §7 继续适用。Actions 查询未返回该候选关联的 pull_request 运行。本报告核验的是集成分支的 push 运行。若以 PR 交付，PR HEAD 和实际 merge checkout 需另行绑定。[冻结契约](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c877f0c9a28c6e357d2426cdbffc4643d14ea1bd/docs/technical/group-motion-keyframe-authoring-r6.md) · [两个原阻断反例](r6-005-group-keyframes.md) · [第二候选复审](r6-005-group-keyframes-385abe7.md)

## 独立 HTTP 复验

通过正常 `create_server(port=0)`、`POST /api/action` 和 `GET /api/state` 复跑。每个拒绝分别走公开预览入口和公开接受入口。接受实验通过 Session 暂存真实已授权的 Proposal，以独立抵达接受检查。普通开档遵循正式 Schema。对照 head、Document、修订 DAG、Redo、已接受 Runtime、viewBox 和活动候选。

| 检查 | 独立结果 |
| --- | --- |
| Group 早于首键插入。Spec 31 基础，`origin=[2,0]`、`scale=6e307`，x 仅保留 tick 48 的 0，rotation 在 tick 0/24/48 为 180/0/0。在 tick 24 插入 `1e308` | 候选 tick 24 可渲染，tick 0 失败。预览和接受各返回 400。用候选文件正常打开也返回 400。三次均保持会话原样，原文件可重开。 |
| Group 区间内插入。x 原键 tick 0/48 均为 0，rotation 为 `(0,0),(24,0),(25,180)`，其余同上 | 候选 tick 24 可渲染，tick 25 顶层 Group 矩阵溢出。预览和接受各返回 400，活动候选与已接受状态保留，原文件重开后 tick 25 可渲染。 |
| Camera 组合。在 Spec 31 启用 Motion 0.6，Camera position `[0,0]`、rotation 0、scale 键 `(0,1),(12,1),(13,1e200)`。Group x 在 tick 12 插入 `1e120` | 候选 tick 12 可渲染。tick 13 的两个矩阵单独有限，乘积溢出。预览和接受各 400，保持原状态，原文件重开 200。对照用 Camera 最后 scale 2 及 x 值 `0.25`，预览、接受和重开均为 200。 |
| 普通几何。Spec 31 x 轨 tick 12 插 `0.25`，tick 18 接受 | 12 组均通过，包括第二候选拒绝的三角形 Path、cubic Path、Transform 包裹 Path、Transform 包裹动画矩形和 Clip 包裹动画矩形。额外覆盖组外 Path、普通图元、静态 Transform/Clip、ConvertToPath、PathToPolygon 和直接动画矩形。 |
| Rotation 对照。cubic Path、动画 Transform、动画 Clip，在 tick 12 插 `10°` | 3 组预览、接受和重开均为 200。 |

16 个正例各在 tick 0、6、12、18、25、48、60 比对固定 viewBox 下重开前后的 FINAL SVG，共 112 对逐字节一致。每次接受只增加一个修订，构造保持一致。静态路径和动态包装的数值夹具见前次报告，本轮 PathToPolygon 使用闭合三角路径、`path` 输入、tolerance `0.001` 和 `nonzero`。HTTP 独立复跑文件位于机器临时目录 `svm-r6-review-c77b096-http.py`，SHA-256 为 `a615736ce612f396c7a03fd4fc6cd0f180521978144bafafea907395985a1bfb`。[旧夹具](r6-005-group-keyframes-385abe7.md#同类常规几何对照) · [候选内溢出测试](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/tests/test_studio_group_keyframes_r6.py#L493-L540) · [候选内 Camera 测试](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/tests/test_studio_group_authoring.py#L902-L933)

## 架构和失败原子性

- `svm/studio.py:374–424` 在非 scale 插键时调用原开档取景和 FINAL 渲染，再校验实际目标 Group 与 Camera。`svm/studio_scale.py:21–108` 对端点保持、线性与 smoothstep 的端点幅度做上界证明。它涵盖计算顺序中的乘加与 Scene/SVG 规范化，并按最外 Camera 与目标 Group 的两项乘加证明组合有限。普通成员 `CreatePath`、`Transform` 和 `Clip` 可沿正常渲染入口运行。直接 scale 调用 `svm/studio_scale.py:146–246` 保留 R5 全景、几何范围、Camera 和取景判据。R5 建轨、稳定值编辑、邻近 tick 溢出和重新开档在专项回归通过。[Studio 检查](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/svm/studio.py#L374-L424) · [仿射与 Camera](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/svm/studio_scale.py#L21-L108) · [R5 全场景](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/svm/studio_scale.py#L146-L246)
- Editor 和 Studio 仍使用同一个 `DocumentEditorSession` 实现。Studio 后续插键只用旧的 `AddKeyframeChange`，在 Session 内准备和显式接受。确认前检查原修订、候选标识和权限。独立跑过正常 open/Schema 400、两个真实 Policy 403、Revision 或候选过期 409、并发确认只提交一次、Undo/Redo、取消、渲染失败后重试、普通与锚定候选、Golden O。相对派工基线，Core Motion、Scene、SVGRenderer、ProposalAcceptor、Revision、Change Authority、Policy、Schema、research 和 CI workflow 的路径 diff 为空。[Session 准备](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/svm/editor_motion.py#L308-L371) · [接受与历史导航](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/svm/editor_motion.py#L417-L472) · [Policy 与冲突测试](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/tests/test_studio_group_keyframes_r6.py#L336-L463)
- 片段接受继续使用独立 token 和历史路径。Phase 1 受控对照实例拒绝 R6 插键，基线关键帧值仍可编辑。C R1-002 的 DRAFT、G1 与 D1 和其它并行事项遵循各自验收。[片段及 Phase 1 测试](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/tests/test_studio_group_keyframes_r6.py#L689-L732)

## 命令和结果

| 命令或记录 | 结果 |
| --- | --- |
| `python -B -m unittest -v test_studio_group_keyframes_r6 test_studio_group_authoring test_studio_group_motion_r5 test_studio test_editor_motion test_anchored_regeneration`，`PYTHONPATH=tests` | 90 项通过，62.046 秒 |
| `python -B -m unittest discover -s tests -v` | 583 项通过，480.045 秒，无跳过 |
| `node tests/studio_group_keyframes_r6_edge.cjs`，`SVM_R6_EXPECT_SHA=c77b0968c4c3ec8d892e61fa06be8a322d9f6f99`，Playwright Core 1.58.2、Edge 158.0.4370.61 和新的外部临时输出目录 | 退出 0，34 个动作、0 浏览器错误。Demo 001 和 Spec 31 四通道、预览期间和取消后的 accepted-only 下载、接受与重开通过。两个工程各 6 个固定 viewBox FINAL 样本逐字节一致。 |
| Ruff format、Ruff check、`python -B -m pyright --pythonpath <审查 Python 3.12.10>`、`node --check editor/studio/studio.js`、`git diff --check 385abe7 HEAD` | 全部通过。首次直接调用 Pyright 时，其默认解释器解析不到安装在审查 venv 的依赖。指定该解释器后为 0 error、0 warning，仓库配置无需改动。 |
| `python -B -m unittest -v research.studio-motion-reconstruction.test_armor_validation` | 7 项通过，1.108 秒 |
| [Push CI #277](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47743123266) | Win/Linux × Python 3.11/3.12 全部成功。逐格核对 `git log -1 --format=%H` 为本审查 SHA。各格 583 项全套测试及 7 项 Armor 研究测试通过。 |

Edge 机器本地原始 `report.json` 的 SHA-256 为 `27246398be18525ca3cf9b660edf0a4f6fc859581ec2c3301f3b71d737026864`。运行记录包含实际 checkout、空的 trackedChanges、冻结契约 SHA 和每个采样的 SHA-256。[Edge 复跑命令](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c77b0968c4c3ec8d892e61fa06be8a322d9f6f99/tests/studio_group_keyframes_r6.md#edge-replay)

四份实际 checkout 日志见 [Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47743123266/job/146378707201) · [Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47743123266/job/146378707488) · [Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47743123266/job/146378707516) · [Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47743123266/job/146378707641)。
