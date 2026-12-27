# SVM 团队导航

[项目首页](../README.md) · [贡献规则](../AGENTS.md) · [协作分工](program/OWNERSHIP_AND_RACI.md) · [待决事项](program/SVM_DECISION_LOG.md) · [当前 PR](https://github.com/Gay-wushuang/Structured-Vector-Motion/pulls)

这份导航用于上手和查找依据。实现范围以对应版本的代码、规范和测试为准。这里不批准路线、不分派人员，也不改变验收状态。

## 先在 Studio 改一处运动

在已安装项目依赖的仓库根目录运行 `python -m svm.studio --open`。Windows 也可双击 [start-studio.cmd](../start-studio.cmd)。安装选项见 [Studio 说明](../README.md#svm-studio)。切换工程前先保存需要保留的修改。

1. 点 **视频示例**。左侧原片和右侧 SVM 渲染共用播放位置。若只见一侧，点 **原片对照**。
2. 在时间轴找到 **对象组 1 · 位移 X**，点 Tick 12 的菱形关键帧。这个示例每秒 12 Tick，此处是第 1 秒。
3. 将右侧 **位移 X** 改为 `60`，点该属性旁的 **◆**。切换 **查看修改前** 和 **查看候选**，观察目标相对于原片的位移。
4. 点 **取消预览** 放弃尝试，或点 **接受修改** 生成新 Revision。用 **▶** 播放。焦点离开输入框和按钮后，可按空格播放或暂停，按 Ctrl+Z 撤销，按 Ctrl+Shift+Z 重做。
5. **保存工程** 下载可再次打开的 `.svm.json`，**导出 SVG** 保存当前时刻的画面。两者均使用已经接受的版本。会话内的撤销历史不会随工程一起保存。

| 接下来想试 | 操作与边界 |
| --- | --- |
| 从画面重建运动 | **重建片段 → 载入合成示例 → 确认创建新工程**。本机点选入口限定在受支持的无损 AVI/FFV1、平涂对象和连续平移区间。[研究说明](../research/studio-motion-reconstruction/README.md) |
| 给对象组建轨 | **打开工程** 选择 [Demo 001](../demo/001-group-motion/scene.svm.json)，选对象组 3，预览建立位移 X 轨道。[逐步操作](../README.md#create-a-group-transform-track) |
| 编辑外观和镜头 | 普通工程支持[数值透明度](technical/style-opacity-authoring-r8.md)和[保持式填色](technical/style-fill-authoring-r9.md)。用 [Demo 003](../demo/003-camera-punch/scene.svm.json) 试[相机轨道](technical/camera-motion-authoring-r10.md)。视频示例的来源相机轨道受保护。 |
| 看修复效果 | 打开 [C 原型左右对照视频](../prototype/video_restoration/evidence/r1-002/comparison.mp4) 和[运行清单](../prototype/video_restoration/evidence/r1-002/run-manifest.json)。这是独立原型的受控样本，Studio 的 SVG 导出只输出单帧。 |

## 在本机试用视频研究工具

| 目标 | 使用方法 | 交接边界 |
| --- | --- | --- |
| 导入短片，选层编辑 | 打开[自动分层](../research/auto-layers/README.md)，先用内置示例预览，再导入本地片段 | 分析不创建 Revision。只有显式接受才通过 ProposalAcceptor 建立独立工程。 |
| 逐帧检查或跨段改色 | 将 H.264 MP4 拖到 [start-vector-reel.cmd](../start-vector-reel.cmd)，按[操作说明](../research/auto-layers/REEL.md)检查命中帧和编辑范围 | 逐帧矢量序列使用独立工程格式。手动跨段选择不授予正式身份。 |
| 检查可疑变形 | 从[自动检查](../research/auto-layers/INSPECT.md)开始。持续数十帧的问题可试[结构记忆](../research/auto-layers/TRACKS.md)，在输出目录打开 `index.html` | 仅输出像素候选与诊断记录。疑似遮挡需人工复核，结果不进入正式工程。 |

三项通用入口均可在没有私有预设或模型权重的环境中运行。素材和生成的工程留在本机。专项测试命令见[复现说明](../research/auto-layers/README.md#命令行复现)。

## 三个领域如何协作

以盔甲短片为例，目标是让创作者选中一块甲片，确认它在不同帧中的位置，在时间轴改一次运动或外观，检查受影响的帧，再按授权修复局部画面。现有[盔甲验证](../research/studio-motion-reconstruction/README.md#on-device-armor-sample-validation)只验证限定片段的单块甲片平移。[Phase 1 演示](../examples/039-controlled-video-editable-svm/README.md)使用受控源。普通 MP4 自动拆层、跨遮挡持续追踪和修复导出尚未联通。

| 领域 | 团队交付与交接边界 | 从这里核对 |
| --- | --- | --- |
| [A 视觉结构](program/DOMAIN_A_VISUAL_STRUCTURE.md) | 给出单帧对象、掩膜、前景和背景、几何及图层候选。帧内编号只在对应观测中有效。 | [能力矩阵](visual-reconstruction/VISUAL_RECONSTRUCTION_CAPABILITY_MATRIX.md) · [接口缺口](visual-reconstruction/INTERFACE_GAP_REPORT.md) |
| [B 时序运动](program/DOMAIN_B_TEMPORAL_MOTION.md) | 核对跨帧的同一对象，输出运动证据、关键帧候选和失败区间。缺少观测时记录 UNKNOWN，身份提升与目标绑定须明确确认。 | [跨帧对应](../spec/35-temporal-correspondence.md) · [身份提升](../spec/36-temporal-identity-promotion.md) · [多缺口](../spec/61-r2-multi-gap-sparse-evidence.md) · [关键帧候选](../spec/62-keyframe-candidate-inference.md) |
| [C 视频修复](program/DOMAIN_C_VIDEO_RESTORATION.md) | 只修改明确授权区域，交付修复帧、同步对照、媒体和可复核清单。对象掩膜与运动提示本身不授予写入权限。 | [原型](../prototype/video_restoration/README.md) · [接入边界](c-video-repair/integration-boundary.md) · [验收草案](c-video-repair/acceptance-criteria-v0.1.md) |

三域可以用各自的样本和真值并行开发、独立验收。联调时先验证 A → B，再验证 B → C。按[跨域契约草案](program/CROSS_DOMAIN_INTERFACE_CONTRACT.md)核对来源、时间基、坐标系、缺失区间和授权。Phase 1 的 [D1](../spec/60-phase1-d1-freeze.md) 与 C 的 G1 分开判断。研究结果不能自行写入正式 Document。

## 按任务找代码与证据

| 任务 | 入口 |
| --- | --- |
| 维护 Studio | [浏览器界面](../editor/studio/) · [本地服务](../svm/studio.py) · [创作契约](technical/) · [分阶段审查](reviews/) |
| 修改核心语义 | 先读[不变量](../spec/01-invariants.md)与[系统边界](../spec/05-system-boundaries.md)，再核对 [Core](../svm/)、[Schema](../schema/)、[示例](../examples/)及[测试](../tests/)。外部候选通过已注册的 Change 和显式接受进入 Revision。 |
| 复现与回归 | [演示工程](../demo/) · [研究实验](../research/) · [原型](../prototype/) · [辅助工具](../tools/) · [CI 配置](../.github/workflows/ci.yml) · [远端运行](https://github.com/Gay-wushuang/Structured-Vector-Motion/actions) |
| 查范围与排期 | [项目规则](../AGENTS.md#program-scope-and-priorities) · [基线矩阵](program/CAPABILITY_BASELINE_MATRIX.md) · [路线草案](program/SVM_PROGRAM_ROADMAP.md) · [阶段记录](planning/) |

## 多人交接

[五条工作线](program/SVM_WORKSTREAMS.md)按职责划分。策划定范围和签收，文档维护契约与缺口，实施交付可重放结果，CI_TEST 独立复跑，REVIEW 核查证据与权限。具体人员以明确指派为准。历史派工文档保留当时的基线，当前合并状态查对应 PR 和目标分支。

提审时建议写清所属领域、负责人和独立复核人，列出基线与候选 SHA、涉及的路径、支持及拒绝的输入、重放命令、测试结果和未决限制。按[质量门禁草案](program/SVM_QUALITY_GATES.md)区分专项验证、跨域联调和策划签收。清理分支前核对未合并提交、关联 PR、其他工作树和留存证据。
