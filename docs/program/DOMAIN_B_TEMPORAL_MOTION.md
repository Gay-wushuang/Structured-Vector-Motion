# B · 时序运动

SVM-DOC-002 · 策划验收草案。B 负责跨帧证据、身份、轨迹、关键帧候选和失败区间。实现范围见[能力矩阵](CAPABILITY_BASELINE_MATRIX.md#b-时序运动)。

```text
Video → Frame Observations → Object Correspondence → Temporal Identity
      → Motion Evidence → Track Candidates → Keyframe Candidates
```

Track Candidate 表示一个可审查的目标属性及其随时间的候选轨迹，可汇集运动证据和区间关键帧候选。当前 [spec/62](../../spec/62-keyframe-candidate-inference.md)产生的是区间级 Keyframe Candidates。现有 B 轨迹交付可复用经验证的 S0/S4 证据与已作者化 Track，统一的 Track Candidate 外部记录仍待策划决定。

## 对象持续追踪与缺失

| 概念 | 规则及现有路径 |
| --- | --- |
| 单帧 Object ID | 由 A 管理，仅在该帧 occurrence、生产者命名空间和对象局部 ID 的组合中有效。相同 PNG 摘要或局部编号可以出现多次。 |
| Object Correspondence | B 的 R0 用已冻结的 Primitive observations 比较几何、尺寸、颜色和位置等证据，产出 `SUPPORTED / UNCERTAIN / REJECTED` 配对候选。歧义或缺证据应保留在输出中。 |
| Temporal Identity | 明确接受的 R1 把实际 `(tick, observation_id)` 绑定到持久身份。由 B 管理。Document Entity 和 Group 需经独立授权的 Motion Target Binding 才成为运动作者目标。 |
| Lost Track / UNKNOWN | 在计划 tick 缺观察或观察不足时记录 `UNKNOWN`、原因和已知边界。观测状态与 R0/S4 候选置信等级分别记录。`UNKNOWN` 不提供姿态、位移或速度，零运动应有有效观测支持。 |
| Occlusion | 缺失原因可为已观察遮挡、出画、证据不足或未知，因果判断须有出处。spec/55 和 spec/61 有显式内部缺口政策，调用方声明计划与缺失；存在 `SUPPORTED` 端点桥时才可原子提升。同一身份的重复/跨版本策略冲突会拒绝。 |
| Re-identification | 受控再现可用显式缺口端点证据恢复同一 Temporal Identity。研究 Viewer 提供人工重锚审核。自动发现失踪原因、长时跨镜头或开放场景重识别尚无对应证据。 |
| Tracking Failure Interval | 共享草案用实际计划中首、末失败 tick（含端点）和缺失列表，保留前后可用观测及原因。研究原型已有 `unknown_tick_intervals_inclusive` 和条纹时间视图。原型结果须经验证才能用于业务消费。 |

依据 [R0](../../spec/35-temporal-correspondence.md)、[R1](../../spec/36-temporal-identity-promotion.md)、[目标绑定](../../spec/38-explicit-motion-target-binding.md)、[重复 occurrence](../../spec/53-repeated-frame-observation-occurrences.md)、[单缺口](../../spec/55-conservative-sparse-observations.md)、[多缺口](../../spec/61-r2-multi-gap-sparse-evidence.md)及[研究 Viewer](../../research/studio-motion-reconstruction/viewer/README.md)。

## 运动与编辑

- Translation 记录 dx/dy、帧端点和坐标空间。S0 验证位移证据。场景内相机补偿和几何正确平移使用明确的相机链、目标、Group origin 与局部姿态。Rotation 记录角度、正方向、参考坐标系及对称性歧义。Scale 记录正的等比缩放比，支持等级与旋转分开。证据应指明是表观运动、相机运动或补偿后的对象运动。[S0](../../spec/37-observed-translation-motion.md) · [S4](../../spec/41-geometry-aware-similarity-motion.md) · [几何平移](../../spec/52-geometry-correct-translation-authoring.md)
- Motion Track 表示某个已声明目标属性上的有序 Keyframe 和插值语义。普通 Keyframe 有稳定 ID、整数 tick 与值。Track/Keyframe 的创建、版本迁移及更新受原子事务保护，旧 Revision 可继续求值。[Motion](../../spec/21-motion-semantics.md) · [Motion Revision](../../spec/22-motion-revisions.md) · [Motion Authoring](../../spec/24-motion-authoring.md)
- spec/62 区间候选只覆盖 `translate.x/y` 与 `scale`，消费完整接受的 S0/S4 链。显式声明缺失时拒绝跨缺口候选。旋转有独立已实现的受控 Track 作者化。spec/55/61 在独立的缺口恢复路径中允许用端点约束作者化；求值插值只表示播放时采样，缺失 tick 仍保持无观测。[旋转作者化](../../spec/46-verified-observed-rotation-tracks.md) · [关键帧候选](../../spec/62-keyframe-candidate-inference.md)

## 独立验收

以 D1 验证固定来源、两个对象及相机，再用单/多缺口夹具和重现诱饵反例回归。Ground Truth 按 tick 给出对象姿态与可见性、身份连续关系和区间端点。报告关联率、身份切换和错误重连、平移/角度/缩放误差、区间漏报/误报及弃权率，阈值由策划冻结。交付同时包含轨迹、候选审查和失败区间可视化。C 只可消费带来源、坐标和置信边界的可选运动证据。[D1 冻结](../../spec/60-phase1-d1-freeze.md) · [门禁](SVM_QUALITY_GATES.md)。
