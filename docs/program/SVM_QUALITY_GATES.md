# SVM 工程质量门禁

SVM-DOC-002 · 草案。当前仓库 CI 固定 Ubuntu/Windows × Python 3.11/3.12，执行 Ruff format、Ruff lint、Pyright、全量 unittest、单列 Armor 研究测试和 CLI smoke。C 专项以及跨三域媒体验收目前没有对应 job。[当前 CI](../../.github/workflows/ci.yml) · [开发依赖](../../pyproject.toml) · [Core 测试要求](../../AGENTS.md#testing-requirements)

| 门禁 | 必须具备的证据 | 主执行与签收 |
| --- | --- | --- |
| P0 基线 | 分支及 SHA、工作区状态、逐项仓库证据、已知限制与当前保护规则 | DOCUMENTATION 整理，REVIEW 核查，策划确认 |
| P1 契约 | 核对版本、所有者、坐标和时间、丢失状态、数据授权；冻结首个互通 profile 和独立真值规则 | DOCUMENTATION 与三域/CI_TEST/REVIEW 复核，策划决定 |
| P2 各域专项 | 同候选 SHA 的专项命令、正反例、冻结逻辑与指标、产物及摘要；保持 Golden A/B 与 Proposal 权限回归 | IMPLEMENTATION 供证，CI_TEST 执行，REVIEW 审查 |
| P3 集成 | 同一来源可验证联接；A Mask/Layer、B 轨迹与失败、C 受控修复和媒体；验证数据拒绝与隔离 | CI_TEST 执行，三域复核，REVIEW 审查 |
| P4 端到端 | 三域独立 Demo 与完整集成各自通过；保存来源、版本、运行结果、限制和可播放产物；策划签收 | REVIEW 给出独立结论，PROJECT PLANNING 签收 |

## P2 专项证据

- **A** 用标注掩膜/区域、图层顺序和几何真值检查掩膜一致性、连通域与孔洞、SVG 输出和原生编辑往返。检查错误编码/坐标和无证据候选。已有 Golden E/F 与 OpenCV 精确证据可作首期回归。[Trace 测试](../../tests/test_structured_trace_components.py) · [Mask 测试](../../tests/test_opencv_analysis_adapter.py)
- **B** 复核对象匹配及身份切换、dx/dy、角度、缩放、轨迹与关键帧、失败区间和明确弃权。覆盖重复像素、不规则采样、遮挡/诱饵、未观测端点、冲突身份和 stale Proposal。指标须区分实际观测和插值。[视频恢复](../../tests/test_video_recovery.py) · [多缺口](../../tests/test_multi_gap_sparse_evidence.py) · [候选](../../tests/test_keyframe_candidate_inference.py)
- **C** 在隔离留出集上记录局部修复、静态亮度闪烁、拖影残差、外观、边缘及运动保真。无损帧核对授权外变化为零、源 SHA 保持、前后对齐。完整解码每路视频并核对 PTS、色彩/编码和左右半幅内容。原型自检和 G1–G3 细则可供复用，正式验收用获批版本和阈值。[C 专项验收](../c-video-repair/acceptance-criteria-v0.1.md) · [历史自检](../../prototype/video_restoration/evidence/r1-002/logs/selfcheck.log)

## P3 最小反例

相同帧字节对应两个 occurrence、局部 Object ID 重用、错误哈希/媒体类型、错误时基或非整数 tick、颜色或样点约定不符、缺 Mask、遮挡及不支持的估计、过期 Motion Target Binding、运动提示越过修复 ROI、损坏导出和中断发布。校验在使用或发布之前完成。必测失败不得被旧输出或局部成功覆盖。正常链路核查可追溯的原始媒体、帧、推断、授权和独立派生结果。[跨域契约](CROSS_DOMAIN_INTERFACE_CONTRACT.md) · [Proposal 边界](../../spec/03-adapter-proposal-boundary.md)

## 记录与判定

每次记录代码/契约/测试 SHA、工具环境、输入与产物摘要、运行命令、阈值、结果和未运行项目。测试通过、部分结果、阻塞与整改分别报告。Ground Truth 对运行时隔离，测试阈值和样本在正式运行前确定。既有工程门禁按仓库 AGENTS 与对应规范执行。独立域 Demo 和跨域验收的阈值待策划冻结。[决策日志](SVM_DECISION_LOG.md)
