# C · 视频修复

SVM-DOC-002 · 策划验收草案。延续 [C 需求](../c-video-repair/requirements-v0.1.md)、[管线契约](../c-video-repair/pipeline-contract-v0.1.md)、[接入边界](../c-video-repair/integration-boundary.md)及[验收标准](../c-video-repair/acceptance-criteria-v0.1.md)。这些文件使用的 A/B 是 C 内部样本规格，分别指受控合成与 SVM Motion 来源。本项目的 Domain A/B 是研发领域。本文采用「合成样本」「Motion 样本」指 C 的两种来源。

```text
Video → Frame Analysis → Repair Region → Restoration → Temporal Consistency
      → Rendering → Export
```

## 数据与操作

| 阶段 | 输入、输出和当前边界 |
| --- | --- |
| Frame Analysis | 对受控源建立帧索引、精确展示时间和色彩/像素 profile。当前实际修复入口读取 RGB8 PNG 序列和显式 Mask。正式受限 MP4 摄取属于 C 专题契约草案。 |
| Repair Region / Repair Mask | C 绑定每帧授权 ROI、修复对象的区域/Mask、静态参考与供体规则。原型角色为 `roi`、`stable`、`ghost`、`defect`，后两者互斥且位于 ROI，`stable` 在 ROI 外仅提供估计。A 的对象 Mask 和 B 的运动证据可用于建议区域，写入许可须由 C 显式确认。 |
| Local Repair / Inpainting | 原型以多帧同坐标的静态背景观测填补小型内部单连通缺陷。邻域和供体不足时保留像素并记录拒绝。可复用此受限时域填补。通用空间/时空 Inpainting 尚无实现证据。 |
| Flicker Suppression | 从固定稳定样本估计相对整段中位背景的加性 RGB 偏移，且仅在授权 ROI 内应用；证据不足、持久变化和越限触发弃权。 |
| Ghosting Reduction | 在显式拖影区按同坐标的背景供体候选和局部保真条件替换；支持不足可为部分结果。 |
| Appearance Stabilization | 当前光度校正能改善受控注入闪烁造成的外观不稳，已有目标内部和运动边缘度量。SVM Motion 样本仍保留旋转和缩放带来的真实变化。一般对象级外观估计、漂移校正和帧对齐待实现。 |
| Temporal Consistency / Frame Alignment | 对照、评分和媒体导出锁定源索引与 PTS；原型只采用固定相机同坐标供体。移动相机/对象空间配准需另立 profile，消费 B 时须复核参考系、时间区间、可见性与误差。 |
| Rendering | 可从授权 Document 的确切 Revision 按 tick 获取当前 FINAL 的 SVG，外部固定版本 resvg 光栅化为 RGB8。R1-002 实现受控的 Motion 来源。C 修复阶段只读取降质源帧、掩膜及配置。 |
| Before / After Comparison | 输出同尺寸、同索引/PTS 的无损输入及修复帧；对照视频左原始右修复。离线 clean reference 只由评分/验证读取。 |
| Export / Export Manifest | 原型输出静音 H.264 `yuv420p` MP4，并用 ffprobe 检查和完整解码比对。记录源、掩膜、配置、版本、逐帧报告、媒体与校验状态。正式命名、完整契约字段、原子发布和独立 CI 验收依 C 草案签收推进。 |

实现见 [repair.py](../../prototype/video_restoration/repair.py)、[sequence.py](../../prototype/video_restoration/sequence.py)、[motion.py](../../prototype/video_restoration/motion.py)、[media.py](../../prototype/video_restoration/media.py)和[历史自检](../../prototype/video_restoration/evidence/r1-002/logs/selfcheck.log)。

## 修复与结构编辑

C 的写域是独立派生媒体包。原媒体保留可重取的不可变快照和摘要。像素修复不改变 SVM Entity、Geometry、Render Stack、Track 或 Revision。若将来需要结构编辑，必须另立任务并通过 Core 的已注册 Change 和 Proposal/Revision 边界。C 的 `partial` 修复可以伴随 `verified` 媒体，导出成功不能授予修复合格。依据 [C 接入边界](../c-video-repair/integration-boundary.md)及[原型发布](../../prototype/video_restoration/demo.py)。

## 独立验收

使用已有合成样本与 R1-002 作为开发复现证据，再冻结独立留出集及评估口径。Ground Truth 含 clean reference、退化类型/帧和强度、评估区域及授权范围。检查局部误差、闪烁、拖影、外观稳定、运动边缘与对齐、掩膜外不变（无损帧）、输入 SHA、重复运行、完整解码和前后同步。先确认 C 专题草案的阈值和媒体环境，再开展正式验收。[C 指标与护栏](../c-video-repair/acceptance-criteria-v0.1.md) · [跨域契约](CROSS_DOMAIN_INTERFACE_CONTRACT.md)
