# SVM R6 第二候选独立复审 · BLOCKED

2026-12-07，Asia/Shanghai。Codex `gpt-6.2-sol` / Extra High（`xhigh`）。审查在干净的独立 detached worktree 完成，只在审查分支追加本页。

**两组旧阻断均已关闭于 `385abe7`。新的阻断是普通 Group 的静态 Path 兼容性回归。** 含一条静态三角形路径的 Group 可以正常打开和取样，但在已有位移轨上插入 `0.25` 会被拒绝。相同请求与文件在首个 R6 候选可接受并重开。新约束超出了冻结契约对非 scale 轨道声明的输入范围。

## 候选绑定

| 对象 | SHA |
| --- | --- |
| 本轮实际 checkout / 远端集成分支 | `385abe7f4a3f0096c4de8394f13c0be953182094` |
| 派工基线 | `c3f02a69ef3b9b16e10d3a1e7b843be54a0f83cc` |
| 冻结契约 §1–6 | `c877f0c9a28c6e357d2426cdbffc4643d14ea1bd` |
| 实践修复 | `d88f5c32e83792b08c0234c76d9e076ddd9506ba` |
| 新增独立测试 | `4b2cd1d9d5dbc19af7a03d17f384180b291c0888` |
| 首个候选 / 旧 BLOCKED 报告版本 | `a010c3a852b8843374c24152b79b978577741a85` / `582daa214fa166dd2f4930d95d489ec0a67a6dd5` |

已核对契约、实践修复、测试和首个候选均为新候选祖先，且冻结契约内容无差异。R5 §7 继续适用。相对派工基线，Core Motion、Proposal、Revision、Change Authority、Policy、Schema 和 CI workflow 没有路径变动。[旧报告](r6-005-group-keyframes.md) · [冻结契约](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c877f0c9a28c6e357d2426cdbffc4643d14ea1bd/docs/technical/group-motion-keyframe-authoring-r6.md)

## P1 · 静态 Path 成员使非 scale 插键回归

**定位**。在 `385abe7` 的 `svm/studio.py:395–409`，非 scale 的后续关键帧必须通过新接入的目标 Group 全区间证明。`svm/studio_scale.py:55–87` 不识别 `path_data`，即使几何始终静态且坐标有界也抛出证据不足。`svm/renderers/svg.py:117` 仍支持这种静态路径。冻结契约 §1、§2 以已接受的数值 Track、Group 和四种属性识别目标，没有为普通位移和旋转新增图元类型限制。§5 的保守拒绝描述 scale 证据不足。[入口](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/studio.py#L395-L409) · [范围界定器](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/studio_scale.py#L55-L87) · [冻结的 Track 条件](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/c877f0c9a28c6e357d2426cdbffc4643d14ea1bd/docs/technical/group-motion-keyframe-authoring-r6.md#L10-L43)

**实测**。用 Spec 31 的内存副本，把目标 Group 已有的 `op:block-a` 换成静态 `CreatePath`，原 slot、Entity、Group、动画和其它构造保持。路径 `M 0 0 L 1 0 L 1 1 Z`，规范 bounds 为 `[0,0,1,1]`。正常 HTTP `open` 和 tick 0、12、24、25、48 均为 200。向 `track:group-translate-x` 在 tick 12 插入 `0.25` 时，`385abe7` 返回 400（几何类型 `path_data`），已接受状态保持。相同公开请求在 `a010c3a` 预览 200，在 tick 18 接受 200，正常重开 200。仅把这个 Path 作为**未加入目标 Group**的额外渲染对象插入，`385abe7` 的预览、接受和重开均为 200。可定位拒绝来自目标成员的范围证明。

从候选根目录运行以下最小夹具。HTTP 复验时把各 action 发送给正常的 `POST /api/action`，观察 400 和响应中的错误文本。脚本本身从同一个正常 Studio action 入口复现异常。

```python
import json
from pathlib import Path

from svm.studio import Studio

document = json.loads(
    Path("examples/023-group-transform-motion.svm.json").read_text(encoding="utf-8")
)
operation = next(
    op for op in document["construction"]["operations"] if op["id"] == "op:block-a"
)
operation.update(
    type="CreatePath",
    parameters={"d": "M 0 0 L 1 0 L 1 1 Z", "bounds": [0, 0, 1, 1]},
)
studio = Studio()

def action(name, **fields):
    return studio.action(dict(action=name, revision=studio.head, **fields))

opened = action("open", document=document)
assert "FINAL" in studio.state(12)["svg"]
try:
    pending = action(
        "preview-add-group-keyframe", track="track:group-translate-x", tick=12, value=0.25
    )
except ValueError as exc:
    print(type(exc).__name__, exc)
    assert studio.head == opened["revision"]
else:
    accepted = action("accept-preview", preview=pending["preview"]["id"], tick=18)
    reopened = action("open", document=accepted["document"])
    assert accepted["document"] == reopened["document"]
    print("preview, accept, reopen OK")
```

**关闭条件**。恢复普通静态路径以及下表的动画 Transform 和 Clip 用例。非 scale 插键需要证明实际变更的 Group 仿射系数和 Camera 组合在全时域内有限，并精确复验普通开档的 tick 0 取景及 FINAL 渲染。直接 scale 保留 R5 的全场景、全区间要求。复测应覆盖正常 HTTP 预览、接受、重开与固定 tick FINAL 比对，以及两组极端反例在预览与接受端的原子拒绝。

## 同类常规几何对照

基于同一个 Spec 31 工作副本，仅替换 `entity:block-a` 的构造或加一条矩形自身的 `x` 轨。每组都先正常打开并渲染 tick 0、6、12、18、25、48、60，再在 `track:group-translate-x` 的 tick 12 插入 `0.25`，在 tick 18 接受后重开。路径未参与插入的目标和参数变化。相同脚本在两套源树运行，成功用例在固定 viewBox 上逐字节比较七个 FINAL 样本。

| 目标组成员 | `a010c3a` | `385abe7` |
| --- | --- | --- |
| 原矩形/椭圆、静态 Transform、静态 Clip | 通过 | 通过 |
| 三角形 CreatePath、静态 cubic CreatePath、Transform 包裹 CreatePath | 通过 | 拒绝，几何类型 `path_data` |
| ConvertToPath 包裹矩形、静态 PathToPolygon | 通过 | 通过 |
| 直接绑定动画矩形 | 通过 | 通过 |
| Transform 包裹动画矩形、Clip 包裹动画矩形 | 通过 | 拒绝，构造动画带有下游操作 |

其中 cubic 路径为 `M 0 0 C 0 1 1 1 1 0 Z`，bounds 为 `[0,0,1,0.75]`。Transform 使用矩阵 `[1,0,0,1,0.1,0.2]`。动画矩形为 Spec 31 原 `op:block-a`，附加合法线性 Track 将矩形 `x` 从 tick 0 的 `-0.5` 改到 tick 48 的 `-0.3`。Clip 的遮罩为静态矩形 `{x:-0.45,y:-0.2,width:0.2,height:0.3}`，原矩形仍作 content。Transform 和 Clip 的输出绑定到 `entity:block-a`。11 组原候选均完成预览、接受和重开。新候选有 5 组拒绝，均在预览时保持原 head。

因此同类兼容门槛还应包含**目标组内有界的动画上游经 Transform/Clip 传递**。当前检查见 `svm/studio_scale.py:167–172`，只要目标成员依赖闭包中存在动画上游与下游操作便拒绝。修复静态 Path 只能关闭其中一类拒绝。目标组合变换检查应接纳这些可正常取样的成员构造，组外的无关动画构造也应继续通过。[下游短路判定](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/studio_scale.py#L167-L172)

## 下一候选的数值边界

普通开档在 tick 0 取得场景、计算起始取景并渲染 FINAL。开档后，固定取景取样使用已有的 viewBox。SVG 渲染器以嵌套元素分别输出 Camera、Group 和成员已有的变换。新增 Group 键不会改变成员的构造输入。固定取景下的 Group 校验据此可从成员构造类型中独立出来。直接 scale 仍以 R5 证明覆盖成员几何。[普通开档](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/studio.py#L246-L263) · [固定取景](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/studio.py#L286-L325) · [SVG 嵌套矩阵](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/renderers/svg.py#L108-L130)

复验应覆盖运行时的浮点运算顺序与规范化。Group 平移分量先把位移和原点相加，再按顺序减去两个乘积。即使按实数算出的最终系数有限，中间运算也可能溢出。Camera 及其与 Group 的组合也需要检查实际乘加和规范化结果。截至此报告，没有复现超出上述边界的新增普通开档或固定取景失败。新实现仍需按其确切候选 SHA 独立复测。[实际矩阵运算](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/scene.py#L106-L148)

## 已复验的修复

- 直接用旧报告的两组原参数在正常 HTTP 复跑。早于首键的变体在启动取景检查即 400，区间内变体在目标组全区间检查 400。两次都保留 head、Document、DAG、Redo、已接受 Runtime 和原 pending。通过 Session 测试缝暂存原 Proposal，单独走 HTTP 接受，两次均为 400，活动候选仍有效。取消后可重开原工程。直接 scale 插键继续走 R5 的全景范围证明。[重开及范围检查](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/studio.py#L374-L424) · [独立两边界测试](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/tests/test_studio_group_keyframes_r6.py#L493-L544)
- 非 scale 的范围证明沿目标组的渲染成员和绑定递归收集构造依赖，包含 Camera。启动渲染仍走整份工程的正常开档取景。目标组之外的静态 Path 探针通过，独立回归中的无关动画上游与 Transform 也通过。既有 R5 scale 全景保守限制仍适用。[依赖收集](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/svm/studio_scale.py#L109-L167) · [无关动画回归](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/tests/test_studio_group_authoring.py#L728)
- 独立复跑覆盖四通道、正常 open 400、运行时真实 Policy 403、同 head 的候选替换并发、接受/取消/Undo/Redo 原子性、锚定、Phase 1 和片段。Phase 1 仍拒绝 R6 插入并保留既有值编辑范围。普通和锚定候选、Golden O 与旧 Editor 回归通过。C R1-002 与 Phase 1 维持独立验收范围。
- 在干净的 `385abe7` 上独立运行 Playwright Core 1.58.2 / Edge 158.0.4370.61。记录 34 个动作，0 浏览器错误。Demo 001 和 Spec 31 的四通道流程、预览期间和取消后的 accepted-only 下载、显式接受及新开档均通过。每个工程取 6 个固定 tick，重开前后 FINAL SVG 逐字节一致。[浏览器复跑入口](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/385abe7f4a3f0096c4de8394f13c0be953182094/tests/studio_group_keyframes_r6_edge.cjs)

## 命令与结果

Windows / Python 3.12.10，工作树 HEAD 为 `385abe7f4a3f0096c4de8394f13c0be953182094`。

| 命令 | 结果 |
| --- | --- |
| `python -B -m unittest -v test_studio_group_keyframes_r6 test_studio_group_authoring test_studio_group_motion_r5 test_studio test_editor_motion test_anchored_regeneration`，`PYTHONPATH=tests` | 83 项通过，53.984 秒 |
| `node tests/studio_group_keyframes_r6_edge.cjs`，`SVM_R6_EXPECT_SHA=385abe7f4a3f0096c4de8394f13c0be953182094`，独立外部临时输出目录 | 退出 0，2 个工程及 12 个重开 FINAL 样本通过 |
| Ruff format、Ruff check、Pyright、`node --check editor/studio/studio.js`、`git diff --check a010c3a HEAD` | 均通过 |
| `python -B -m unittest discover -s tests -v` | 576 项通过，505.354 秒，无跳过 |
| [Push CI #270](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47741734365) | 四格成功。四份日志的实际 git checkout 均为审查 SHA，每格 576 项全套测试及 7 项 Armor 研究测试通过 |

当前候选应保留为新的兼容性回归证据。修复后对新完整 SHA 复跑静态 Path 正例和两个极端负例，并重新绑定 CI 实际 checkout 与浏览器记录。
