# SVM R3-001 · Motion Studio 下一阶段计划

> 2026-12-04 状态校准：[R4 集成 PR #10](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/10) 已合并（`12a0737`）。Demo 001–004 是 Motion 的既有演示素材，不替代 A 领域的视觉重建验收。下文保留 R3 当时的计划和审计基线，不用作全仓路线变更或 R5 补充契约签收。

## 1. 决策和审计基线

**统一两套编辑器。以 Studio 为产品界面，以现有 `DocumentEditorSession` 为唯一编辑会话的演进起点。下一阶段先打通 Group Transform 的创作闭环，再补齐 Style 和 Camera 的编辑入口。** Motion 动画编辑是全仓库长期第一优先级。Demo 001–004 已满足 5–10 秒手工创作 Ground Truth 的演示要求，下一轮用原有作品验收编辑能力。

| 对象 | 固定基线与状态 |
| --- | --- |
| 目标仓库 | [Gay-wushuang/Structured-Vector-Motion](https://github.com/Gay-wushuang/Structured-Vector-Motion)，远端快照日期 2026-11-29 |
| `main` | [`1063d9c2b920bf7ec3162c5b85bda39ed02399b0`](https://github.com/Gay-wushuang/Structured-Vector-Motion/commit/1063d9c2b920bf7ec3162c5b85bda39ed02399b0)，本报告的提交父节点 |
| [PR #3](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/3) | 草稿，`codex/studio-phase1-demo` → `main`，HEAD [`b6fb3fe3acc3b0a3f9079350d4f1ca85ea29531e`](https://github.com/Gay-wushuang/Structured-Vector-Motion/commit/b6fb3fe3acc3b0a3f9079350d4f1ca85ea29531e)，两提交共 41 个变更文件 |
| 规划分支 | `agent/planning-motion-studio-r1`，交付范围为本文件。实现集成需另行签收。 |

仓库盘点依据 [AGENTS.md](../../AGENTS.md)、[README](../../README.md)、[Invariants](../../spec/01-invariants.md) 和 [System Boundaries](../../spec/05-system-boundaries.md)。下文的 Editor 指固定 main 上 Python Core 驱动的 `editor/motion-timeline/`。浏览器独立运行的 `prototype/motion-timeline/` 和 `prototype/anchored-regeneration/` 是早期交互参考。

| 仓库工作面 | 已有结果及下一轮处置 |
| --- | --- |
| Construction、格式、渲染和基础 Adapter | 已有公开的开发草案格式、确定性求值、修订、SVG 导入/渲染、平面几何、位图追踪、组件关系和多种 Artifacts 的接入。作为 Motion 的稳定基线和非回归门禁。 |
| Motion 和 Golden O | Core 的四类 Track、确定性取样和修订已就绪。现有 Editor 有普通编辑及真实锚定分支，Studio 有主工作台和媒体入口。下一轮优先合并编辑能力。 |
| POP、Group、时序证据和恢复 | Goldens P–S5B 与 Spec 45–58 已有分阶段证据、显式绑定、受控恢复及示例。Demo 004 已证明冻结 POP 资产可用于手工动画。新增研究需求按证据缺口独立安排。 |
| C 视频修复 | 上游 #1/#2 已收文档基线、受控原型和 R1-002 样片。fork 后续冻结和独立门禁继续沿现有交付线推进。 |
| Studio 视频与研究 | PR #3 已实现 S11D 有限摄取、D1 对照、引导片段重建和本机盔甲实验。承接入口与回归，Phase 1 媒体支持和私有素材边界按原契约。 |

## 2. 当前功能矩阵

Core 合同依据 [Spec 21](../../spec/21-motion-semantics.md)、[Spec 22](../../spec/22-motion-revisions.md)、[Spec 24](../../spec/24-motion-authoring.md)、[Spec 31](../../spec/31-group-transform-motion.md)、[Spec 32](../../spec/32-easing-interpolation.md)、[Spec 33](../../spec/33-style-opacity-motion.md)、[Spec 34](../../spec/34-camera-motion.md)。界面结论按可执行的产品路径判定。后端方法可接受的输入与前端可完成的操作分别列出。

| 能力 | Core · 固定 main | Editor · 固定 main | Studio · PR #3 HEAD |
| --- | --- | --- | --- |
| Operation Parameter Track | Registry 声明目标，`CreateTrackChange` 加初始 Keyframe 一次接受 | 已支持，线性，首次 tick 0，后续可在明确 tick 加 Keyframe | 已支持，Operation 数值菱形按钮在播放头添加或更新。首次可原子写入 tick 0 和当前 tick。 |
| Group Transform Track 创建 | `CreateGroupTransformTrackChange` 加初始 Keyframe。既有带 transform 的 Group，每个属性唯一 | 缺入口。UI 按 `target.operation/parameter` 投影 | 缺入口。可选择已有 Group、浏览已有 Track。 |
| Group `translate.x` / `translate.y` | 已有独立数值 Track 和取样 | 缺可用编辑路径 | 有已有 Keyframe 值编辑。存在其他 Keyframe 时走范围预览与确认。对照模式的组位移要求此路径。 |
| Group `rotation_degrees` / `scale` | 已有。旋转按记录值插值，等比 scale 保持正值，origin 静态 | 缺可用编辑路径 | 有已有数值 Keyframe 直接提交。非 Keyframe tick 仅显示采样值。 |
| Easing | Motion v0.4，数值 Track 支持 `linear` / `ease-in-out` smoothstep，省略时保留旧线性语义 | 画布按 Core 取样，创建固定 linear。曲线视图用直线连接节点，缺显式选择 | 已有 easing 随 Core 播放。新建 Operation Track 默认 linear，缺显式选择。 |
| Style / Opacity | Motion v0.5。既有 Style 上的 `opacity` 支持数值插值，[0,1]。`fill` 是离散 color/hold | 缺 Style 编辑入口，数值输入与 Operation 投影是现有界面前提 | 能渲染、列出 Style Track。通用后端 `track-keyframe` 可编辑已有数值 opacity，Entity Inspector 没有对应表单。缺 opacity/fill 创建、补 Keyframe 和 fill 值编辑入口。 |
| Camera | Motion v0.6。四通道 `position.x/y`、`rotation_degrees`、`scale`，`CreateCameraTransformTrackChange` 与外层视图变换已实现 | 缺 Camera 选中、建轨和编辑入口 | 有 Camera 层、四通道已有数值 Keyframe 编辑和播放。缺建轨及在新 tick 添加 Keyframe。 |
| Keyframe 编辑 | `AddKeyframeChange`、`SetKeyframeValueChange` 支持类型验证和持久化。移动 tick、删除及修改已有插值没有现成的通用 Change | 已有数值 Keyframe 值预览、提交和添加，界面面向 Operation。曲线拖动改值 | Operation 支持添加/更新，Group/Camera 支持已有数值值编辑。时间轴支持定位和跳帧。缺统一类型的添加/预览。 |
| Undo / Redo | `RevisionStore` 有不可变快照、父节点与 checkout。Redo 是 Editor 对分支路径的选择 | 可 checkout 当前父节点，无普通 Redo | 会话内撤销/重做可用。栈记录被撤销节点，接受新改动时清栈。 |
| Revision 历史 | 已有真实 DAG、父子关系、文档内容哈希 | API 返回图和父节点。Golden O UI 可看到候选产生的 sibling Revision | 显示当前真实 Revision ID 及撤销/重做可用性。缺图和分支选取。保存/重开为 Document 快照并建立新的根。 |
| 预览与正式接受 | `ProposalAcceptor.validate/accept` 及 anchored 同类方法。未提交候选可以独立求值 | 普通 Keyframe 预览使用 `Transaction.apply` + 缓存 transition，正式提交走 Proposal。Golden O 有真实范围预览、显式接受和兄弟分支。 | 普通操作多数直接提交。已有 Group 位移有 anchored 预览、前后对照、取消和接受。视频片段也有独立预览/确认。SVG 导出读已接受画面。 |

源码与回归入口见 [Editor Timeline](../../editor/motion-timeline/README.md)、[DocumentEditorSession](../../svm/editor_motion.py)、[Editor tests](../../tests/test_editor_motion.py)、[固定 Studio 后端](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/b6fb3fe3acc3b0a3f9079350d4f1ca85ea29531e/svm/studio.py)、[固定 Studio 前端](https://github.com/Gay-wushuang/Structured-Vector-Motion/tree/b6fb3fe3acc3b0a3f9079350d4f1ca85ea29531e/editor/studio) 和 [Studio tests](https://github.com/Gay-wushuang/Structured-Vector-Motion/blob/b6fb3fe3acc3b0a3f9079350d4f1ca85ea29531e/tests/test_studio.py)。

## 3. 两套编辑器与唯一推荐架构

| 组件 | Editor 和 Studio 的差异 | 统一后的所有者 |
| --- | --- | --- |
| 编辑会话 | `DocumentEditorSession` 管理 Store、已接受/预览 Runtime、Revision 图、Golden O provider。Studio 独立创建 Store/ArtifactStore，重复维护暂存、提交、历史与渲染。 | 在现有 `DocumentEditorSession` 收敛通用状态与命令。Studio 的项目打开、SVG Import Adapter、视频对照及重建按需组合到同一活动会话。重开时由会话建立新根。 |
| RevisionStore | Editor 从真实父节点 checkout，并为 Golden O 展示兄弟分支。Studio 基于当前 head 校验请求，另有线性 Redo 栈。 | 每个打开的工程一份实际 RevisionStore。Session 校验 base 和候选 ID、管理导航及 Redo 路径，RevisionStore 持有快照与 DAG。普通接受要求当前 head，Golden O 保留受合同保护的旧 base 同胞分支授权。 |
| ProposalAcceptor | Editor 普通预览直接 dry-run Transaction，接受走 Acceptor。Studio 普通提交先验证并试渲染再接受，位移走 anchored 验证与接受。 | 通用编辑统一使用既有 validate/accept。普通预览与接受绑定同一 Proposal、base 和 Change 元组。anchored 专用方法保留显式保护作用。适配器和 provider 交候选及工件，由 Session 校验并向 Acceptor 提交。 |
| MotionEvaluator / Renderer | Editor 持有 Runtime，稳定值编辑用 transition，并以参考 ticks 预热取景。Studio 的 `_scene` 每次创建 evaluator，采样值投影还直接调用私有采样函数。Studio 能渲染变换几何及受支持的 SVG 导入/POP 场景。 | Session 持有活动已接受 Runtime 与隔离候选 Runtime。稳定结构值编辑应用现有 transition，结构变化或切换不兼容快照时建立新 Runtime。渲染、采样值、Cache 状态源于 Core。沿用 Studio 的取景和可选 Shapely 能力，按需取样，导出明确请求已接受 Revision 的当前 FINAL 帧。 |
| HTTP Server | `MotionEditorHandler` 有分命令端点。 `StudioHandler` 已继承其 Host/Origin/JSON/自定义请求头校验与锁，但定义独立 `/api/action`、状态、CSP 和媒体响应。 | 合并为一个产品服务和一套 Session 调用。复用现在的校验、序列化和并发锁。旧 `svm.editor_server` 可保留薄兼容适配和 Golden O 诊断入口。Studio CSP、SVG 检查、媒体请求限制及只读参考路由继续生效。 |
| 前端 Timeline | 旧页面按 Operation 数值画曲线、显示缓存和真分支。Studio 已有项目工具栏、类型感知的行归属、播放头、选中筛选、跳关键帧和前后对照。 | `editor/studio/` 是唯一新增产品功能入口，复用现有 Timeline 和浏览器状态。服务端返回类型、有效目标与命令能力，前端负责选择、显示、拖动发起请求。Golden O 旧交互作为诊断/兼容覆盖。 |

```mermaid
flowchart LR
    UI["Studio · Timeline 和 Inspector"] --> HTTP["本地 HTTP · 请求校验"]
    Legacy["旧 Timeline 兼容入口"] --> HTTP
    HTTP --> Session["DocumentEditorSession"]
    Adapters["SVG / 视频 Adapter 与 Proposal Provider"] --> Session
    Session --> Acceptor["ProposalAcceptor"]
    Acceptor --> Store["RevisionStore · 快照与分支"]
    Store --> Session
    Session --> Runtime["MotionEvaluator / Evaluator"]
    Runtime --> Renderer["SVGRenderer"]
    Renderer --> HTTP
```

Session 提供一套明确的目标描述与命令。新建按 Operation 参数、Group 属性、Entity Style 属性和 Camera 属性路由到现有注册 Change。添加及改值始终根据真实 Track ID 和 Keyframe ID 或新增 tick 定位，标识由服务端生成。预览响应可同时返回已接受画面和候选画面。先验证并试渲染候选，再以相同 base/候选 ID 显式接受。切换工程或普通历史导航清理待办候选，受合同绑定的 Golden O 同胞候选按既有生命周期处理。并发标签页、过期响应和 Undo 后的新分支都用真实 Revision ID 对齐。

当前 PR 的 Phase 1 参考工程已有精确快照/仅值编辑后代验证，并限制对照期间的结构编辑。统一工程载入仍须保持该隔离规则、来源校验和独立失败回滚。实现位置见 [HTTP handler](../../svm/editor_server.py)、[ProposalAcceptor](../../svm/proposals.py)、[RevisionStore](../../svm/revisions.py)、[MotionEvaluator](../../svm/motion.py)、[PR #3 Phase 1 配置与文档](https://github.com/Gay-wushuang/Structured-Vector-Motion/tree/b6fb3fe3acc3b0a3f9079350d4f1ca85ea29531e/examples/039-controlled-video-editable-svm)。

## 4. 下一阶段用户可见功能

1. **首发切片，Group Transform + Easing。** Studio 打开 Demo 001，选择一个已有 transform 的 Group，查看各通道的已建和可建状态。Demo 001 的 Signal Group 缺 `translate.x`，用它创建一条 `ease-in-out` 轨道并记录初始 Keyframe，另在播放头添加 Keyframe。用 Demo 001 和 [Spec 31 现有夹具](../../examples/023-group-transform-motion.svm.json) 覆盖四个通道的建轨、添加及改值路径。创建时可选 linear/smoothstep。
2. **统一审核手势。** 将建轨与初始 Keyframe、补 Keyframe、改值呈现为可取消且可显式接受的候选。播放头支持整数 tick、前后画面对照、撤销/重做与保存/重开。历史面板显示当前 Revision、父节点和已有兄弟分支。选择历史节点需明确切换，仍按用户选择的路径重做。
3. **随后补齐 Style / Camera。** 在同一会话和 Timeline 上，用 Demo 002 检查 opacity 与 held fill 的创建、添加、预览和改值。用 Demo 003 检查四条 Camera 通道的同一交互，覆盖已有 Camera 和既有 Style 的目标。Demo 004 验证实际 POP 工程的载入、播放和已支持目标编辑。每一组功能单独通过门禁后再进入下一组。

首次新增 Track 遵循对应 Core 版本升级与 timebase 校验。沿用旧 Editor 的 tick 0 初始规则，Studio 现有播放头建轨路径若同时记录非零 tick，则把它放进同一原子 Transaction。已经有 Track 的属性显示添加/选中 Keyframe 动作。下一轮 easing 选择限定建轨，现有曲线的插值合同照常读取，数值显示和曲线形状对应真实插值。

## 5. Demo Ground Truth 与去重

| 样片与可复用材料 | 已验证覆盖 |
| --- | --- |
| [001 Group Motion](../../demo/001-group-motion/README.md) · `scene.svm.json`、Builder、MP4/GIF、SVG/PNG | 6.0 秒创作时间，24 ticks/s，0–144，145 个编码帧。11 个 primitive、3 个显式 Group、11 条 linear Track，固定 Camera。已完成 AGENTS 所列首个 5–10 秒 Group Ground Truth。 |
| [002 Style Rhythm](../../demo/002-style-rhythm/README.md) · 源文档、Builder、MP4 和代表帧 | 8.0 秒，0–192，193 帧，20 条 Track。Group smoothstep、held fill 和 opacity 节奏。 |
| [003 Camera Punch](../../demo/003-camera-punch/README.md) · 源文档、Builder、MP4 和代表帧 | 8.0 秒，0–192，193 帧，24 条 Track。沿用 002 的构图，加入四条 Camera 轨道用于取景、推进与回位。 |
| [004 Real POP Animation](../../demo/004-real-pop-animation/README.md) · 源文档、Builder、MP4 和代表帧 | 7.0 秒，0–168，169 帧，16 条 Track。重放冻结 Golden P，143 个可编辑 POP primitive 加背景，3 个显式创作 Group。覆盖 Group、Style、Camera 旋转及缩放。 |

审计对四份固定 main 源文档各取 0、25%、50%、75%、结束 tick，以独立 Runtime 对同 tick 重采样，所有 FINAL SVG 字节一致。四支仓库 MP4 均经 ffprobe 查验帧数及帧率并完整解码。媒体时长比创作时长多一个端点帧。用固定 PR #3 后端 `Studio.action(open)` 实际打开四份文档并采样中点。旧 `DocumentEditorSession` 对 001–003 报变换几何取景不支持，对 004 报 `Transform` Operation 不在子集内。

这些成果提供 Motion 人工创作的 Ground Truth 和回归输入。视频重建采用 D1 的摄取、来源绑定及置信证据，C 修复采用 [原型中的 8 秒 Motion 集成](../../prototype/video_restoration/README.md) 与后续 B5 的冻结退化、无损序列、掩膜、指标及独立验证。三者各用已有固定材料。Studio 内置 `_demo()` 保留作短操作冒烟，四个正式 Demo 继续作为创作验收来源。

## 6. 远端分支、PR、CI 和复用决定

目标仓库共核对 12 个 heads，远端 refs 与本地比较均使用下列固定 SHA 前缀。旧分支与固定 main 的共同祖先为 `cf48153`，表中的历史结果适用于各自提交。相互祖先关系和相同文件边界用于去重。

| 远端分支 @ HEAD | 复用结论 |
| --- | --- |
| `main` @ `1063d9c` | 规划、规范与非回归基线。 |
| `codex/studio-phase1-demo` @ `b6fb3fe` | 审查后承接 Studio 外壳、导入、媒体对照和 Phase 1 已实现能力。 |
| `codex/local-temporal-flicker-repair` @ `7420060` | 独立局部闪烁候选预览研究。复用研究中的局部指标、真值隔离、音频抛弃与候选预览反例，作为 C 的对照资料。C 主链继续沿既有 R1-002。 [原型](https://github.com/Gay-wushuang/Structured-Vector-Motion/tree/742006026667f005e78d8217a7afb70142cd90fd/research/video-repair/local-flicker) · [Fast CI #21 成功](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/42894558430) |
| `research/temporal-geometry-pilot` @ `8064d28` | T1.1 固定运行时快照已存在。T2-P1 Method C 的总体判断为 STOP（F2 的 B 对照在 LK 门槛弃权）。复用实验记录、数据隔离和弃权反例，保留研究层隔离。 [T2 记录](https://github.com/Gay-wushuang/Structured-Vector-Motion/tree/8064d282803be782d06f76b903446b35b4ae06da/research/temporal-geometry-pilot/t2) · [Fast CI #19 成功](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/40859303916) |
| `codex/primitive-toolchain` @ `24441f1` | Golden 047 有真实 fogleman/primitive 运行、冻结 SVG、Manifest 和确定性 replay。新外部拟合用例需要时复用 Artifact/Proposal 边界，Motion 创作验收沿用 Golden P/Demo 004。 [Golden 047](https://github.com/Gay-wushuang/Structured-Vector-Motion/tree/24441f1ca57bbdedeaa6cdf2fc9c07c88f3eec6b/examples/047-fogleman-primitive-toolchain) · [Fast CI #14 成功](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/39386218135) |
| `codex/s11d-deterministic-video-ingestion` @ `7c64355` | 该 head 已超出 S11D，含 Phase 2、文档方言和已创作 Group 组装。S11D/D1 的实现、编排、Spec 59/60、示例和测试路径与 PR #3 逐文件 diff 为空，直接取 PR #3 已带入的范围。其余历史规范以后按明确需求逐项评估。 [CI #174 成功](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/39226146011) |
| `ci/full-validation/o2-555a1ce` @ `555a1ce` | 快慢检查拆分的先例。历史 Full CI #176 成功。 |
| `ci/full-validation/g3-e46bd5d` @ `e46bd5d` | Fast 合同覆盖 G3 组装的先例。历史 Full CI #177 成功。 |
| `ci/full-validation/o3b2c1-6931e17` @ `6931e17` | Runner 自测的先例。Fast #10 成功，Full #178 失败，保留作对照。 |
| `ci/full-validation/o3b2c2-347422e` @ `347422e` | Timed runner 用模块方式保留仓库根导入。Fast #13 和 Full #179 成功。 |
| `integration/w2-g3-baseline` @ `5901a0b` | 已有每测试耗时、collect-only 清单、自测及 Fast Gate（Fast #17 成功）。性能问题出现时可抽取计时工具和反例，先保留当前完整质量矩阵。 |
| `codex/ci-o1-o2` @ `f56cee1` | 同时包含旧检查及研究快照，Fast #11 成功。当作历史工作流记录。 |

[上游 Actions 历史](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions) 同时显示旧 `Fast CI` 和 `CI`。固定 main 与 PR #3 树均只有 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)，触发条件为 push / pull_request，矩阵为 Ubuntu/Windows × Python 3.11/3.12，含 Ruff format/lint、Pyright、unittest 与 CLI/Golden 冒烟。main 的 [CI #190](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/45373397959)、PR #3 同一 HEAD 的 [push CI #191](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46164849437) 和 [PR CI #192](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions/runs/46164884803) 均成功，矩阵各四项。PR #192 有 GitHub Actions Node 20 迁移 warning，无专门的 Studio 浏览器交互 job。下一轮 CI 补可复现的产品路径验证。

上游 PR refs 共三条。[#1](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/1) `dc2cac1` 和 [#2](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/2) `a8f211b` 均已合并，分别为 C 文档和 C 原型/样片基线。合并点分别是 `fa1e13b`、`1063d9c`。[#3](https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/3) `b6fb3fe` 是当前唯一开放的上游 PR，仍为草稿。

本地配置的 `origin` 为 Hesperr233 fork，额外核对了它的七个 heads。 `main` @ `e3d9e70` 为同步基线。 `agent/c-docs-r1` @ `2e3b485`、`agent/c-impl-r1` @ `7ecdd36`、`agent/c-ci-r1` @ `56e6de7`、`agent/c-review-r2` @ `17d3e7c`、`agent/c-review-r3` @ `9e69fd0` 及 `codex/r1-002-g1` @ `4a90852` 属于 C 的原有五线证据链。fork 的 [#1](https://github.com/Hesperr233/Structured-Vector-Motion/pull/1) 和 [#2](https://github.com/Hesperr233/Structured-Vector-Motion/pull/2) 为文档/验收草稿。G3 审查引用 CI 提交 `6a728fb` 的 [视频验收](https://github.com/Hesperr233/Structured-Vector-Motion/actions/runs/45947611289) 与 [通用 CI](https://github.com/Hesperr233/Structured-Vector-Motion/actions/runs/45947611278) 绿灯，结论仍为 `CHANGES_REQUIRED`，待处理公开 `verify` 语义和审批人溯源。该状态继续由 C 的现有交付线处理。 [G3 审查](https://github.com/Hesperr233/Structured-Vector-Motion/blob/9e69fd098ccffee36cc979bf1a33cae3efef2f2d/docs/reviews/c-video-repair-r1-002-g3.md)

## 7. 任务依赖与五线职责

| 顺序 | 前置与完成条件 |
| --- | --- |
| G0 · 冻结下一轮契约 | 策划签收本报告。文档确定 Session 命令、目标类型、预览/接受、历史导航和兼容行为。CI 固定原有 Demo/Golden 的来源与断言，审查核对 PR #3 精确 HEAD 和边界。 |
| G1 · 共用 Session | G0 后先抽出现有 Session 的通用路径。Studio 兼容接线使用经批准的后续集成基线，固定 main 上可先准备 Session 和诊断夹具。完成条件为两个入口复用同一 Session 实现，基线 Studio 项目、SVG 导入和视频对照回归通过。 |
| G2 · Group 编辑闭环 | 在 G1 契约上接入四种 Group 通道、linear/ease-in-out、预览、接受和历史。以 Demo 001 修改轨道为产品验收，以 Spec 31 夹具覆盖定量边界。 |
| G3 · Style 和 Camera 接续 | G2 复用同一套类型化命令。先接 Demo 002 Style，再接 Demo 003 Camera，最后检查 Demo 004 POP 多实体载入和编辑。不同 Change 走各自已有 Authority。 |
| G4 · 独立签收 | 同一候选 SHA 的测试、操作记录和独立审查齐全后交策划签收。任何上游基线或候选变更要重新跑受影响门禁。 |

| 线路 | 唯一所有权 | 交接产物 |
| --- | --- | --- |
| 策划 | 全仓库排序、分支和 SHA 登记、合并边界、里程碑签收。C、视频、研究任务按已有契约单独处理。 | 冻结优先级、依赖和验收表，记录批准和例外。 |
| 文档 | 编辑职责、HTTP 命令/状态、显式接受、Revision 历史、Studio 用户操作和产品验收脚本说明。 | 基于已有 Spec 21–34 的接口与操作文档，提供 Demo SHA、起始目标和时间点。 |
| 实践 | 唯一 Session 收敛、HTTP 兼容适配、Studio Timeline/Inspector、载入取景和视频入口兼容。 | 实现 SHA、操作复现步骤和依赖。已有 Core Change、Acceptor、求值器直接复用。 |
| CI 测试 | 独立的 HTTP/产品交互测试、既有 Core 与 Studio 的回归矩阵、缓存和 Revision 断言。 | 候选 SHA、四格 CI 链接、浏览器操作证据及失败/跳过明细。 |
| 审查 | 独立复查两入口权限、缓存和历史、导出基线、旧分支重复项，以及同 SHA 下的真实使用结果。 | 带源码位置和复现证据的 PASS / CHANGES_REQUIRED / BLOCKED。 |

## 8. 去重清单与 Core 非回归要求

- **Session、HTTP、Timeline。** 本轮免建第二套 Session、新的产品 HTTP 栈和第三套 Timeline。旧入口通过兼容适配复用，产品改动归于 Studio。
- **样片与夹具。** 本轮免制功能相同的 5–10 秒动画、重跑 POP 模型、补造 D1 输入及 C B5 素材。产品编辑验收用 Demo 001–004 的工作副本，原始作品继续作为固定夹具。
- **Core 与媒体。** 本轮免实现另一套轨道求值/插值、Revision DAG、视频摄取或泛化修复。移动/删除 Keyframe、对已有轨道改插值、自定义曲线、RGB 插值、Mask、形变、通用矢量编辑及随工程保存整个历史 DAG 作为后续独立需求。
- **旧分支。** 决策限于逐路径复用评估。分支合并、删除以及 CI 门禁替换留待独立授权。
- **Golden A/A.1/B。** 保持依赖闭包失效、静态对象 Value ID 与 Entity 身份、质量键、惰性求值与 stale 状态区分。Split 仍以一次原子提交创建新 Entity 身份，旧 Revision 可精确还原。
- **Golden M/N 与 Spec 31–34。** 保持整数 Timebase、旧版本的有效数据、线性默认、smoothstep 取样、held fill 的影响区间、旋转记录值、正比例约束、Group origin 与成员局部几何、Camera 外层矩阵。普通改值保留 Track/Keyframe ID，受影响帧惰性求值，未影响帧/静态 Value 可复用。结构切换后采用新 Runtime。
- **Golden O、P 及恢复路径。** 继续保护锚点、按真实 Change 算影响、保留同 base 的兄弟 Revision 以及冻结 POP 的接受身份、渲染次序和已有恢复夹具。Proposal 权限仍由精确注册的 Change 和 policy 决定。媒体、外部工具、浏览器和时钟都留在 Core 求值边界之外。
- **Document/Runtime/Editor 边界。** 保存接受的 Document，仅携带可交换的创作意图。选中、播放头、候选和导航栈留在会话/界面。导出取已接受 Revision 当前 FINAL 的 SVG。稳定快照与几何哈希在同输入下可重放。

## 9. 下一轮验收标准

1. **统一入口与兼容。** 产品从 Studio 常规入口可打开 Demo 001–004、拖动播放头、选择目标并显示可信 SVG。旧入口保持现有 Golden O 操作和命令回归。代码审查确认正常路径共享唯一 Session 实现和真实 Store，无跨会话重入导致的重复提交。
2. **Group 创作。** 在 Demo 001 的 Signal Group 建缺失轨道，初始 Keyframe 与 Track 同一接受只增一个子 Revision。用已有夹具覆盖四通道、第二 Keyframe、两种插值和同 tick 重复、正 scale、origin 禁止目标等反例。预览前后 head、快照和图大小相同，取消精确恢复。接受后改变指定属性并保留身份。
3. **历史与导出。** 预览参数时保存/导出仍对应已接受 head。接受后 Undo/Redo 能复还两版相同 tick 的 Document/SVG，Undo 后继续编辑保留真实兄弟节点。旧 base 请求及旧候选 ID 拒绝且无副作用，Golden O 显式 sibling 路径独立通过。保存重开后 Document 语义、身份与抽样 SVG 和已接受快照等价，本地历史从新根开始。
4. **后续 Style / Camera 门禁。** 002 的 opacity 越界拒绝、fill 在关键帧边界跳变且接受合法色值。003 检查四通道取样和正 scale、Camera 变换只影响视图。004 保留 POP 构造、Render Stack 顺序和实体 ID。以最小隔离夹具补覆盖创建目标和输入边界。
5. **质量和权限。** 同一候选 SHA 跑全量 unittest、Ruff format/lint、Pyright、原有 CLI 冒烟和独立浏览器操作检查。记录质量、有效缓存、精确 Revision 和受影响 tick 的断言。对照模式、SVG Import、Phase 1 原有身份、有限格式和来源校验通过。测试 Origin/Host/JSON/请求头、无效输入及过期预览均失败关闭。提交可复现的 CI Run 与独立审查结论。

本轮本地对固定 main 运行了 86 项聚焦 unittest，覆盖 Golden A/B、M/N/O、Spec 24/31–34、Editor/HTTP 与集成动画测试，全部通过。另在固定 PR #3 HEAD 本地运行 Studio、Phase 1、Video Ingestion 和 Video Recovery 共 32 项 unittest，全部通过。两基线的整仓矩阵结论来自上游 Actions。本轮界面覆盖来自固定前端源码与后端核验。浏览器端到端操作列入上述下一轮签收门禁。


## 10. Post-merge status correction (2026-12-01)

This section supersedes the historical pre-merge snapshot in Sections 1 and 6. The original audit remains intact as a dated record; do not use its PR status or main SHA as the current execution baseline.

| Item | Verified current state |
| --- | --- |
| main | `a5ee60e70d05a49c7433114eb0d33986cbac6280` |
| PR #3 Studio / Phase 1 | merged as `1e5f4e0857a604b4107c80dfedaff559cbe201ba` |
| PR #4 hardening + tests | merged as `a5ee60e70d05a49c7433114eb0d33986cbac6280` |
| PR #5 test scratch cleanup | open; head `39560926bb18a8b90bdb3b1ccb5708e5086ea332`; CI pending at time of this update |
| Latest main CI | success on `a5ee60e70d05a49c7433114eb0d33986cbac6280` |

PR #3 and #4 each have successful four-job matrices across Windows/Ubuntu and Python 3.11/3.12. The PR #4 hardening suite initially failed on SHA `76a2474`; subsequent candidate `c18c260` passed the four-job matrix and was merged. This history is retained; the initial failure is not hidden.

### 10.1 Review evidence gap

GitHub returned no submitted review objects, inline review threads, or PR discussion comments for PR #3 and #4. CI success is verified, but an independent human/code review sign-off is not evidenced by those PR records. Do not claim a formal G3 review PASS on that basis.

### 10.2 Remaining verified Motion gap

The existing Core exposes `CreateGroupTransformTrackChange`, `AddKeyframeChange`, easing and Group Transform evaluation. The current `DocumentEditorSession` remains restricted to rectangle/ellipse Operations and Operation-target Tracks. Studio can edit existing Group numeric keyframes, and its scoped preview is currently limited to Group `translate.x/y`; the Studio command surface still lacks a complete Group Track creation path and uniform create/add/preview/accept flow for all four Group channels.

Therefore the next product slice remains the Group Motion authoring workflow, but the next implementation must start with a frozen command contract and a narrow first milestone. Do not simultaneously implement Style and Camera, change Core Motion semantics, or build another editor session.

### 10.3 Immediate follow-up

- Resolve PR #5 only after its CI and review evidence are available.
- Use this main SHA as the next planning baseline.
- First document and test a type-aware Studio command contract for creating a Group Transform Track plus its initial Keyframe in one accepted Transaction; then add subsequent Keyframes and explicit preview/accept.
- Preserve Demo 001–004 as existing Ground Truth; do not generate another equivalent animation.
- Keep C R1-002 G1 separate. No formal G1 freeze artifacts were found on current main.
