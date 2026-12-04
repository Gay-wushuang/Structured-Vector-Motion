# R4-001 · Group Motion Authoring R1 冻结命令契约

| 项目 | 记录 |
| --- | --- |
| 契约 | `group-motion-authoring@0.1` · R1 |
| 状态 | **FROZEN · 策划线技术签收**，供实践线与 CI 按同一提交实施和验收 |
| 审批范围 | 用户在 R4-001 已批准的首期四通道建轨，范围止于初始 Keyframe、预览、显式接受和既有历史交互 |
| 固定基线 | `a5ee60e70d05a49c7433114eb0d33986cbac6280` |
| 决策来源 | [R4 策划稿](../planning/group-motion-authoring-r1.md) `7d2ea3636d44bc2546f818050b06c1594e26b9db`，对照文档线草案 `4690e01f3c1691df79953244b92da8c73621d38f` 的 `docs/technical/group-motion-authoring-contract.md` |
| 权限 | 文档草案将实施门禁交给策划线签收。本记录是策划线对接口的技术批准，项目的 PR 审查、CI 和集成审批分别记录。 |

## 1. 决议

R1 的实际命令为 **`preview-create-group-track` → `accept-preview`**，取消沿用 `clear-preview`。Studio 作为产品入口，委托现有 `DocumentEditorSession`，每个打开的项目使用该实现持有一份 Store、导航状态和候选。严禁另建 Session 或绕开 `ProposalAcceptor`。已登记的 Core Change、Spec 31/32、Motion 语义和格式冻结。

草案的 `create-group-transform-track` 一步直接接受方案及客户端分配的 `track`、`keyframe`、`ticks_per_second` 不进入 R1 API。服务器持有候选、从当前文档确定 timebase 并分配 ID。草案的后加帧和改值命令是后续设计，R1 延续当前已有改值行为。本契约对首期命令取代草案约定。

## 2. 建轨预览

`POST /api/action` 使用 Studio 现有的 loopback Handler、请求校验和会话锁。

```json
{
  "action": "preview-create-group-track",
  "revision": "revision:<current-head>",
  "tick": 24,
  "group_id": "group:<existing-id>",
  "property": "translate.x",
  "value": 0.25,
  "interpolation": "ease-in-out"
}
```

| 字段 | 合同 |
| --- | --- |
| `revision` | 必填，已接受的完整 Revision ID，必须等于当前 head。 |
| `tick` | 可选，默认 0。Studio 的整数取样位置，范围 0–1,000,000，拒绝布尔值。首帧始终写入 **tick 0**，与取样位置独立。 |
| `group_id` | 必填，已接受 Document 上存在且已有静态 `transform` 的 Group ID。 |
| `property` | 必填，`translate.x`、`translate.y`、`rotation_degrees`、`scale` 之一。该 `(group_id, property)` 尚无 Track。 |
| `value` | 可选。显式值须为有限 JSON 数字，拒绝布尔、null、字符串和非有限值。省略时读取已接受 Group 的静态分量。平移来自 `transform.translate.x/y`，旋转和 scale 来自同名字段。Scale 严格大于 0。 |
| `interpolation` | 可选，默认 `linear`。另一合法值为 `ease-in-out`。新 Track 记录选定插值。已有 Track 的记录、兼容性及动画版本升级按 Core 规则处理。 |

timebase 采用已接受 Document 里现有的有效 timebase，即使暂时没有 Track。缺省时用 24 ticks/s。客户端试图提交 Track ID、Keyframe ID、初始 tick 或 timebase 覆盖值时返回 400。受控视频对照模式使用既有有限编辑权限，创建请求返回 400。

Session 在锁内读取基线，生成 `track:` 与 `keyframe:` ID，构建**一个普通 Proposal**。它的 Transaction 严格按下列顺序包含两个 Change。

```text
CreateGroupTransformTrackChange(track_id, group_id, property, timebase, interpolation)
AddKeyframeChange(track_id, keyframe_id, 0, initial_value)
```

两个 Change 各自通过既有 Policy 和 Change Authority。沿用 Studio 的编辑 actor，并用 `ProposalAcceptor.validate()` 验证整份候选，然后独立渲染。候选预览通过后再发布 pending。普通建轨候选采用独立 Runtime，避免复用旧结构的 Frame 条目。Track、Keyframe 与事务身份按规范化的编辑意图生成。取样 tick 和短期预览标识只属于会话交互，禁止进入持久身份或内容哈希。

## 3. 状态及响应

预览和普通取样复用 Studio 的 state 响应。下面是稳定的字段摘录。未展示的现有字段保持兼容。

```json
{
  "revision": "revision:<current-head>",
  "tick": 24,
  "document": {},
  "svg": "<accepted-frame-svg>",
  "undo": false,
  "redo": false,
  "groupTrackTargets": {
    "group:<existing-id>": {
      "translate.x": {"track": null, "value": 0}
    }
  },
  "preview": {
    "id": "<current-preview-id>",
    "kind": "group-track-create",
    "svg": "<candidate-frame-svg>",
    "group_id": "group:<existing-id>",
    "property": "translate.x",
    "track": "track:<new-id>",
    "keyframe": "keyframe:<new-id>",
    "value": 0.25,
    "interpolation": "ease-in-out"
  }
}
```

- 顶层 `document`、`svg`、`revision`、`undo` 和 `redo` 始终描述已接受状态。候选只出现在 `preview`，没有有效候选时是 `null`。播放头可重采样候选，保持同一个 `preview.id`。用静态基值建首帧时，候选 SVG 可以和基线相同。
- `groupTrackTargets` 从已接受快照投影。每个可编辑的现有静态 Group 按四通道报告 `{track, value}`，`track` 为已有 ID 或 `null`，`value` 为静态基值。前端只对 `track: null` 提供创建入口。对照模式返回空映射，已有轨道照常列出。
- `preview.id` 对每次成功签发的普通候选唯一，在重开同一快照、重新预览同一编辑时也不可复用。它与持久 Proposal ID、Track ID、Keyframe ID 和 Revision ID 的责任不同。新接口接受该临时标识，Track/Keyframe ID 保持预览与最终接受一致。保存和导出继续取已接受状态，正式导出使用当前 FINAL。

## 4. 显式接受、取消和并发

```json
{"action":"accept-preview","revision":"revision:<current-head>","tick":24,"preview":"<current-preview-id>"}
```

同一锁内按当前 head、pending 的标识及其 base 校验。以接受请求的取样 tick 试渲染已存候选并准备投影，成功后用 `ProposalAcceptor.accept()` 接受同一个普通 Proposal。请求只负责确认，接受时禁止用浏览器参数重建候选。首个有效接受将 Track 与初始 Keyframe 一次写入一个真实子 Revision。响应为正常 state，其中 `revision` 是新的完整 Revision ID，`document` 含两项，`preview` 为 `null`，普通 Redo 路径清空。失败的验证、权限、候选求值或渲染使已接受快照和 DAG 保持原状。重新接受已消费候选返回 409。

```json
{"action":"clear-preview","revision":"revision:<current-head>","tick":24,"preview":"<current-preview-id>"}
```

普通建轨取消要求当前候选标识。成功只移除该候选并返回 accepted state。普通和 Studio 锚定编辑共享一个活动编辑预览位置，最近一次**成功**准备才替换旧候选。失败、过期或不同客户端的迟到请求不得清除另一有效候选。成功 checkout、切换工程、接受或发生其他成功改变 head 的操作使普通建轨候选失效。撤销建轨回到原快照，重做 checkout 同一子 Revision。撤销后接受另一个编辑会清普通 Redo 路径，既有兄弟节点留在真实 DAG。

| HTTP | 触发条件 |
| --- | --- |
| 200 | 预览通过、接受成功或当前候选成功取消。 |
| 400 | 参数缺失或类型错误、未知通道或 Group、无 transform、目标重复、非法值或插值、在对照模式尝试建轨，以及现有文档或候选验证错误。活动普通候选缺标识的取消也返回 400。 |
| 403 | 既有请求信任边界或 Proposal Policy 拒绝，例如建轨或加首帧任一个 Change 未获授权。 |
| 409 | `revision` 与 head 不符，或请求所指候选已被替换、取消、消费、失效或和当前候选不符。格式正确的标识即使当前没有 pending 也按过期处理。 |

业务错误沿用 `{"error":"…"}`，客户端依赖状态码并刷新已接受状态，无需匹配本地化文案。可变状态检查与接受由服务端锁覆盖，前端串行操作仅改善交互。

## 5. 已有锚定与媒体兼容

Studio 继续接受现有 `preview-keyframe` 请求。已有 Group 位移候选保持 `preview.id`、`preview.svg`、`preview.track`、`preview.keyframe` 的原有投影及锚点检查，接受仍分发到 `accept_anchored()`。普通建轨的 `preview.kind` 区分新记录，服务器根据暂存的候选类型分发权限。前端在有编辑预览时给 `clear-preview` 传当前 `preview.id`。旧的无标识取消对锚定预览及既有片段流程仍可用，不能清除普通建轨候选。视频片段的独立 `accept-segment` 流程沿用原有来源及权限校验。旧 Editor 的 Golden O 保持按冻结锚定合同接受 sibling Revision 的能力。

## 6. 交接和门禁

- 实践先用 Demo 001 的 Signal Group 验证 `translate.x`，从既有 Spec 31 示例的内存副本覆盖余下三通道。初始 tick 0、目标唯一、默认或既有 timebase、正 scale 和两种现有插值均需经同一入口覆盖。给三条已存在轨道建重轨必须拒绝。 [Demo 001](../../demo/001-group-motion/README.md) · [Spec 31 示例](../../examples/023-group-transform-motion.svm.json)
- CI 固定本契约提交与实施 SHA，断言只产生一个子 Revision、预览和取消无写入、选定 ID 一致、两项权限任一不足都无写入。并发测试包含相同 head 上替换/取消/重复接受，以及 Undo/Redo 和同快照重开后迟到的确认。检查普通/锚定分发和正式导出来源。
- 审查核对唯一 Session、Core 边界和已合并 Studio 功能回归。追加或改值的统一新命令、Style、Camera 与新插值另安排。 [AGENTS.md](../../AGENTS.md) · [Spec 31](../../spec/31-group-transform-motion.md) · [Spec 32](../../spec/32-easing-interpolation.md) · [Core Change](../../svm/revisions.py) · [Studio](../../svm/studio.py)

## 7. R5-002 增补（DRAFT · 待策划签收）

> 本增补不推翻 R1 的 `preview-create-group-track → accept-preview` 命令与示例，仅在
> 其上追加权限边界、Undo/Redo 原子发布、Scale 全区间校验、移动（Studio 既有 move）
> 轴去重与实施门禁修正。**增补以策划线签收本文件的新 SHA 生效**，签收前不构成实施或
> 验收依据。

### 7.1 权限模型（400 / 403 / 409）

保留公开 Schema 与 Core 权限词表不变。本增补不向公开 Schema 增补
`create_group_transform_track` 或 `add_keyframe`。

- 普通 `open`：载入在 `edit_permissions` 声明 `create_group_transform_track` 或
  `add_keyframe` deny 的工程，分别因公开 Schema 枚举不含该动作而返回 **400**，且活动
  工程（head、Document、DAG、历史、pending）不变。
- 运行时 **403** 独立验证，保持两项夹具来源：
  - `create_group_transform_track`：经已注册 Change intent
    （`("create_group_transform_track", group_id, property_name)`）+ Proposal Policy
    注入夹具拒绝。
  - `add_keyframe`：Core 有效、绕过公开 Schema 的运行时快照执行真实 policy 拒绝。
  - 两类拒绝后 head、Document、DAG、历史、pending 均不变。
- 过期 `head` / `preview` 保持 **409**（与 R1 §4 一致）。
- 本增补不声称用户可经公开工程配置上述两项动作；若需该能力另列 Core/Schema、Group、
  待分配 Track target/通配、旧版读写兼容，等待策划批准。

### 7.2 Undo/Redo 原子发布

Undo/Redo 先准备后发布，任一步失败保持全部状态、可正常重试：

1. 准备（无副作用）：从目标 Revision 构建目标 Runtime；用当前请求 tick 渲染并组装响应。
2. 发布（一次提交）：checkout 到目标 Revision；更新历史（Undo/Redo 栈）与 pending。

准备阶段不得写入 head / 历史 / pending；渲染或响应失败时当前状态全部保持。不得先
checkout 再渲染，以免渲染失败留下半发布状态。

### 7.3 Scale 全区间校验

Studio 在预览 / 接受前对 Scale 做全区间校验；无法覆盖全部有效 tick 或无法正常保存重开
的范围返回 **400** 且保留状态。

- 全区间校验**不要求逐 tick 穷举**，但保守界必须覆盖实际组合变换（旋转 × 平移 × scale
  × origin）、成员几何、Camera 组合，以及渲染与重开取景的中间结果。仅“scale 端点为正”
  只证明 Core 取值合法，不证明区间内部可渲染——旋转 / 平移 / origin / 成员几何 / Camera
  组合与重开取景的中间结果在区间内部仍可能溢出。
- 保守界证据不足时，在预览 / 接受前返回 **400**。
- 不得只校验当前取样 tick，也不得以少量抽样宣称全范围支持。
- 保存再开往返：正向保存后重开，在**固定 tick 与固定 viewBox** 下比较结果；正常（用户）
  重开可重新取景。
- 不改 Core 尺度语义（Core 仍要求每个已记录 Keyframe `scale > 0`，插值在正端点间保持
  正）；本规则是 Studio 前置校验。

复现（基线 `0ab30d6`，`7e307` 是发给 Studio 的数值而非 SHA）：Demo 001 Signal Group
`origin=[3,0]`、移除原 scale、`rotation` tick 0 = 0° / tick ≥ 24 = 45°，在 tick 24 以
极大量级 scale 值（如 `7e307`）接受后，tick 0 与重开失败。修复判据：该范围在预览 /
接受前即 400，已接受状态与历史不变。

### 7.4 移动（Studio 既有 move）轴去重

“移动”指 Studio 既有 `move` 对 **Operation 坐标参数**的事务组装（如 `op:satellite`
——`CreateEllipse`——在 tick 48 的 `cx/cy`），而非 Group translate。它逐轴调用既有
`_parameter` 规则，对静态值（`SetOperationParameterChange`）、现存键
（`SetKeyframeValueChange`）与区间内采样值（`AddKeyframeChange`）分别组装 Change。

- 只提交**规范化比较后实际变化**的轴。
- 两轴均变化 → 写入**同一个 Transaction、同一个 Revision**。
- 零轴变化 → 返回 **200**，不创建 Revision，历史与 pending 不变。
- 单轴变化 → 仅提交该轴。
- 比较用规范化数值（`canonical_motion_number`），不做浮点近似等于。

### 7.5 tick 0 首帧原子与兼容

保留 R1 的 tick 0 首帧原子提交（`CreateGroupTransformTrackChange` + `AddKeyframeChange`
同 Transaction），并保持与普通、锚定（`accept_anchored`）、片段（`accept-segment`）流程
兼容。本增补的移动、Scale 校验与 Undo/Redo 不破坏首帧原子性与既有分发。

### 7.6 实施门禁修正

文档交付的约束仅作用于**本交付**（只改契约与归档说明，不合并 / 写 main）。签收本文件
新 SHA 后：实践可修改 Studio 边界，独立 CI 可增测试；**Core、Schema、插值语义保持冻结**。
不得将“实施不得修改 Studio / 生产 / 测试”解释为对实践线与 CI 的永久禁令。

### 7.7 验收表（增补）

| 编号 | 验收项 | 判据 |
| --- | --- | --- |
| P1 | 保留 Schema/Core 词表 | 未向公开 Schema 增补两动作 |
| P2 | 普通 open 400 | 两项 deny 工程分别 400，活动工程不变 |
| P3 | create_group_transform_track 403 | intent + Policy 注入夹具拒绝，状态不变 |
| P4 | add_keyframe 403 | Core 有效快照真实 policy 拒绝，状态不变 |
| P5 | 过期 409 | 过期 head/preview 返回 409 |
| U1 | Undo/Redo 先准备后发布 | 准备失败状态不变、可重试 |
| S1 | Scale 全区间 | 保守证明覆盖全区间，不逐 tick 穷举 |
| S2 | Scale 保存重开 | 固定 tick + 固定 viewBox 往返一致 |
| S3 | 复现 7e307 | 极大量级 scale 在预览/接受前 400 |
| M1 | move 轴去重 | 只提交规范化变化轴 |
| M2 | 双轴一次 Revision / 零轴 200 无 Revision | 符合粒度 |
| T1 | tick 0 首帧原子 + 兼容 | 同 Transaction，普通/锚定/片段不受破坏 |
| G1 | 门禁修正 | 交付仅约束文档；签收后 Studio/CI 可改，Core/Schema/插值冻结 |

## 8. R5 请求与证据索引（DRAFT · 待策划签收本修订 SHA）

本节基于 PR #10 的 `0ab30d6503bf25fa083feb76c6b015acddc75c4c`（固定 main
`aae591d3b67c8dd8452e7305398a52b5e9a4d400`）。R4 冻结稿
`b7b08236b3998094fc101af336f9b0fd44076899` 和已经策划签收的 §7
`4c68db05a8716be4086baee6d8ccb4811da8e661` 继续适用。此处记录现有入口、R5
验收判据和证据边界。固定 #10 只作基线，R5 通过证据来自独立实施与测试候选。
[R5 策划签收与候选台账](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/11ca9c4/docs/planning/group-motion-r5.md)

### 8.1 请求、响应和错误

所有表内动作均由 `POST /api/action` 接收，附当前 `revision`，可附整数 `tick`
（默认 0）。以下为动作特有字段；§2–4 的完整建轨示例与响应字段继续有效。

| 请求 | 成功响应 | 错误及状态 |
| --- | --- | --- |
| `{"action":"open","document":{…}}` | 200，返回成功打开工程的 state；普通工程返回 tick 0。 | 非法工程 400，保留原会话和活动预览；过期 `revision` 409。 |
| `{"action":"preview-create-group-track","group_id":"group:<existing-id>","property":"scale","value":2.5}` | 200，已接受 state 加上独立 `preview`。首帧按 §2 固定为 tick 0，响应的 tick 仍是取样位置。 | 无法证明 scale 安全或请求非法 400；任一 Change 的运行时 Policy 拒绝 403；过期 `revision` 409。 |
| `{"action":"accept-preview","preview":"<current-preview-id>"}` | 200，原子接受同一 Proposal 的 Track 和 tick 0 Keyframe，返回新 Revision、已接受 state 和 `preview: null`。 | 验证、求值或投影失败 400；Policy 拒绝 403；过期 Revision 或合法格式但非当前、已消费、已失效的候选 409。均保留原状态。 |
| `{"action":"clear-preview","preview":"<current-preview-id>"}` | 200，只取消指定的普通建轨候选。 | 普通候选指定字段缺失或标识格式非法 400；过期 Revision 或合法格式但非当前候选 409。 |
| `{"action":"undo"}` / `{"action":"redo"}` | 200，到达已有 Revision 并返回其 state；没有可达目标时返回当前 state。 | 目标求值、渲染或响应投影准备失败 400，原会话完整保留；过期 Revision 409。 |
| `{"action":"move","operation":"op:satellite","x":510,"y":346}` | 200，按 §8.3 只应用变化轴；无变化返回同一 Revision 的 state。 | 输入或操作非法 400；非空 Proposal 的 Policy 拒绝 403；过期 Revision 409。 |

业务错误格式仍为 `{"error":"…"}`。400 表示请求或工程未通过验证，403 表示已到
Proposal 权限边界而被拒绝（既有 HTTP 信任检查也可返回 403），409 表示已知身份过期
或不匹配。错误文案不作为调用契约。活动预览包括候选标识及其原始 base。
[Studio 正常动作](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/svm/studio.py) · [ProposalAcceptor](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/svm/proposals.py#L185)

### 8.2 两项权限的配置与验证层

普通 `open` 接收的是公开工程格式；先验证 `edit_permissions[*].actions[*]`，通过
后才准备和发布替换会话。两个动作分别构造 deny 工程，均在 Schema 边界得到 400。
这组测试使用正常 HTTP 入口且未禁用 Schema。专用 Phase 1 对照载入继续沿用它自己的
受控验证路径。

| 权限 | 公开工程 / Core 配置 | 运行时 403 证据 |
| --- | --- | --- |
| `create_group_transform_track` | 公开 Schema 与 `svm/policies.py` 的 Edit Permission 动作枚举均无此词。已注册 Change intent 为 `("create_group_transform_track", group_id, property_name)`。 | 运行正常 preview / accept HTTP 入口，在 Proposal Policy 层注入 deny，先断言真实 intent 再抛政策拒绝。该夹具证明已登记动作的拒绝传播。 [独立夹具](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L367-L395) |
| `add_keyframe` | 公开 Schema 无此词，Core 政策允许在运行时快照配置。首帧 intent 为 `("add_keyframe", track_id, keyframe_id)`；新 Track 的运行时拒绝夹具使用 `actor: "editor:studio"` 和 `targets: ["*"]`。 | 仅测试装载时绕过 Schema，真实 Core Policy 拒绝 preview。在单独的 accept 测试中临时放行准备，再以真实 Policy 拒绝有效候选的接受。 [独立夹具](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L397-L418) |

两段均经同一个 `ProposalAcceptor` 验证整份事务；任一项拒绝时不发布 Track 或
Keyframe，head、Document、DAG、导航与既有 pending 保持原状。过期 Revision 或合法
形态的失效候选用未注入 Policy 的 HTTP 用例独立验证 409。 [公开 Schema](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/schema/svm-document-v0.1.schema.json#L306-L332) · [Core Policy](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/svm/policies.py#L51-L153) · [已登记 intent](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/svm/change_authority.py#L376-L396) · [普通打开](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L343-L365) · [冲突](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L420-L446)

### 8.3 历史、尺度与移动判定

- **历史**。Undo/Redo 在锁内先从目标快照准备 Runtime、请求 tick 的求值、渲染和响应
  投影，再一并发布 checkout、Runtime 与导航。可预见的准备错误不得改变 head、已接受
  Document、Revision DAG（节点和父边）、撤销/重做路径或活动预览。移除故障后可用原
  请求重试，到达同一既有 Revision。成功导航沿用原预览失效规则。
- **尺度**。按 §7.3 已签收的 Studio 边界，在预览、更换活动候选或接受之前，证明当前
  tick 及受影响的所有有效 tick 可求值和渲染，并覆盖保存后普通重开的取景和中间结果。
  正且有限只满足 Core 前提。可采用覆盖组合变换、成员几何、Camera 和 SVG 取景的保守
  界；证明不足即 400、无写入。保存读取当前已接受 Document，预览候选留在会话内。
  用独立夹具复现 `7e307`：Demo 001 工作副本的 Signal Group origin 为 `[3,0]`，
  移除既有 scale Track，旋转从 tick 0 的 0° 到 tick 18 的 45° 并保持。即使基线
  tick 24 可预览，R5 仍因 tick 0 / 重开风险在预览时拒绝。正向对照 scale 2.5
  在 0、12、24、48 取样；保存后用普通 `open` 重开，再固定相同 tick、viewBox 与
  渲染选项核对 FINAL SVG。正常打开可重新取景。
- **移动**。按请求 tick 的已接受有效坐标逐轴作规范化数值比较。横移只产生 x Change，
  纵移只产生 y Change；两轴变化同属一个 Transaction、一个子 Revision；两轴不变
  返回 200，无 Revision、历史或活动预览变化。每个变化轴按现有 Studio 行为使用静态
  Operation 参数、现存关键帧值或区间内新 Keyframe。这里的轴是 `move` 的 Operation
  坐标，Group translate 建轨仍走 §2。非空 Proposal 继续执行原权限和 Core 校验。

### 8.4 可追溯验收

| 条目 | 执行入口与证据 |
| --- | --- |
| 普通 open、运行时权限、过期冲突 | §8.2 四类证据分别记录。Schema 400 和迟到 409 走常规入口；Policy 403 标注夹具及注入点。 |
| Undo/Redo 原子失败与重试 | HTTP `undo`、`redo` 分别注入求值和渲染失败，检查响应及 DAG，再移除故障重试；另用锚定预览验证失败后候选仍能接受。 [U1](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L213-L276) |
| 负向和正常 scale | HTTP 预览拒绝已知极值，旧预览仍可接受；正常建轨，经 `GET /api/state?tick=…`、序列化已接受 Document 和普通 `open`，对比固定取景 FINAL SVG。保存按钮来源以既有前端为准。 [S2/S3](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L280-L338) · [保存与导出](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/editor/studio/studio.js#L913-L922) |
| 横移、纵移、双轴、零轴 | HTTP `move` 以默认卫星 tick 48 的 `(400,346)` 开始，核对完整事务与父节点；tick 36 测区间内未记录的值，另用静态行星验证静态轴及原位操作。 [M1/M2](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L452-L556) |
| 首帧与三类预览 | 四通道和两种既有插值在同一个普通 Proposal 内原子接受 Track + tick 0 首帧；原锚定入口、预览替换与取消，以及独立片段入口继续通过既有用例。 [四通道](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L560-L620) · [普通与锚定](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/tests/test_studio_group_authoring.py#L424) · [片段](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/tests/test_studio.py#L126) |
| 保存和正式导出 | 浏览器保存读取 `state.document`，SVG 导出读取 `state.svg`，活动 `preview.svg` 只供预览。复验锚定接受、正常保存重开及当前 FINAL。 [回归](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/d9f99661b643fab55eb47c3a065672efb893c607/tests/test_studio_group_motion_r5.py#L622) · [R4 接受与往返](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/0ab30d6503bf25fa083feb76c6b015acddc75c4c/tests/test_studio_group_authoring.py#L115) |

PR #10 已合并至 `main`（`12a0737`）。上文固定的 #10 head 与独立测试 SHA 是历史验证证据，
不表示本修订已在当前 `main` 重跑产品测试。§8 待文档签收；后续关键帧请求仍是草案，
须另行固定基线并由策划签收后才作为接口。
本次变更限定 Group Motion 文档，C R1-002 仍按上游 DRAFT 管理，Phase 1 D1 与 C G1
分别按各自门禁验收。
