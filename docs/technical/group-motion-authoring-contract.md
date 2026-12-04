# Group Motion Authoring Command Contract

| 项目 | 内容 |
| --- | --- |
| 版本 | `group-motion-authoring@0.1` |
| 状态 | **历史草案**。R1 实施与验收以[冻结命令契约](group-motion-authoring-r1-frozen.md)为准。 |
| 基线 | `main` = `a5ee60e70d05a49c7433114eb0d33986cbac6280` |
| 适用范围 | Studio 创建与编辑 Group Transform Track 的命令契约（HTTP `/api/action`）。 |
| 上游规格 | [spec/31-group-transform-motion.md](../../spec/31-group-transform-motion.md)、[spec/32-easing-interpolation.md](../../spec/32-easing-interpolation.md)。 |
| 约束 | 本契约只定义接口与语义，不得修改 Core、Studio 或测试代码。 |

## 1. 目标与边界

本契约定义 Studio 创建 Group Transform Track 及其关键帧的完整命令接口。它复用
Core 已登记的闭世界 Change 原语，不新增任何 Change 类型、Operation、easing 曲线或
可动画通道。契约仅覆盖：

- 创建一条 Group Transform Track，并在**同一个 Transaction** 中写入初始 Keyframe。
- 追加 Keyframe、修改已有 Keyframe 值、拒绝非法参数、拒绝过期 Revision。
- 预览与接受流程，保证预览不污染正式 Document。
- 通道取值约束与 easing 约束。

不覆盖：`origin` 动画、成员局部 Track 合成、路径形变、帧差、光流、Camera 或 Style
Track。`origin` 是静态量，永远不可建立动画轨道。

## 2. 核心 Change 映射

Studio 命令必须映射到以下已登记 Change 原语，且只能通过这些原语跨越接受边界。
`ProposalAcceptor` 通过 `change_authority()` 校验每个 Change 已注册，未注册类型会被
拒绝。

### 2.1 `CreateGroupTransformTrackChange`

```python
CreateGroupTransformTrackChange(
    track_id: str,          # 必须以 "track:" 开头
    group_id: str,          # 已存在且带 transform 字典的 Group
    property_name: str,     # translate.x | translate.y | rotation_degrees | scale
    ticks_per_second: int,  # 正整数（布尔视为非法），整体 1..1_000_000_000
    interpolation: str = "linear",  # linear | ease-in-out
)
```

写入的 Track 结构：

```json
{
  "id": "<track_id>",
  "target": {"group": "<group_id>", "property": "<property_name>"},
  "value_type": "number",
  "interpolation": "<interpolation>",
  "keyframes": []
}
```

语义版本副作用：

- `interpolation == "linear"` 且当前不是更高语义版本时，`animation.semantics_version`
  提升为 `svm-motion@0.3`（`GROUP_MOTION_SEMANTICS_IDENTITY`）。
- `interpolation == "ease-in-out"` 时提升为 `svm-motion@0.4`
  （`EASING_MOTION_SEMANTICS_IDENTITY`）。
- `animation.timebase` 被写为 `{"ticks_per_second": <ticks_per_second>}`。

Change Authority intent：`("create_group_transform_track", group_id, property_name)`。

### 2.2 `AddKeyframeChange`

```python
AddKeyframeChange(
    track_id: str,      # 已存在（或本 Transaction 内新建）的 Track
    keyframe_id: str,   # 必须以 "keyframe:" 开头
    tick: int,          # 非负整数（布尔视为非法）
    value: Any,         # 有限数值；scale 必须为正
)
```

Change Authority intent：`("add_keyframe", track_id, keyframe_id)`。

### 2.3 `SetKeyframeValueChange`

```python
SetKeyframeValueChange(
    track_id: str,      # 已存在 Track
    keyframe_id: str,   # 已存在 Keyframe
    value: Any,         # 有限数值；scale 必须为正
)
```

Change Authority intent：`("set_keyframe_value", track_id, keyframe_id)`。该 Change 仅
改变规范值，不改变 Track 或 Keyframe 身份。

## 3. A · 创建轨道

创建命令必须产生一个 `Transaction`，其中**恰好包含一个
`CreateGroupTransformTrackChange` 和一个 `AddKeyframeChange`**。二者必须在同一
Transaction 内原子提交；任何一项失败，整个 Transaction 回滚，不产生新 Revision。

### 3.1 请求

```json
{
  "revision": "revision:<head>",
  "tick": 0,
  "action": "create-group-transform-track",
  "group": "group:<64-hex>",
  "property": "translate.x",
  "track": "track:group-x",
  "keyframe": "keyframe:group-x:0000",
  "ticks_per_second": 24,
  "interpolation": "linear",
  "value": 40
}
```

字段语义：

| 字段 | 必需 | 含义与约束 |
| --- | --- | --- |
| `revision` | 是 | 必须等于当前 head；否则 `ProposalConflictError`。 |
| `action` | 是 | 固定为 `create-group-transform-track`。 |
| `group` | 是 | 已存在且 `transform` 为字典的 Group ID。 |
| `property` | 是 | `translate.x` / `translate.y` / `rotation_degrees` / `scale`。 |
| `track` | 是 | `track:` 前缀的稳定 ID，文档内唯一。 |
| `keyframe` | 是 | 初始 Keyframe ID，`keyframe:` 前缀，稳定且唯一。 |
| `ticks_per_second` | 是 | 正整数；与文档已有 timebase 冲突时拒绝。 |
| `interpolation` | 否 | `linear`（默认）或 `ease-in-out`。 |
| `value` | 否 | 初始 Keyframe 值；省略时取当前静态 transform 属性值。 |

### 3.2 初始值来源

初始 Keyframe 值按以下优先级确定：

1. 请求显式给出 `value`，经 `canonical_track_value` 规范化为有限数值。
2. 省略 `value` 时，读取该 Group 当前静态 `transform` 对应属性值：
   - `translate.x` → `transform.translate[0]`
   - `translate.y` → `transform.translate[1]`
   - `rotation_degrees` → `transform.rotation_degrees`
   - `scale` → `transform.scale`

初始值也必须满足 §6 通道约束；例如 `scale` 的静态值为 `0` 或负时，创建即失败。

### 3.3 生成的 Transaction

```python
Transaction(
    "transaction:studio:create-group-transform-track:<digest>",
    (
        CreateGroupTransformTrackChange(
            "track:group-x", "group:<64-hex>", "translate.x", 24, "linear"
        ),
        AddKeyframeChange("track:group-x", "keyframe:group-x:0000", 0, 40),
    ),
    "Studio create group transform track",
)
```

### 3.4 响应（接受后）

响应复用 Studio 的 `state` 结构；关键字段摘录：

```json
{
  "svg": "<frame svg>",
  "tick": 0,
  "revision": "revision:<new head>",
  "undo": true,
  "redo": false,
  "document": { "animation": { "content": [ { "id": "track:group-x", "target": { "group": "group:<64-hex>", "property": "translate.x" }, "value_type": "number", "interpolation": "linear", "keyframes": [ { "id": "keyframe:group-x:0000", "tick": 0, "value": 40 } ] } ] } }
}
```

## 4. B · 后续 Keyframe

轨道创建后，通过追加或修改 Keyframe 继续编辑。

### 4.1 追加关键帧

```json
{
  "revision": "revision:<head>",
  "tick": 24,
  "action": "add-group-keyframe",
  "track": "track:group-x",
  "keyframe": "keyframe:group-x:0024",
  "value": 88
}
```

生成 `Transaction` 只含一个 `AddKeyframeChange(track_id, keyframe_id, tick, value)`。

### 4.2 修改已有关键帧值

```json
{
  "revision": "revision:<head>",
  "tick": 24,
  "action": "set-group-keyframe",
  "track": "track:group-x",
  "keyframe": "keyframe:group-x:0024",
  "value": 90
}
```

生成 `Transaction` 只含一个 `SetKeyframeValueChange(track_id, keyframe_id, value)`。

### 4.3 冲突与拒绝语义

| 情形 | 行为 |
| --- | --- |
| 相同 `tick` 已存在 Keyframe（追加时） | `DocumentError`：`Track <id> already has a Keyframe at <tick>`；Transaction 整体失败。 |
| 相同 `keyframe_id` 已存在 | `DocumentError`：`Keyframe already exists: <id>`。 |
| 修改不存在的 Keyframe | `DocumentError`：`Cannot edit missing Keyframe <id>`。 |
| `tick` 非非负整数或为布尔 | `DocumentError`：`AddKeyframeChange requires a non-negative integer tick`。 |
| 值非有限数值 | `DocumentError`：`Motion number must be finite`。 |
| `scale` 值非正 | `DocumentError`：`... requires positive scale`。 |
| `revision` 不等于当前 head（旧 Revision） | `ProposalConflictError`：`工程已有更新，请刷新后重试`。 |

修改值不改变 Track/Keyframe ID，也不改变 `interpolation` 或 `value_type`。

## 5. C · 预览与接受

预览是只读的候选渲染，绝不写入正式 Document。接受是唯一的落库入口。

### 5.1 预览

```json
{
  "revision": "revision:<head>",
  "tick": 24,
  "action": "preview-group-keyframe",
  "track": "track:group-x",
  "keyframe": "keyframe:group-x:0024",
  "value": 90
}
```

流程：

1. 以当前 `head` 作为 base Revision，构造一个 `Proposal`，其 `base_revision_id`
   绑定为 `self.head`，`proposal_id` 为 `proposal:studio-preview:<digest>`。
2. 调用 `ProposalAcceptor.validate_anchored`（或 `validate`）在副本上求值，渲染候选
   SVG；**不调用 `accept`，因此不 commit**。
3. 把 `(contract, proposal)` 存入 `pending`，返回的 state 携带 `preview.id`。

### 5.2 接受

```json
{
  "revision": "revision:<head>",
  "tick": 24,
  "action": "accept-preview",
  "preview": "proposal:studio-preview:<digest>"
}
```

接受必须同时满足：

1. 存在待确认的 `pending`（否则 `ValueError`：`没有待确认的修改`）。
2. 请求携带的 `preview` 与 `pending.proposal.proposal_id` 完全一致，否则
   `ProposalConflictError`（`待确认的修改已有更新`）。
3. base Revision 仍等于当前 head，否则 `ProposalConflictError`。

满足后调用 `accept_anchored` / `accept`，提交为新的 child Revision，清空 `pending`
与 redo。**只有显式确认的候选才会被接受。**

### 5.3 取消预览

```json
{ "revision": "revision:<head>", "tick": 24, "action": "clear-preview" }
```

清空 `pending` 与 `pending_segment`，无副作用；正式 Document 与 head 均不变。

### 5.4 不变量

- 预览期间 `store.get_document(head)` 始终返回未修改的正式 Document。
- 预览候选只在 `validate` 返回的副本上求值。
- 取消或过期后，pending 被丢弃，不产生任何 Revision。

## 6. D · 通道约束

| 通道 | 取值约束 | 非法值行为 |
| --- | --- | --- |
| `translate.x` | 有限数值（非布尔、非 NaN/Inf） | `DocumentError`：`Motion number must be finite` |
| `translate.y` | 有限数值 | 同上 |
| `rotation_degrees` | 有限数值 | 同上 |
| `scale` | 正数（`> 0`） | `DocumentError`：`... requires positive scale` |
| `origin` | 静态，**不可**建立动画轨道 | `DocumentError`：`Unsupported Group Transform Track property` |

`origin` 不出现在 `GROUP_TRANSFORM_TRACK_PROPERTIES`（仅
`translate.x`、`translate.y`、`rotation_degrees`、`scale`）。任何对 `origin` 或其分量
建轨道的请求都会被拒绝，且不能通过 `SetGroupTransformChange` 绕过以建立动画。

## 7. E · Easing

| 曲线 | 说明 |
| --- | --- |
| `linear` | 默认。分段线性插值。 |
| `ease-in-out` | 唯一新增平滑曲线，`e(u) = 3u² − 2u³`（smoothstep），单调、端点保持不变。 |

- `SUPPORTED_INTERPOLATIONS = {"linear", "ease-in-out"}`，显式未知值非法。
- 不得新增其它曲线、Bezier 控制柄、每 Keyframe 切线、spring 物理。
- 省略 `interpolation` 时按 `linear` 解释，且省略态作为 authored 状态保留，不被改写。
- 正端点之间的 `scale` 在两条曲线下都保持为正。

## 8. 错误语义

| 错误 | 触发条件 |
| --- | --- |
| `DocumentError: CreateGroupTransformTrackChange requires a track: ID` | `track` 非字符串或非 `track:` 前缀 |
| `DocumentError: ... requires a positive integer timebase` | `ticks_per_second` 非正整数或为布尔 |
| `DocumentError: ... uses unsupported interpolation` | `interpolation` 不在 `{linear, ease-in-out}` |
| `DocumentError: Unsupported Group Transform Track property` | `property` 不在四个合法通道（含对 `origin` 的尝试） |
| `DocumentError: Cannot animate missing Group <id>` | `group` 不存在 |
| `DocumentError: Group Transform Track requires an existing static transform` | `group.transform` 非字典 |
| `DocumentError: Animation Track already exists: <id>` | `track` ID 重复 |
| `DocumentError: Animation Track already targets <group>.<property>` | 目标通道已被其它 Track 占用 |
| `DocumentError: ... timebase conflicts with Document` | `ticks_per_second` 与文档既有 timebase 不一致 |
| `DocumentError: Cannot add Keyframe to missing Track <id>` | `add-group-keyframe` 的 Track 不存在 |
| `DocumentError: Track <id> already has a Keyframe at <tick>` | 追加时 `tick` 已存在 |
| `DocumentError: Keyframe already exists: <id>` | `keyframe_id` 已存在 |
| `DocumentError: Cannot edit missing Keyframe <id>` | 修改不存在的 Keyframe |
| `DocumentError: Motion number must be finite` | 值非有限数值 |
| `DocumentError: ... requires positive scale` | `scale` 值非正 |
| `ProposalConflictError` | `revision` 不等于 head，或 `preview` 不匹配 pending |

所有 `DocumentError` 均在 `Transaction.apply` 的 `validate_document` 阶段抛出，导致
Transaction 原子回滚，不产生 Revision。

## 9. 状态转换

```text
[无轨道] --create-group-transform-track(原子: 建轨+初始帧)--> [有轨道+初始帧]
[有轨道+初始帧] --add-group-keyframe--> [有轨道+多个关键帧]
[有轨道+多个关键帧] --set-group-keyframe--> [有轨道+改值]
[有轨道+改值] --accept-preview--> 新 head Revision
```

预览与接受：

```text
pending = none
  --preview-group-keyframe--> pending = (contract, proposal)   # 只读，不 commit
  --clear-preview-->          pending = none                   # 无副作用
  --accept-preview(proposal 匹配)--> commit 新 Revision; pending = none
  --accept-preview(不匹配/过期)--> ProposalConflictError; pending 保留或丢弃
```

Revision 关系：每次接受的 Transaction 都是当前 head 的 child；旧 Revision 保持可
`checkout`，未被覆盖。

## 10. 验收表

| 编号 | 验收项 | 通过判据 |
| --- | --- | --- |
| A1 | 创建轨道与初始 Keyframe 同 Transaction | 一次 commit 同时出现 Track 与首个 Keyframe；任一失败即整体回滚 |
| A2 | 使用 `CreateGroupTransformTrackChange` + `AddKeyframeChange` | 不接受其它 Change 或未登记类型 |
| A3 | 明确 Group ID / Property / Track ID / ticks_per_second / interpolation / 初始值来源 / 初始 Keyframe ID | 请求与响应字段完整且校验 |
| B1 | 追加关键帧 | 合法 `add-group-keyframe` 产生新 Keyframe |
| B2 | 相同 tick 冲突 | 追加同 tick 被 `DocumentError` 拒绝 |
| B3 | 修改已有值 | `set-group-keyframe` 只改值不改 ID |
| B4 | 非法参数拒绝 | 非有限数值、非正 scale、非法 tick/interpolation 均被拒绝 |
| B5 | 旧 Revision 冲突 | `revision != head` 触发 `ProposalConflictError` |
| C1 | 预览不改正式 Document | 预览期间 `get_document(head)` 不变 |
| C2 | 绑定 base Revision 与 proposal ID | Proposal 携带 base 与 proposal_id |
| C3 | 取消预览无副作用 | `clear-preview` 后 head 与 Document 不变 |
| C4 | 仅接受明确确认候选 | 无 `pending` 或 `preview` 不匹配时拒绝接受 |
| C5 | 防过期请求 | 过期 base 触发 `ProposalConflictError` |
| D1 | translate.x/y、rotation_degrees 有限数值 | 非有限值拒绝 |
| D2 | scale 正数 | 非正 scale 拒绝 |
| D3 | origin 静态 | 对 origin 建轨道被拒绝 |
| E1 | 仅 linear 与 ease-in-out | 未知曲线拒绝 |
| E2 | 不新增曲线 | 不接受除二者外任何插值 |

## 11. 历史交付与门禁

原提案以策划线签收草案 SHA 作为开始实施的前提，并以该版验收表安排检查。这是当时
的门禁记录。R1 实施与验收现以[冻结命令契约](group-motion-authoring-r1-frozen.md)
为准。本文保留原提案中的请求和验收表。PR #10 已合并至 `main`（`12a0737`）；
后续关键帧接口仍属草案，须重新固定基线并由策划另行签收。

Core 的确定性、闭世界 Change 边界与实体身份不变量继续按
[AGENTS.md](../../AGENTS.md) 执行。
