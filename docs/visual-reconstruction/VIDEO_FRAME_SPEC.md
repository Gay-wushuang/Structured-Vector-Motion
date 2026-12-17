# DOC-06 · 短视频帧与证据

SVM-DOC-001 · 专题草案。A 交付单帧空间观测，B 管理跨帧身份与运动。版别、交换字段和权限以[项目跨域契约](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md)的后续批准为准。

```text
AVI ReferenceArtifact → S11D ingest → PNG Frame Artifact + occurrence manifest
                     → OpenCV Frame Mask / analysis → 显式选择成分
                     → ordered-landmark Object Observation → R0 correspondence
                     → 显式 R1 Temporal Identity → S0/S4 Motion Evidence
                     → Motion Target Binding → Proposal → 原生 Tracks / SVG frames
```

## 从视频到帧

- S11D 的 Video Artifact 是一条完整 RIFF AVI 的不可变字节，最多 32 MiB，一路 FFV1 视频、精确 CFR、无音频与丢帧。上限 256 帧、单帧 16 megapixels、总解码 256 million pixels。用固定 OpenCV wheel `4.14.0.94`、runtime `4.14.0`、`CAP_FFMPEG` 顺序解码和校验，包括未选择的帧。异常拒绝整个输入。[spec/59-deterministic-video-frame-ingestion.md](../../spec/59-deterministic-video-frame-ingestion.md) · [svm/video_ingestion.py](../../svm/video_ingestion.py) · [tests/test_video_ingestion.py](../../tests/test_video_ingestion.py)
- Frame Artifact 是规范化的 0/255 不透明灰度 PNG，源像素已是精确黑白（灰度或三通道相等）。编码器与 Binary Mask 共用，摄取保持原极性，前景由后续分析策略确定。Frame Mask 是对某次帧观测执行阈值和极性策略的派生工件，连通域及选择另有分析证明。[对象 Mask](OBJECT_MASK_SPEC.md) · [spec/16-opencv-artifact-analysis.md](../../spec/16-opencv-artifact-analysis.md) · [spec/56-controlled-raster-observations.md](../../spec/56-controlled-raster-observations.md)
- 视频 manifest 持有源引用、`frame_index`、约分有理 `source_timestamp`、整数 `tick`、`raster_artifact_id` 和 `occurrence_id`。索引 0 起始且显式抽样保留源索引，`tick = frame_index / source_fps × ticks_per_second`，不能精确映射则拒绝。帧像素可复用同一 Blob；不同 occurrence 和 tick 有自己的观测。保留 manifest 和工件字节以复核来源。[spec/53-repeated-frame-observation-occurrences.md](../../spec/53-repeated-frame-observation-occurrences.md) · [spec/59-deterministic-video-frame-ingestion.md](../../spec/59-deterministic-video-frame-ingestion.md) · [examples/038-controlled-video-ingestion/README.md](../../examples/038-controlled-video-ingestion/README.md)
- `svm ingest-video` 接收路径、重复 `--frame-index`、`--ticks-per-second`、可选 `--source-fps` 精确断言及新 `--output-directory`。产出 `source.avi`、`frame-manifest.json` 和按摘要命名的 PNG。摄取可单独运行。[svm/cli.py](../../svm/cli.py) · [tests/test_video_ingestion_hardening.py](../../tests/test_video_ingestion_hardening.py)

## 从观测到可编辑运动

| 阶段 | 产出及约束 |
| --- | --- |
| Object Observation | 受控光栅 Adapter 需要两个递增 tick 及精确成分选择器，只对满足单无洞轮廓、面积和地标条件的成分生成 ordered landmarks。局部 ID 属于单次分析。像素采样采用整数样点，不混用 POP 半像素中心。[spec/56-controlled-raster-observations.md](../../spec/56-controlled-raster-observations.md) · [svm/adapters/raster_geometry_observations.py](../../svm/adapters/raster_geometry_observations.py) |
| Temporal Correspondence / Identity | R0 针对冻结观测输出双帧关联的 `SUPPORTED / UNCERTAIN / REJECTED` 证据；R1 单独选择并验证可支持的配对，将实际 tick 与 observation ID 绑定到 Temporal Identity。一个选中成分或同字节帧不授予跨帧身份。[spec/35-temporal-correspondence.md](../../spec/35-temporal-correspondence.md) · [spec/36-temporal-identity-promotion.md](../../spec/36-temporal-identity-promotion.md) · [tests/test_temporal_identity_promotion.py](../../tests/test_temporal_identity_promotion.py) |
| Motion Evidence | S0 验证 bounds-center 位移；S4 从有序非歧义地标拟合旋转/正等比尺度与位移，各项可弃权。POP 的真实几何观测来源是续写生成的矩形和椭圆，受控视频来自独立光栅策略。[spec/37-observed-translation-motion.md](../../spec/37-observed-translation-motion.md) · [spec/41-geometry-aware-similarity-motion.md](../../spec/41-geometry-aware-similarity-motion.md) · [spec/42-pop-geometry-observations.md](../../spec/42-pop-geometry-observations.md) · [spec/56-controlled-raster-observations.md](../../spec/56-controlled-raster-observations.md) |
| Track authoring | S1 显式绑定 Temporal Identity 和目标 Group；S2/S3 创建或替换受信 translation Track，S5A/S5B 单独创建或替换 Scale。旋转另有专门作者化。以上需要接受与完整证据。[spec/38-explicit-motion-target-binding.md](../../spec/38-explicit-motion-target-binding.md) · [spec/39-verified-observed-translation-tracks.md](../../spec/39-verified-observed-translation-tracks.md) · [spec/40-observed-translation-track-reauthoring.md](../../spec/40-observed-translation-track-reauthoring.md) · [spec/43-verified-observed-scale-tracks.md](../../spec/43-verified-observed-scale-tracks.md) · [spec/44-observed-scale-track-reauthoring.md](../../spec/44-observed-scale-track-reauthoring.md) · [spec/46-verified-observed-rotation-tracks.md](../../spec/46-verified-observed-rotation-tracks.md) |
| Fixed-origin translation | Spec 52 用 S4 地标质心、旋转与尺度重构相似变换；有 Camera 时验证补偿证据并重建世界变换，再换算到持有固定 origin 的 Group 绝对 x/y。R0/S0 仍保存观测位移，初始配准、目标和基准由调用方声明。此路径只创建 Track。[spec/52-geometry-correct-translation-authoring.md](../../spec/52-geometry-correct-translation-authoring.md) · [tests/test_geometry_correct_translation.py](../../tests/test_geometry_correct_translation.py) |
| Layer Candidates | 当前能传递逐帧 Mask、组件分析、显式地标及来源引用。逐帧 Layer Candidate 的统一产物、前后景角色和顺序映射仍需独立版本定义。[图层专题](FOREGROUND_BACKGROUND_LAYER_SPEC.md) · [接口缺口](INTERFACE_GAP_REPORT.md) |

## 正式证据、演示与研究

D1 使用检查入库 AVI，经 S11D、显式角色/组件选择、R0/R1、S0/S4、相机共识补偿和目标绑定，形成两个目标和 Camera 的 12 条 Track，接受一次 Keyframe 编辑并重渲 SVG。绑定和选择由配置提供。源视频、manifest、帧、恢复和编辑快照、渲染及 report 共同组成包。该路径验证受控输入和已注册变更；通用追踪和遮挡恢复未纳入 D1。[examples/039-controlled-video-editable-svm/README.md](../../examples/039-controlled-video-editable-svm/README.md) · [spec/60-phase1-d1-freeze.md](../../spec/60-phase1-d1-freeze.md) · [svm/phase1_demo.py](../../svm/phase1_demo.py) · [tests/test_phase1_demo.py](../../tests/test_phase1_demo.py)

研究跟踪器输出标记 `experimental-only-not-svm-evidence` 的候选 JSON，含实际 OBSERVED/UNKNOWN、假设及失败区间。Viewer 支持预览、当前帧 SVG 与人工重锚。明确选择且经过原片重放、结果验证和 Proposal 接受的片段可形成矩形和位移 Track；其源字节和研究分类保留，作者化本身不授予 R1 身份。盔甲本地样例为另一受限研究路径。[research/studio-motion-reconstruction/README.md](../../research/studio-motion-reconstruction/README.md) · [research/studio-motion-reconstruction/run.py](../../research/studio-motion-reconstruction/run.py) · [research/studio-motion-reconstruction/viewer/README.md](../../research/studio-motion-reconstruction/viewer/README.md) · [research/studio-motion-reconstruction/author_translation.py](../../research/studio-motion-reconstruction/author_translation.py) · [research/studio-motion-reconstruction/test_author_translation.py](../../research/studio-motion-reconstruction/test_author_translation.py)

D1 在其受控入口中有运行时与回读证据。通用 interchange Schema 与部分恢复 Track provenance 尚未同步；走通 Studio 专用入口的结果应按对应 profile 说明可移植性。[一致性报告](DOCUMENTATION_CONSISTENCY_REPORT.md#schema示例与既有文档) · [svm/studio.py](../../svm/studio.py) · [schema/svm-document-v0.1.schema.json](../../schema/svm-document-v0.1.schema.json)
