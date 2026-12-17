# SVM-DOC-001 · 仓库文档一致性报告

2026-12-02 · DOCUMENTATION 草案。基线为本地 `main` 的 `7c1cde91e04c21691c9e10f300cf416f8da1970a`，跟踪 `origin/main`。任务开始时工作区干净。以实际源码、测试断言及样例对照文档。已有 [A 领域总览](../program/DOMAIN_A_VISUAL_STRUCTURE.md)、[工程能力基线](../program/CAPABILITY_BASELINE_MATRIX.md)及[跨域契约](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md)继续作为项目入口，DOC-001 补充可追溯的 A 专题说明。

## DOC-01 · Sources of truth

AGENTS 的列表序号与 Spec 文件编号不同。列表覆盖 Spec 00、01、05–44，其中编号 25 有两份规范。Spec 02、03、04 虽存在，也未列在该段。Spec 04 开头明确引用 Spec 52，对固定原点 Group 组合、显式绑定、预览纯度、原子接受和旧位移证据给出覆盖说明。Spec 52 有独立测试，运动采样语义仍取既有版本。[AGENTS.md#sources-of-truth](../../AGENTS.md#sources-of-truth) · [spec/02-document-format-v0.1.md](../../spec/02-document-format-v0.1.md) · [spec/03-adapter-proposal-boundary.md](../../spec/03-adapter-proposal-boundary.md) · [spec/04-invariant-coverage.md](../../spec/04-invariant-coverage.md)

| Spec | 内容 | 在仓库 | 列于 Sources of truth | 可执行依据 |
| --- | --- | --- | --- | --- |
| [spec/45-svg-geometry-observations.md](../../spec/45-svg-geometry-observations.md) | 非对称 SVG 几何地标 | 是 | 否 | [tests/test_svg_geometry_observations.py](../../tests/test_svg_geometry_observations.py) |
| [spec/46-verified-observed-rotation-tracks.md](../../spec/46-verified-observed-rotation-tracks.md) | 旋转 Track 创建 | 是 | 否 | [tests/test_observed_rotation_tracks.py](../../tests/test_observed_rotation_tracks.py) |
| [spec/47-observed-rotation-track-reauthoring.md](../../spec/47-observed-rotation-track-reauthoring.md) | 旋转 Track 显式重写 | 是 | 否 | [tests/test_observed_rotation_tracks.py](../../tests/test_observed_rotation_tracks.py) |
| [spec/48-synthetic-motion-recovery.md](../../spec/48-synthetic-motion-recovery.md) | 合成运动恢复 | 是 | 否 | [tests/test_synthetic_motion_recovery.py](../../tests/test_synthetic_motion_recovery.py) |
| [spec/49-synthetic-camera-compensation.md](../../spec/49-synthetic-camera-compensation.md) | 合成相机补偿 | 是 | 否 | [tests/test_synthetic_camera_compensation.py](../../tests/test_synthetic_camera_compensation.py) |
| [spec/50-observed-camera-tracks.md](../../spec/50-observed-camera-tracks.md) | 已验证 Camera Track 作者化 | 是 | 否 | [tests/test_observed_camera_tracks.py](../../tests/test_observed_camera_tracks.py) |
| [spec/51-shared-camera-multi-object-recovery.md](../../spec/51-shared-camera-multi-object-recovery.md) | 共享相机多目标恢复 | 是 | 否 | [tests/test_shared_camera_multi_object_recovery.py](../../tests/test_shared_camera_multi_object_recovery.py) |
| [spec/52-geometry-correct-translation-authoring.md](../../spec/52-geometry-correct-translation-authoring.md) | 固定枢轴下正确的 Group 位移 | 是 | 否 | [tests/test_geometry_correct_translation.py](../../tests/test_geometry_correct_translation.py) |

AGENTS 的正文还未把 Spec 53–62 纳入 Sources of truth。其历史路线称重追踪匹配器为 v0.2，当前规范与实现固定为 `svm-multifeature-greedy@0.3`。建议把 45–52 纳入有针对性的规范索引，并按子系统登记相关后续 Spec。与 [DOC-002 AGENTS 提案](../program/AGENTS_UPDATE_PROPOSAL.md)一并评审，保留历史描述和现行规范的区分。[AGENTS.md#near-term-roadmap](../../AGENTS.md#near-term-roadmap) · [spec/15-entity-reconciliation.md#matching-v03](../../spec/15-entity-reconciliation.md#matching-v03) · [svm/adapters/bitmap_reconcile.py](../../svm/adapters/bitmap_reconcile.py)

## README 与当前入口

| 检查项 | 核对结果 | 建议文档修订 |
| --- | --- | --- |
| Editor | Studio、导入 SVG、矩形/椭圆拖拽、数值/关键帧、原生保存和 SVG 当前帧导出有实现。开发章节结尾称项目 “not yet an editor”，与本页开头及 Studio 测试冲突。旧 Motion Editor 与 Studio 是不同入口。[README.md#svm-studio](../../README.md#svm-studio) · [README.md#development](../../README.md#development) · [svm/studio.py](../../svm/studio.py) · [tests/test_studio.py](../../tests/test_studio.py) · [tests/test_editor_motion.py](../../tests/test_editor_motion.py) | 将结尾改为能力边界说明，列两入口及各自真实可编辑范围。 |
| Video | README 开头正确列出 039 对照、显式引导平移及本地盔甲研究。缺少可单独调用的 S11D 入口和输入限制。[README.md#svm-studio](../../README.md#svm-studio) · [svm/cli.py](../../svm/cli.py) · [spec/59-deterministic-video-frame-ingestion.md](../../spec/59-deterministic-video-frame-ingestion.md) · [tests/test_video_ingestion.py](../../tests/test_video_ingestion.py) | 增加摄取、D1 和研究路径索引。把 AVI/FFV1、二值、整数时间、显式选择与只读证据边界写入摘要。 |
| Bitmap Trace | PNG→显式 `CreatePath → PathToPolygon`、可选 GPL-2.0-or-later `potracer`、重追踪预览和接受均准确。多组件表述需补充「顶层 contour tree」口径，避免把孔洞里的填充岛按连通域另计。[README.md#deterministic-bitmap-trace](../../README.md#deterministic-bitmap-trace) · [spec/13-bitmap-trace-adapter.md](../../spec/13-bitmap-trace-adapter.md) · [spec/14-structured-trace-components.md](../../spec/14-structured-trace-components.md) · [tests/test_structured_trace_components.py](../../tests/test_structured_trace_components.py) | 补不透明 PNG 和大小限制，并明确嵌套岛、matcher 版本及范围。 |
| POP | README 缺少 POP 导入、覆盖和显式 Group 提升的能力入口。仓库有冻结真实 continuation 复跑记录、适配器与测试。[README.md](../../README.md) · [spec/26-pop-output-adapter.md](../../spec/26-pop-output-adapter.md) · [spec/27-pop-structure-reconciliation.md](../../spec/27-pop-structure-reconciliation.md) · [spec/28-conservative-group-candidates.md](../../spec/28-conservative-group-candidates.md) · [spec/29-explicit-group-promotion.md](../../spec/29-explicit-group-promotion.md) · [tests/test_pop_real_runner_evidence.py](../../tests/test_pop_real_runner_evidence.py) | 说明输入是 Operation-Prefix Continuation 快照，列出矩形/椭圆回放、覆盖证据与 Group 提升条件。 |
| LayerPeeler | README 对固定外部快照、清单版本和经 SVG 子集生成可渲染结构的描述与实现吻合。[README.md#layerpeeler-research-output](../../README.md#layerpeeler-research-output) · [spec/19-layerpeeler-output-adapter.md](../../spec/19-layerpeeler-output-adapter.md) · [svm/adapters/layerpeeler_output.py](../../svm/adapters/layerpeeler_output.py) · [tests/test_layerpeeler_output_adapter.py](../../tests/test_layerpeeler_output_adapter.py) | 保持边界，补 `source_layer` 的顺序语义和按层追溯入口。 |
| LayerD | README 正确把 RGBA、分类与提取顺序归为证据，接受得到中性非渲染 Region。[README.md#layerd-raster-layer-evidence](../../README.md#layerd-raster-layer-evidence) · [spec/20-layerd-output-adapter.md](../../spec/20-layerd-output-adapter.md) · [svm/adapters/layerd_output.py](../../svm/adapters/layerd_output.py) · [tests/test_layerd_output_adapter.py](../../tests/test_layerd_output_adapter.py) | 可补充规范 RGBA8 filter-0、关闭 OCR 和固定分类策略。 |

## Schema、示例与既有文档

- Document Format v0.1 对当前参考实现给出规范，同时仍是公开冻结前的开发草案。Schema 已有 `structural_relations`、`temporal_identities`、`motion_target_bindings` 等接受后记录。视频与分析工件采用各适配器的独立契约。DOC-001 的建议接口需独立评审。[README.md](../../README.md) · [spec/02-document-format-v0.1.md](../../spec/02-document-format-v0.1.md) · [schema/svm-document-v0.1.schema.json](../../schema/svm-document-v0.1.schema.json)
- 受控 D1 与通用 JSON Schema 有可验证差异。将本地已存在的 D1 recovered Document（规范化 SHA-256 为 `e18a3af9054161a3c72b021df2e81522bde428543425dd256944b469bf42484a`，与 Spec 60 冻结记录一致）交给仓库 Schema 的 Draft 2020-12 校验器，发现旋转、缩放、Camera Track provenance 与该 Schema 的 translation 专用形状不符，另有两条 Entity 缺 Schema 必填的 `name`。Studio 支持经快照验证的 D1 比较入口，CLI 通用文件入口先走 Schema。另用等结构的内存字段探针确认 Spec 62 `KeyframeCandidateTrack` 的类型和作者化版本也被 Schema 拒绝，而运行时明确识别该类型。建议在兼容任务中集中处理，保持运行时验证与通用互换的能力说明区分。[Spec 60](../../spec/60-phase1-d1-freeze.md) · [Spec 62](../../spec/62-keyframe-candidate-inference.md) · [Schema](../../schema/svm-document-v0.1.schema.json) · [Studio](../../svm/studio.py) · [CLI](../../svm/cli.py) · [Motion](../../svm/motion.py)
- 039 说 OpenCV 版本不匹配只警告，当前 `_decode` 强制 wheel `4.14.0.94` 和 runtime `4.14.0`，任一不符都会抛出错误。039 的 “Nothing is inferred from pixels” 应限定为角色、选择器与绑定来自配置；轮廓和运动证据仍由像素导出。[examples/039-controlled-video-editable-svm/README.md](../../examples/039-controlled-video-editable-svm/README.md) · [svm/video_ingestion.py](../../svm/video_ingestion.py) · [svm/recovery_orchestration.py](../../svm/recovery_orchestration.py) · [spec/56-controlled-raster-observations.md](../../spec/56-controlled-raster-observations.md) · [spec/59-deterministic-video-frame-ingestion.md](../../spec/59-deterministic-video-frame-ingestion.md) · [spec/60-phase1-d1-freeze.md](../../spec/60-phase1-d1-freeze.md)
- 项目 A 总览和矩阵记录既有范围。DOC-001 细化专题和缺口，路线仍按策划审议流程处理。示例的验证覆盖以仓库内测试和现有成果为证据。本轮执行文档校验，未重跑算法/媒体测试。配套入口见[专项矩阵](VISUAL_RECONSTRUCTION_CAPABILITY_MATRIX.md)和[接口缺口](INTERFACE_GAP_REPORT.md)。

## 复核状态

本轮对源码入口、规范文本、示例和测试引用做仓库内交叉核对。当前会话没有可调用的 Trae CN DeepSeek-V4.1-Flash，指定的独立复核待策划安排。
