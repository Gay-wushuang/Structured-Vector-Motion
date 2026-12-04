# SVM 工程章程

SVM-DOC-002 · 2026-12-02 · DOCUMENTATION 草案，交 PROJECT PLANNING 验收。适用仓库为 Aqua210 / Structured-Vector-Motion。

## 项目任务

SVM 在保留确定性、非破坏性 2D 构造计算内核的基础上开展三个独立、可集成的视觉媒体研发领域。各领域可用自身的冻结输入独立演示和验收。跨域集成交换可追溯的数据，接收方依据版本、输入能力和授权决定能否使用。

| 领域 | 负责 | 最小交付 |
| --- | --- | --- |
| [A 视觉结构重建](DOMAIN_A_VISUAL_STRUCTURE.md) | 单帧对象、区域、前景/背景、掩膜、几何、候选层、可编辑形状 | 一张图片到 SVG / Primitive；短视频的逐帧 Mask / Layer Candidates |
| [B 时序运动](DOMAIN_B_TEMPORAL_MOTION.md) | 跨帧关联、持久身份、丢失与重新出现、遮挡证据、平移/旋转/等比缩放 | 短视频运动轨迹、Motion / Keyframe Candidates、带可视化的 Tracking Failure Intervals |
| [C 视频修复](DOMAIN_C_VIDEO_RESTORATION.md) | 像素修复、闪烁与拖影改善、外观及帧间一致性、渲染和导出 | 受控视频、同步前后对照、可导出结果和可复核清单 |

## 内核与工程边界

延续 Core 的 validate → evaluate → 不可变内容寻址输出 → 上游变更 → 仅失效依赖闭包 → 惰性重算及实体身份保持。Document 是构造意图的交换边界。Revision Store、运行时缓存和 Editor State 各有独立职责。Artifact 保存外部输入和派生证据。对已接受 Document 的修改经显式 Proposal、已注册 Change、原子 Transaction 和新 Revision。C 产出的修复媒体保留为独立工件，原媒体可单独寻址和复核。依据[内核模型](../../spec/00-svm-core-model.md)、[不变量](../../spec/01-invariants.md)、[提案边界](../../spec/03-adapter-proposal-boundary.md)与[系统边界](../../spec/05-system-boundaries.md)。

## 计划与验收

旧 5–10 秒 Ground Truth Demo 属于历史 Motion 作者演示。各领域分别定义 Demo、Ground Truth、受支持输入和验收阈值。[新路线草案](SVM_PROGRAM_ROADMAP.md)拟作为获批后的项目优先级来源。实施现状以[能力矩阵](CAPABILITY_BASELINE_MATRIX.md)为基线，交换条款见[跨域契约](CROSS_DOMAIN_INTERFACE_CONTRACT.md)，分工和签收见 [RACI](OWNERSHIP_AND_RACI.md)与[质量门禁](SVM_QUALITY_GATES.md)。
