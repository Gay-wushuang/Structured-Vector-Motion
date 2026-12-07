# SVM R6 独立审查 · BLOCKED

审查日期 2026-12-06（Asia/Shanghai）。在干净隔离工作树 `agent/review-r6-group-keyframes` 上审查了 `a010c3a852b8843374c24152b79b978577741a85`，实际使用 Codex GPT-6.2 Sol / Extra High（`xhigh`）。

**P1 · 普通 Group 位移建键可以发布无法取样或重开的已接受 Document。** 在插入 tick 预览和接受均成功，但与已有 scale、origin、旋转组合后，另一个有效 tick 的矩阵平移发生溢出。当前 UI 可以下载该已接受 Document，正常重开无法保证恢复其可渲染状态。此缺陷阻止本候选签收。

## 候选绑定

| 对象 | 完整 SHA |
| --- | --- |
| 固定派工基线与本轮核对的 upstream/main | `c3f02a69ef3b9b16e10d3a1e7b843be54a0f83cc` |
| R6 冻结契约 §1–6 | `c877f0c9a28c6e357d2426cdbffc4643d14ea1bd` |
| 策划签收 | `85ed05f1544c162a32cf0193225c83662a44dc5b` |
| 实践提交 | `5eb490b332e0ab431975bcc80d6b9ed900881b85` |
| 独立测试提交 | `677c923653baec2c4bde35aa11843d7001313709` |
| 远端集成分支及本地实际 checkout | `a010c3a852b8843374c24152b79b978577741a85` |

上述文档、签收、实践和独立测试均为候选祖先。冻结契约文件与签收 SHA 的版本一致。R5 §7 继续适用。候选相对派工基线的生产改动限于 Studio Session、HTTP 分发和前端。Motion、Change Authority、Proposal、Revision、Policy、Schema、scale 界定器及工作流的路径 diff 为空。[冻结合同](../technical/group-motion-keyframe-authoring-r6.md) · [策划签收](../planning/group-motion-r6.md)

## P1 复现与修复门槛

定位均为 `a010c3a`。HTTP 接受走 [`svm/studio.py:389`](../../svm/studio.py#L389)，先校验再在请求 tick 生成投影。[同文件 368 行](../../svm/studio.py#L368)只在 Transaction 改动 `scale` Track 时调用既有全区间证明。写 `translate.x` 时跳过该证明，尽管同一组的仿射矩阵仍包含已有 scale 和 origin。[矩阵计算](../../svm/scene.py#L126) · [正常重开](../../svm/studio.py#L236) · [§5 保存导出](../technical/group-motion-keyframe-authoring-r6.md#5-scale-与保存导出) · [A6](../technical/group-motion-keyframe-authoring-r6.md#6-实施与验收交接)

### 正常 HTTP 复现

1. 在 Spec 31 `examples/023-group-transform-motion.svm.json` 的内存副本中把唯一 Group 的静态 `origin` 设为 `[2,0]`、`scale` 设为 `6e307`。只保留 `translate.x` 和 `rotation_degrees` 两条原线性 Track。保留原 Track 和 Keyframe ID。令 `translate.x` 只保留原 tick 48 键且值为 `0`，令旋转在 tick 0、24、48 分别为 `180,0,0`。
2. 普通 `open` 返回 200，原 Document 在 tick 0、24、48 均返回 200。对 `track:group-translate-x` 请求 `preview-add-group-keyframe`，`tick=24`、`value=1e308`。在同一 tick 用返回的 token 调 `accept-preview`。两个请求均为 200，head 由 `revision:d0f9d238eca380001e8e16d897a74d64dac014a6ad85ecd4a57667738b157e66` 移到 `revision:d310efb87460b816ad0dda9ecd92071a00cf56250a9a27f08ed6bb3295fdeced`。
3. 用接受响应的顶层 `document` 作为 Studio 保存内容。`GET /api/state?tick=0` 返回 400（对象组变换超出可渲染范围），正常 `open` 该 Document 也返回 400（画布范围包含无效坐标）。没有使用跳过 Schema、Policy 或评估的夹具。

**区间内变体**保留原 `translate.x` 的 tick 0 和 48，值均为 0。旋转改为 `(0,0°),(24,0°),(25,180°)`。其余相同。在 Studio Session 直接复跑，原状态 0、24、25、48 均可渲染。插入 24 同样成功，tick 25 求值后的渲染失败。可在 tick 0 重开，但重开后的 tick 25 仍失败。该变体覆盖已有两个键之间的插入，不依赖早于首键的请求是否属于产品范围。

### 可复用的最小脚本

从固定候选根目录把以下内容交给 `python -B -`。把 `interior` 改为 `True` 可复跑区间内变体。正常 HTTP 复测可将三个 action 分别发送至 `POST /api/action`，以 `GET /api/state?tick=<tick>` 验证取样。

```python
import json
from pathlib import Path

from svm.studio import Studio

interior = False
document = json.loads(
    Path("examples/023-group-transform-motion.svm.json").read_text(encoding="utf-8")
)
document["groups"][0]["transform"].update(origin=[2, 0], scale=6e307)
tracks = {track["target"]["property"]: track for track in document["animation"]["content"]}
translation = tracks["translate.x"]
rotation = tracks["rotation_degrees"]
indices = (0, 2) if interior else (2,)
translation["keyframes"] = [
    dict(translation["keyframes"][index], value=0) for index in indices
]
rotation_keys = ((0, 0), (24, 0), (25, 180)) if interior else ((0, 180), (24, 0), (48, 0))
rotation["keyframes"] = [
    dict(key, tick=tick, value=value)
    for key, (tick, value) in zip(rotation["keyframes"], rotation_keys, strict=True)
]
document["animation"]["content"] = [translation, rotation]

def action(studio, name, **fields):
    return studio.action(dict(action=name, revision=studio.head, **fields))

studio = Studio()
action(studio, "open", document=document)
bad_tick = 25 if interior else 0
assert 'data-svm-quality="FINAL"' in studio.state(bad_tick)["svg"]
preview = action(
    studio, "preview-add-group-keyframe", track=translation["id"], tick=24, value=1e308
)
accepted = action(studio, "accept-preview", tick=24, preview=preview["preview"]["id"])
print("accepted", accepted["revision"])
try:
    studio.state(bad_tick)
except ValueError as exc:
    print("accepted frame failed", bad_tick, exc)
try:
    reopened = Studio()
    action(reopened, "open", document=json.loads(json.dumps(accepted["document"])))
    reopened.state(bad_tick)
except ValueError as exc:
    print("reopen/round-trip failed", bad_tick, exc)
```

**建议修复与复测。** 对能改变组合矩阵的 R6 插入，在预览发布与接受前验证候选的受影响时域和重开起点。可复用 R5 保守界，按候选及实际受影响的组约束证据范围；允许在无法证明安全时返回 400。保持 Core 数值和插值语义。两个用例分别补普通预览拒绝与最小夹具下的接受拒绝，检查 head、DAG、Redo、Document、活动预览和已接受 FINAL 均保持。再运行正常四通道、等于插值的显式插键、最末键延伸及普通浏览器保存重开，确认正常输入仍可创作。已有 [A5 测试](../../tests/test_studio_group_keyframes_r6.py#L435)覆盖直接 scale 插键，未覆盖由其它通道改变同一组合矩阵。

## 已验证的路径

- 正常 `open` 保持公开 Schema，deny 文档返回 400。运行时夹具仅在装载时绕过 Schema，预览直接命中真实 `add_keyframe` Policy；显式接受时撤去准备候选用的临时放行，独立命中真实 403。两次拒绝均无部分写入。过期 head/候选是 409。[HTTP 权限覆盖](../../tests/test_studio_group_keyframes_r6.py#L307)
- 普通插键只含一个旧有 `AddKeyframeChange`。保持其它键、Track ID、timebase、插值与来源。插入 tick 在候选里锁定，确认 tick 仅用于取样。替换、取消、重开和历史导航后旧令牌失效；并发接受只提交一次。取消先准备 accepted 响应再清候选。求值/渲染故障后原候选可重试。[准备](../../svm/editor_motion.py#L308) · [取消和接受](../../svm/editor_motion.py#L406) · [生命周期用例](../../tests/test_studio_group_keyframes_r6.py#L334)
- 直接 scale 插键仍走 R5 的预览和接受两道检查。同一测试覆盖插入 tick 合法而邻近 tick 超域的负例。[scale 专项](../../tests/test_studio_group_keyframes_r6.py#L435)
- 真实 Edge 回放两份 fixture，34 个已记录动作，0 浏览器错误。四通道、预览期间与取消后的 accepted-only 保存/导出、显式接受、两份下载重开均通过；Demo 001 和 Spec 31 各在 6 个固定 tick 对比 FINAL SVG。两份原始报告记录了每个采样的 SHA-256。[浏览器复跑命令](../../tests/studio_group_keyframes_r6.md#edge-replay)
- 已验证 R5 原子建轨、正常锚定接受、独立片段 token、Phase 1 拒绝 R6 插入同时保留原值编辑、旧 Editor 和 Golden O。#10 与 #15 已入库，#12 的 Unicode 测试修复在派工基线。#9 provenance 打开缺口、#14 治理文档、#16 Mask → Geometry 验收独立跟踪。C R1-002 保持 DRAFT，Phase 1 D1 与 C G1 各自验收。[既有兼容测试](../../tests/test_studio_group_keyframes_r6.py#L490) · [并行范围](../planning/group-motion-r6.md#4-并行任务与后续顺序)

## 命令与结果

运行位置为独立工作树根目录，Windows / Python 3.12.10。

| 命令或证据 | 结果 |
| --- | --- |
| `python -B -m unittest -v test_studio_group_keyframes_r6 test_studio_group_motion_r5 test_studio test_editor_motion test_anchored_regeneration`，`PYTHONPATH=tests` | 62 项通过，55.278 秒 |
| `node tests/studio_group_keyframes_r6_edge.cjs`，`SVM_R6_EXPECT_SHA=a010c3a852b8843374c24152b79b978577741a85`，Playwright Core 1.58.2 和新的外部临时目录 | 退出 0。每份 fixture 的 6 个 FINAL 样本重开前后逐字节相同 |
| `python -m ruff format --check --no-cache .`、`python -m ruff check --no-cache .`、`python -m pyright --pythonpath <Python 3.12.10>`、`node --check editor/studio/studio.js`、`git diff --check c3f02a6 HEAD` | 均通过 |
| `python -B -m unittest discover -s tests -v` | 572 项通过，588.255 秒，无跳过 |
| 远端 push [CI #264](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47655985192) | 四格成功。逐格核对 checkout 均为完整候选 SHA `a010c3a852b8843374c24152b79b978577741a85`，各通过 572 项全量测试和 7 项 Armor 测试。此运行由 push 触发。 |

2026-12-07 核验了 [Ubuntu 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47655985192/job/146102361254)、[Ubuntu 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47655985192/job/146102361271)、[Windows 3.11](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47655985192/job/146102361252)、[Windows 3.12](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/47655985192/job/146102361049) 四份作业日志。直接复跑本报告的两个脚本变体，原候选仍接受两次插入。第一组的 tick 0 与普通重开失败，区间内变体的 tick 25 在重开前后均无法渲染。远端 R6 集成分支仍指向本报告所审 SHA，结论保持 **BLOCKED**。

修复后以新的完整集成 SHA 重新复测阻断用例，并重新绑定契约、独立测试、浏览器与 Actions 实际 checkout。
