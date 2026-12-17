# SVM-A-R02 · PR #16 完整文件归属矩阵

基线、拆分单元、复验命令及禁止合并项见[范围报告](SVM-A-R02-pr16-scope.md)。Git 列 A 表示新增，M 表示修改。每行对应一条 Git 路径，组内为路径顺序。来源差异列标明相对 Aqua210/main 的 7 个末提交文件。其余行的内容均已在该 fork 的 main，可在目标 PR 中出现。

“可测”按能否脱离其他业务域运行或复核填写。“可验”标出最小签收单元，单个模块、报告或证据只随其单元签收。“接口”区分现有公开行为、域内格式、工具协议与拟议跨域契约。域列同时给出域内文件的主责。

## A · 视觉结构重建（39）

| Git | 路径 | 域 | 实际功能 | 共享设施 | 接口影响 | 跨域依赖 | 可测 | 可验 | 来源差异 |
|---|---|---|---|---|---|---|---|---|---|
| A | `docs/visual-reconstruction/DOCUMENTATION_CONSISTENCY_REPORT.md` | A | SVM-DOC-001 · 仓库文档一致性报告 | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `docs/visual-reconstruction/EDITABLE_SHAPE_SPEC.md` | A | DOC-05 · 可编辑形状 | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `docs/visual-reconstruction/FOREGROUND_BACKGROUND_LAYER_SPEC.md` | A | DOC-04 · 前景、背景和图层 | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `docs/visual-reconstruction/IMAGE_VECTORIZATION_SPEC.md` | A | DOC-02 · 图片矢量化 | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `docs/visual-reconstruction/INTERFACE_GAP_REPORT.md` | A | SVM-DOC-001 · 视觉重建接口缺口 | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `docs/visual-reconstruction/OBJECT_MASK_SPEC.md` | A | DOC-03 · 对象 Mask | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `docs/visual-reconstruction/VIDEO_FRAME_SPEC.md` | A | DOC-06 · 短视频帧与证据 | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `docs/visual-reconstruction/VISUAL_RECONSTRUCTION_CAPABILITY_MATRIX.md` | A | SVM-DOC-001 · 视觉结构重建专项能力矩阵 | 否 | 记录现状或拟议产物 | 无业务跨域依赖 | 文审 | 可单独文审 | 同 fork main |
| A | `prototype/mask_geometry/A-009.md` | A | A-009 · Mask Geometry 扩展验证 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/A-010.md` | A | A-010 · 真实视觉结构重建验证 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/A-011.md` | A | A-011 · 真实视觉结构与原生轮廓性能实验 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/A-012.md` | A | A-012 · A-011 缺陷补充与真实数据准入 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/A-013.1.md` | A | A-013.1 · 外部数据准入 Fail-Closed 修复 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 末提交 |
| A | `prototype/mask_geometry/A-013.md` | A | A-013 · Manifest Validator 安全加固 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/A-014.md` | A | A-014 · Mask → Geometry 几何完整性、生产者选择与回退 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 末提交 |
| A | `prototype/mask_geometry/README.md` | A | A-IMPLEMENTATION-008 · Mask → Geometry Reference Prototype | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 末提交 |
| A | `prototype/mask_geometry/data/a010/README.md` | A | A-010 人工标注数据说明 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/data/a010/annotations.json` | A | A-010 手工标注参考，仅供实验评估 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/data/a011/REAL_PHOTO_INTAKE.md` | A | A-011 真实照片与人工标注数据接入规范 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/data/a012/INTERNAL_ONLY_POLICY.md` | A | A-012 internal-only 数据与公开仓库策略 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/data/a012/external/.gitignore` | A | 内部 external 数据目录的 Git 排除规则 | 否 | 无 | 无 | Git 忽略规则核验 | 随内部数据政策 | 同 fork main |
| A | `prototype/mask_geometry/experiments_a009.py` | A | A-009 scratch experiments. All coordinates and selections are frame-local. | 否 | 域内原型 | 复用既有 SVM 几何或分析接口 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/experiments_a010.py` | A | A-010 naturalistic-scene and measurement experiments. | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/experiments_a011.py` | A | A-011 native-contour and large-mask performance experiments. | 否 | 域内原型 | 复用既有 SVM 几何或分析接口 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/experiments_a012.py` | A | A-012 defect fixes: binary validation, edge cases, RSS, and manifest checks. | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/experiments_a014.py` | A | A-014 geometry completeness, producer selection, fallback and scaling. | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 末提交 |
| A | `prototype/mask_geometry/fixtures.py` | A | Named positive and negative fixtures for the mask-geometry prototype. | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/manifest_validation.py` | A | Executable admission validator for real-photo manifests (A-012/A-013.1). | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 末提交 |
| A | `prototype/mask_geometry/mask_geometry.py` | A | Isolated Mask -> Geometry reference prototype. | 否 | 域内原型 | 复用既有 SVM 几何或分析接口 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/tests/test_a009.py` | A | Executable A-009 experiments; no accepted Document or persistent store. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/tests/test_a010.py` | A | Executable A-010 experiments; no accepted Document or persistent store. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/tests/test_a011.py` | A | Regression tests for the A-011 native-contour experiments. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/tests/test_a012.py` | A | Regression tests for A-012 binary validation, edge cases, RSS, and manifests. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/tests/test_a013.py` | A | A-013 negative tests: path admission, missing files and annotation leakage. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/tests/test_a013_1.py` | A | A-013.1 fail-closed admission, TOCTOU, status and completion-source tests. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `prototype/mask_geometry/tests/test_a013_1_review.py` | A | A-013.1 review follow-up: visible-mask SHA and completion-note admission. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 末提交 |
| A | `prototype/mask_geometry/tests/test_a014.py` | A | A-014 geometry completeness, selector, fallback and scaling tests. | 否 | 无 | 无业务跨域依赖 | 域内复验 | 随 A 实验 | 末提交 |
| A | `prototype/mask_geometry/tests/test_mask_geometry.py` | A | Independent tests for the isolated mask-geometry reference prototype. | 否 | 无 | 复用既有 SVM 几何或分析接口 | 域内复验 | 随 A 实验 | 同 fork main |
| A | `tools/acceptance/gt_a.py` | A | A 独立验收 CLI，委托 domain_main(A) | 否 | 验收工具内部 | 共用 GT 工具，无其他业务域 | 域内复验 | 随 A 域 GT | 同 fork main |

## B · 时序运动（23）

| Git | 路径 | 域 | 实际功能 | 共享设施 | 接口影响 | 跨域依赖 | 可测 | 可验 | 来源差异 |
|---|---|---|---|---|---|---|---|---|---|
| A | `docs/reviews/b-009-temporal-motion-acceptance-report.md` | B | B-009 · B 域时序运动开发集 / 验证集验收报告 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 B 专项 | 同 fork main |
| A | `docs/reviews/b-010-temporal-identity-acceptance-report.md` | B | B-010 · Temporal Identity 与遮挡恢复扩展验收 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 B 专项 | 同 fork main |
| A | `docs/reviews/b-010/failures.json` | B | B 的错配与恢复失败 occurrence 记录 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 B 专项 | 同 fork main |
| A | `docs/reviews/b-010/report-dev.json` | B | B-010 开发集逐项测量及候选绑定 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 B 专项 | 同 fork main |
| A | `docs/reviews/b-010/report-validation.json` | B | B-010 验证集逐项测量及候选绑定 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 B 专项 | 同 fork main |
| A | `docs/reviews/b-temporal-motion-task6-report.md` | B | B 领域任务 6 · Temporal Motion 实现与测试报告 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 B 专项 | 同 fork main |
| A | `svm/temporal_evidence.py` | B | 从显式计划、身份绑定和可见性声明构造遮挡、追踪失败、覆盖和弃权报告 | 否 | 新增可导入 B 模块，域内版本化报告 | 共享 canonical_bytes | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/bounds-only-insufficient-geometry.json` | B | B 独立观测夹具 · bounds-only-insufficient-geometry | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/brief-disappearance.json` | B | B 独立观测夹具 · brief-disappearance | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/identity-conflict.json` | B | B 独立观测夹具 · identity-conflict | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/non-uniform-sampling.json` | B | B 独立观测夹具 · non-uniform-sampling | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/normal-continuous-motion.json` | B | B 独立观测夹具 · normal-continuous-motion | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/occluded-reappearance.json` | B | B 独立观测夹具 · occluded-reappearance | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/repeated-content.json` | B | B 独立观测夹具 · repeated-content | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/rotation-scale-motion.json` | B | B 独立观测夹具 · rotation-scale-motion | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/similar-decoy-ambiguous.json` | B | B 独立观测夹具 · similar-decoy-ambiguous | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/fixtures/b_temporal_motion/unique-decoy-known-limitation.json` | B | B 独立观测夹具 · unique-decoy-known-limitation | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tests/test_b_temporal_motion.py` | B | 受控观测、显式身份与运动证据回归，含歧义、失配和拒绝路径 | 否 | 覆盖 B 证据接口 | B 夹具及既有 SVM 适配器/修订 | 域内复验 | 随 B 专项 | 同 fork main |
| A | `tools/acceptance/b_reviewed_inferences.json` | B | 固定 B 用例已审阅的对应 inference ID | 否 | 验收工具内部 | 共用 GT 工具，无其他业务域 | 域内复验 | 随 B 域 GT | 同 fork main |
| A | `tools/acceptance/b_scene.py` | B | 从受控光栅提取帧局部匿名几何，送入 R0 对应适配器 | 否 | 验收工具内部 | 共用 GT 工具，无其他业务域 | 域内复验 | 随 B 域 GT | 同 fork main |
| A | `tools/acceptance/b_scene_fixtures.py` | B | 构造分层不透明片段及供评分的独立 occurrence 真值表 | 否 | 验收工具内部 | 共用 GT 工具，无其他业务域 | 域内复验 | 随 B 域 GT | 同 fork main |
| A | `tools/acceptance/b_scores.py` | B | 对封存的 B 对应、身份及关键帧候选与独立真值评分 | 否 | 验收工具内部 | 共用 GT 工具，无其他业务域 | 域内复验 | 随 B 域 GT | 同 fork main |
| A | `tools/acceptance/gt_b.py` | B | B 独立验收 CLI，委托 domain_main(B) | 否 | 验收工具内部 | 共用 GT 工具，无其他业务域 | 域内复验 | 随 B 域 GT | 同 fork main |

## C · 视频修复（85）

| Git | 路径 | 域 | 实际功能 | 共享设施 | 接口影响 | 跨域依赖 | 可测 | 可验 | 来源差异 |
|---|---|---|---|---|---|---|---|---|---|
| A | `docs/reviews/c7-video-restoration-task7-report.md` | C | C 领域任务 7 · Video Restoration 独立实现与验收报告 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 C7（待修） | 同 fork main |
| A | `docs/reviews/review-c7-008/README.md` | C | REVIEW-C7-008 · Video Restoration 独立验证 | 否 | 无 | 无业务跨域依赖 | 文审 | 随 C7（待修） | 同 fork main |
| A | `docs/reviews/review-c7-008/additional-checks.txt` | C | 记录过期掩膜、畸形 Hint、非单位 tick 及重现性检查 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `docs/reviews/review-c7-008/environment.txt` | C | 历史复核 checkout、解释器及依赖 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `docs/reviews/review-c7-008/full-suite-c.txt` | C | 带媒体依赖的 C 解释器历史全仓日志 | 否 | 无 | 历史记录覆盖全仓 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `docs/reviews/review-c7-008/full-suite.txt` | C | 项目 venv 历史全仓日志，记录一次媒体跳过 | 否 | 无 | 历史记录覆盖全仓 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `docs/reviews/review-c7-008/reproduction.txt` | C | 六种修复场景的 CLI 命令与退出码 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `docs/reviews/review-c7-008/verification.json` | C | 独立像素、时间、媒体 SHA 及重跑比较 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/__init__.py` | C | 暴露 C7 包内运行和授权入口 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/__main__.py` | C | fixture/run 子命令、可选 mock Hint 和退出码 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/config.py` | C | 解析并校验修复、光度与 Hint 配置 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/donors.py` | C | 供体选择、一致性、平移对齐和光度处理 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/fixture.py` | C | 生成受控 RGB8、掩膜、独立真值及 mock Hint 变体 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/hints.py` | C | 校验 C 本地 sidecar，产生供体排除与对齐计划 | 否 | C 私有 mock profile | 无真实 B 输入 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/media7.py` | C | 编码三路 MP4，完整解码并核验时间与像素误差 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/pipeline.py` | C | 装载输入、签发授权、修复、前后对比、发布清单 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/regions.py` | C | 解释 ROI 和逐帧角色掩膜，生成授权并检查写像素 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/c7/util.py` | C | C7 专用 JSON 规范化、摘要、时间分数与掩膜工具 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/after.mp4` | C | 修复结果的有损编码 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/before.mp4` | C | 修复前 RGB 帧的有损编码 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/clean-reference-metrics.json` | C | 离线 clean reference 像素误差 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/comparison.mp4` | C | 同 PTS 左原始右修复的对照视频 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/config.json` | C | 该 C7 归档运行的修复配置 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/fixture.json` | C | 合成素材、种子与退化注入描述 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000000.png` | C | 原始无损 RGB8 帧，索引 0 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000001.png` | C | 原始无损 RGB8 帧，索引 1 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000002.png` | C | 原始无损 RGB8 帧，索引 2 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000003.png` | C | 原始无损 RGB8 帧，索引 3 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000004.png` | C | 原始无损 RGB8 帧，索引 4 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000005.png` | C | 原始无损 RGB8 帧，索引 5 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000006.png` | C | 原始无损 RGB8 帧，索引 6 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000007.png` | C | 原始无损 RGB8 帧，索引 7 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000008.png` | C | 原始无损 RGB8 帧，索引 8 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000009.png` | C | 原始无损 RGB8 帧，索引 9 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000010.png` | C | 原始无损 RGB8 帧，索引 10 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000011.png` | C | 原始无损 RGB8 帧，索引 11 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000012.png` | C | 原始无损 RGB8 帧，索引 12 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000013.png` | C | 原始无损 RGB8 帧，索引 13 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000014.png` | C | 原始无损 RGB8 帧，索引 14 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000015.png` | C | 原始无损 RGB8 帧，索引 15 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000016.png` | C | 原始无损 RGB8 帧，索引 16 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000017.png` | C | 原始无损 RGB8 帧，索引 17 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000018.png` | C | 原始无损 RGB8 帧，索引 18 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000019.png` | C | 原始无损 RGB8 帧，索引 19 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000020.png` | C | 原始无损 RGB8 帧，索引 20 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000021.png` | C | 原始无损 RGB8 帧，索引 21 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000022.png` | C | 原始无损 RGB8 帧，索引 22 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-original/000023.png` | C | 原始无损 RGB8 帧，索引 23 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000000.png` | C | 修复无损 RGB8 帧，索引 0 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000001.png` | C | 修复无损 RGB8 帧，索引 1 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000002.png` | C | 修复无损 RGB8 帧，索引 2 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000003.png` | C | 修复无损 RGB8 帧，索引 3 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000004.png` | C | 修复无损 RGB8 帧，索引 4 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000005.png` | C | 修复无损 RGB8 帧，索引 5 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000006.png` | C | 修复无损 RGB8 帧，索引 6 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000007.png` | C | 修复无损 RGB8 帧，索引 7 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000008.png` | C | 修复无损 RGB8 帧，索引 8 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000009.png` | C | 修复无损 RGB8 帧，索引 9 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000010.png` | C | 修复无损 RGB8 帧，索引 10 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000011.png` | C | 修复无损 RGB8 帧，索引 11 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000012.png` | C | 修复无损 RGB8 帧，索引 12 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000013.png` | C | 修复无损 RGB8 帧，索引 13 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000014.png` | C | 修复无损 RGB8 帧，索引 14 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000015.png` | C | 修复无损 RGB8 帧，索引 15 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000016.png` | C | 修复无损 RGB8 帧，索引 16 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000017.png` | C | 修复无损 RGB8 帧，索引 17 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000018.png` | C | 修复无损 RGB8 帧，索引 18 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000019.png` | C | 修复无损 RGB8 帧，索引 19 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000020.png` | C | 修复无损 RGB8 帧，索引 20 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000021.png` | C | 修复无损 RGB8 帧，索引 21 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000022.png` | C | 修复无损 RGB8 帧，索引 22 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/frames-repaired/000023.png` | C | 修复无损 RGB8 帧，索引 23 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/hint-matrix.json` | C | mock Hint 场景对照 | 否 | C 私有 mock profile | 无真实 B 输入 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/metrics.json` | C | 修复前后变化与时序指标 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/preview-after-tick-0008.png` | C | tick 8 的修复后预览 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/preview-before-tick-0008.png` | C | tick 8 的修复前预览 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/preview-comparison-tick-0008.png` | C | tick 8 的左右对照预览 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/run-manifest.json` | C | 修复运行、授权及逐帧状态记录 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/run.log` | C | C7 归档运行摘要日志 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/summary.json` | C | C7 受控样本与复现结果摘要 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/test-report.txt` | C | C7 专项测试历史结果 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/valid-motion-hints.json` | C | C 自有 mock 供体运动提示输入 | 否 | C 私有 mock profile | 无真实 B 输入 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `prototype/video_restoration/evidence/c7/video-export-manifest.json` | C | 三支 MP4 的摘要、源时间与解码验证记录 | 否 | 无 | 无业务跨域依赖 | 证据核对 | 随 C7（待修） | 同 fork main |
| A | `tests/test_c7_video_restoration.py` | C | 六种 Hint 场景、授权写域、时间、对齐及媒体解码 | 否 | 域内原型 | 无业务跨域依赖 | 域内复验 | 随 C7（待修） | 同 fork main |
| A | `tools/acceptance/gt_c.py` | C | C 独立验收 CLI，委托 domain_main(C)，使用既有 C 修复路径 | 否 | 验收工具内部 | 共用 GT 工具，无其他业务域 | 域内复验 | 随 C 域 GT | 同 fork main |

## 共享 · SVG 导入边界（2）

| Git | 路径 | 域 | 实际功能 | 共享设施 | 接口影响 | 跨域依赖 | 可测 | 可验 | 来源差异 |
|---|---|---|---|---|---|---|---|---|---|
| M | `svm/adapters/svg_import.py` | SVG | 在 XML 树解析前用 Expat 声明处理器拒绝 DTD/实体，修正仅检查前 1024 字节的行为 | 是 | 既有 SVG Adapter 的输入接受行为 | 共享 Artifact/Proposal | 独立 SVG 套件 | 单独审查导入边界 | 同 fork main |
| M | `tests/test_svg_import_adapter.py` | SVG | 导入 Adapter 既有套件新增声明拒绝与注释字面文本兼容性回归 | 是 | 既有 SVG Adapter 的输入接受行为 | 共享 Artifact/Proposal | 独立 SVG 套件 | 单独审查导入边界 | 同 fork main |

## 共享 · CI（2）

| Git | 路径 | 域 | 实际功能 | 共享设施 | 接口影响 | 跨域依赖 | 可测 | 可验 | 来源差异 |
|---|---|---|---|---|---|---|---|---|---|
| M | `.github/workflows/ci.yml` | CI | 共享四平台矩阵在主套件后单跑 A 原型，失败上传 tee 日志 | 是 | CI 步骤与日志 | 执行主 tests 和 A 测试树 | 四格 runner 复验 | 随 CI 矩阵 | 同 fork main |
| A | `docs/reviews/ci-011-a-domain-actions-report.md` | CI | CI-011-F · A 域原型测试四平台 CI 最终签收 | 是 | CI 步骤与日志 | 执行主 tests 和 A 测试树 | 四格 runner 复验 | 随 CI 矩阵 | 同 fork main |

## 共享 · 验收工具及回归（17）

| Git | 路径 | 域 | 实际功能 | 共享设施 | 接口影响 | 跨域依赖 | 可测 | 可验 | 来源差异 |
|---|---|---|---|---|---|---|---|---|---|
| A | `docs/reviews/ci-010-candidate-binding-security-fix.md` | GT | CI-010 · CandidateBinding 安全修复报告 | 共用文档 | 工具 CLI 的候选绑定 | 共用 GT 工具 | 文审核对回归 | 随工具专项 | 同 fork main |
| A | `tests/test_acceptance_binding.py` | GT | 校验 Git HEAD、脏树、显式 SHA 和两阶段绑定 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tests/test_acceptance_fixtures.py` | GT | 校验 fixture 内容哈希、分集不重叠、禁止 holdout、B 观测隔离 | 是 | 内部测试工具协议 | 含域专属分支，见拆分表 | 按域用例/分支 | 共用部分及相关域分签 | 同 fork main |
| A | `tests/test_acceptance_pipeline.py` | GT | A/B PRODUCE 与 SCORE、B 负控、篡改与跨域汇总 | 是 | 内部测试工具协议 | 含域专属分支，见拆分表 | 按域用例/分支 | 共用部分及相关域分签 | 同 fork main |
| A | `tests/test_acceptance_scoring.py` | GT | 共用状态机与 C 掩膜像素、阈值未批准时的评分 | 是 | 内部测试工具协议 | 含域专属分支，见拆分表 | 按域用例/分支 | 共用部分及相关域分签 | 同 fork main |
| A | `tools/__init__.py` | GT | 工具包命名空间标记 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tools/acceptance/__init__.py` | GT | 工具包命名空间标记 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tools/acceptance/cli.py` | GT | 验收工具 CLI 参数、候选绑定、阶段选择与退出码 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tools/acceptance/fixtures.py` | GT | 生成 dev/validation 封存数据，各域分别构造输入及离线真值 | 是 | 内部测试工具协议 | 含域专属分支，见拆分表 | 按域用例/分支 | 共用部分及相关域分签 | 同 fork main |
| A | `tools/acceptance/maskops.py` | GT | 评分侧独立像素集合、拓扑与边界运算 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tools/acceptance/pngio.py` | GT | 夹具及评分用确定性 PNG 编解码 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tools/acceptance/producers.py` | GT | 按域分派与产生产品，A 调 OpenCV/Promotion，B 调现有运动适配器，C 调既有 repair | 是 | 内部测试工具协议 | 含域专属分支，见拆分表 | 按域用例/分支 | 共用部分及相关域分签 | 同 fork main |
| A | `tools/acceptance/scorers.py` | GT | 按域读封存产品与真值，计算 A 拓扑、B 对应和运动、C 像素与媒体指标 | 是 | 内部测试工具协议 | 含域专属分支，见拆分表 | 按域用例/分支 | 共用部分及相关域分签 | 同 fork main |
| A | `tools/acceptance/stages.py` | GT | 编排 PRODUCE/SCORE，隔离真值，校验文件、候选和产物绑定 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tools/acceptance/status.py` | GT | 证据等级、测量状态与聚合门槛 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |
| A | `tools/acceptance/summary.py` | GT | 校验 A/B/C 报告候选一致性后汇总 | 是 | 内部测试工具协议 | 读取同 SHA 三域报告 | 可用假报告单测 | 工具可验；集成另验 | 同 fork main |
| A | `tools/acceptance/util.py` | GT | 工具侧候选、manifest、路径、哈希及环境记录 | 是 | 内部测试工具协议 | 共用测试设施 | 域内复验 | 随工具专项 | 同 fork main |

## 共享 · 策划与接口草案（14）

| Git | 路径 | 域 | 实际功能 | 共享设施 | 接口影响 | 跨域依赖 | 可测 | 可验 | 来源差异 |
|---|---|---|---|---|---|---|---|---|---|
| A | `docs/planning/DOC-003C-gray8-rgb8-common-frame-mapping.md` | DOC | DOC-003C · Gray8 / RGB8 共源帧映射技术决策提案 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/planning/PLANNING-008-p1-interface-freeze-p3-readiness.md` | DOC | PLANNING-008 · P1 接口冻结与 P3 就绪决策准备 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/program/ABC_TEST_COVERAGE_MATRIX.md` | DOC | CI_TEST-001 · A/B/C 测试覆盖矩阵 | 共用文档 | 测试规划 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/program/CI_BASELINE_REPORT.md` | DOC | CI_TEST-001 · SVM 测试基线调查 | 共用文档 | 测试规划 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/program/DOC-003D-ground-truth-holdout-acceptance-thresholds.md` | DOC | DOC-003D · A/B/C Ground Truth、留出集与验收阈值测试设计 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/program/GROUND_TRUTH_TEST_PLAN.md` | DOC | CI_TEST-001 · A/B/C 独立 Ground Truth 测试计划 | 共用文档 | 测试规划 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/program/INTEGRATION_TEST_PLAN.md` | DOC | CI_TEST-001 · A→B→C 跨领域测试计划 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/reviews/DOC-003B-motion-hint-video-restoration.md` | DOC | DOC-003B · Motion Hint → Video Restoration | 共用文档 | 涉及待审约定 | 引用 B/C | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/reviews/DOC-009-planning-008-decision-review.md` | DOC | DOC-009 · PLANNING-008 决策材料核对报告 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/reviews/DOC-010-planning-008-decision-system-revision.md` | DOC | DOC-010 · PLANNING-008 决策体系修订报告 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/reviews/DOC-010R-independent-review.md` | DOC | DOC-010R · 决策体系独立审查报告 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/reviews/DOC-010S-planning-008-decision-system-revision.md` | DOC | DOC-010S · PLANNING-008 决策体系修订报告 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/reviews/DOC-011-planning-008-evidence-baseline-update.md` | DOC | DOC-011 · PLANNING-008 决策体系证据基线更新 | 共用文档 | 涉及待审约定 | 引用多域材料 | 文审 | 仅文档审议 | 同 fork main |
| A | `docs/visual-reconstruction/DOC-003A-mask-geometry-motion-observation.md` | DOC | DOC-003A · Mask → Geometry → Motion Observation | 共用文档 | 记录现状或拟议产物 | 引用 A/B | 文审 | 仅文档审议 | 同 fork main |
