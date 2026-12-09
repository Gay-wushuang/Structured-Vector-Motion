# CI_TEST-001 · A/B/C 测试覆盖矩阵

基线 `deef4dc`。**已有**表示仓库存在对应范围的可执行检查，**缺失**表示调查范围内未找到对应验收检查，**未知**表示输入、工具、远端运行或外部结果尚无证据。已有条目的具体运行结果见[基线报告](CI_BASELINE_REPORT.md)。

## 现有测试清单

下表逐个枚举 `tests/test_<模块>.py`。按主域计，A 有 23 个模块，B 有 41 个模块，C 的像素修复检查目前位于原型。共用 Core 门禁计在 A，副域表示复用关系。单元指向局部语义或校验，集成涉及多个边界，混合表示模块内两者兼有。表中测试均由当前 CI 的 `tests/` 发现命令覆盖。

| 主域 / 副域 | 层级 | 模块（省略 `test_` 与 `.py`） | 已有断言及直接复用范围 |
| --- | --- | --- | --- |
| A / B、C | 混合 | `golden_a`, `golden_b`, `operations`, `proposals`, `cli` | 共用 Core 守门。确定性、失效隔离、FINAL、结构身份、权限、原子性及 CLI 基线。直接跑原断言。 |
| A | 混合 | `svg_import_adapter`, `svg_renderer`, `geometry_backend`, `path_to_polygon_contract` | SVG 工件导入、拓扑/填充、显式容差、布尔及稳定输出。复用冻结 SVG 和 contract fixture。 |
| A | 混合 | `bitmap_trace_adapter`, `structured_trace_components`, `entity_reconciliation`, `opencv_analysis_adapter`, `component_promotion_adapter`, `structural_relations` | PNG 追踪、洞归属、重追踪身份、二值掩膜与证据、显式提升、正交关系。直接复用 Golden E–J。 |
| A | 集成 | `layerpeeler_output_adapter`, `layerd_output_adapter`, `pop_output_adapter`, `pop_real_runner_evidence`, `pop_structure_adapter`, `pop_group_candidates`, `pop_group_promotion`, `group_transform` | 快照绑定、POP 编辑性与冻结渲染对比、topmost 覆盖、候选弃权/显式提升、静态 Group。直接重放快照和原测试。 |
| B / A | 混合 | `pop_geometry_observations`, `svg_geometry_observations`, `raster_geometry_observations`, `geometry_correct_translation` | 几何观测与来源闭包、变换语义、退化和对称性弃权，覆盖已有 A→B 子链路。 |
| B | 混合 | `motion`, `motion_revision`, `motion_authoring`, `group_transform_motion`, `camera_motion`, `easing_motion`, `style_motion`, `demo_002_integrated_animation` | 采样/插值、相机、关键帧与 Revision、最小缓存失效与冻结帧。直接复用 017、023、025–027。 |
| B | 混合 | `temporal_correspondence`, `temporal_identity_promotion`, `temporal_motion_target_binding`, `observed_translation_motion`, `observed_similarity_motion`, `observed_translation_tracks`, `observed_scale_tracks`, `observed_rotation_tracks`, `observed_camera_tracks`, `camera_consensus`, `keyframe_candidate_inference` | 观测/身份/绑定/Track 权威边界、组件支持状态、相机一致性、stale 和重作者化。直接复用证据及反例。 |
| B / A | 集成 | `synthetic_motion_recovery`, `synthetic_camera_compensation`, `shared_camera_multi_object_recovery`, `repeated_frame_occurrences`, `sparse_observation_recovery`, `multi_gap_sparse_evidence`, `raster_recovery_acceptance`, `raster_camera_recovery`, `multi_object_raster_recovery` | 受控轨迹、共享相机、缺口端点、重复帧、原子拒绝与数值误差。直接复用 028–037 样例及已有误差门槛。 |
| B / C | 集成 | `video_ingestion`, `video_ingestion_hardening`, `video_recovery`, `phase1_demo` | 受控 AVI/FFV1 摄取、时序/派生摘要、恢复 12 Track、隔离编辑、失败发布。C 可直接复用摄取与溯源检查，C 像素修复另验。 |
| B / A | 混合 | `anchored_regeneration`, `editor_motion`, `editor_server`, `studio`, `armor_hardening` | 共用保护、编辑与服务入口回归；Studio 覆盖 SVG 导入、引导片段与受控视频编辑；Armor 覆盖输入绑定、未知判定和发布失败。 |

研究：`test_armor_validation.py`（A/B，7，单元/模拟集成，单列 CI）；`test_reconstruction.py`（A/B，5，混合）、`test_author_translation.py`（B，5，集成）、`viewer/test_viewer.py`（B，1，集成）可直接在研究作用域运行，后三个目前不在 CI。R1-001 合成修复和 R1-002 `motion selfcheck`（C 与 B→C）是可直接重放的原型检查，依赖外部工具，当前不在 CI。

来源：[测试目录](../../tests/) · [研究目录](../../research/studio-motion-reconstruction/) · [C 原型](../../prototype/video_restoration/)

## 覆盖缺口与未知项

| 域 | 验收目标 | 状态 | 可复用证据 / 缺口 |
| --- | --- | --- | --- |
| A | 灰度二值 Mask、连通域、孔洞、矢量/编辑往返 | 已有 | Golden E–J、SVG 和 Studio。 |
| A | 图层顺序、遮挡覆盖与候选状态 | 已有 | LayerPeeler/LayerD/POP 的受支持快照与 Q 链；图层口径依各 Adapter。 |
| A | 独立标注的统一跨域 Layer/Mask、误检漏检及坐标错配验收 | 缺失 | 可重用现有像素示例；需独立标注、坐标和角色 oracle。 |
| A | NPA 真实输出、未登记自然图像上的结构质量、现场浏览器操作验收 | 未知 | 缺真实输出或本轮复测证据。 |
| B | 身份、平移/旋转/缩放、Camera、真实观测与插值边界 | 已有 | R/S 链及 028–039。 |
| B | 遮挡、重复、缺口、诱饵、失败 | 已有（受控） | 稀疏/多缺口、重复 occurrence、研究重锚及 Armor；这些测试对失败的表达各有 profile。 |
| B | 对外 Failure Interval / Occlusion Evidence 独立 oracle 及误关联率 | 缺失 | 可复用受控反例与预期未知点；跨域状态映射待冻结。 |
| B | 自然视频泛化、真实 Armor 现场重放 | 未知 | 需匹配 SHA 的私有原片、运行环境及独立验收结果。 |
| C | 受控缺陷、闪烁、拖影、ROI 护栏、媒体完整解码 | 已有（原型） | 合成入口和 R1-002 自检；历史指标适用于旧 profile。 |
| C | 独立 M1–M4 oracle、S/H 全集、N0、漂移、正式媒体核验和双平台 CI | 缺失 | 可复用修复入口和旧 profile 开发样例；阈值、媒体标准、外部工具和用例需补齐。 |
| C | 正式 C 留出、真实片、跨平台通过情况 | 未知 | 无本次候选的正式结果。 |
| A→B | 证据到时序与可编辑 Track | 已有（子链） | POP、SVG、受控光栅、038/039。 |
| B→C | FINAL 导出接固定相机修复 | 已有（原型） | R1-002。`selfcheck` 可直接重放，B 的运动估计消费待实现。 |
| A→B→C | 同一来源，结构、运动提示、C 授权与媒体全链 | 缺失 | 现有两段分别回归。互通 profile、串联夹具及独立评分待补。 |

**直接复用**指运行原测试或原型命令、使用原有阈值和冻结输入，结果只覆盖原断言。**适配复用**指借用素材、哈希、参考值或失败场景，跨域映射和正式验收另有断言。历史产物支持基线追溯，正式签收需要同候选 SHA 的运行结果。
