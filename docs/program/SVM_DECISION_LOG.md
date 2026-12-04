# SVM 决策日志

SVM-DOC-002 · 2026-12-02 · 策划验收草案。记录范围决策、已存在的工程约束和需要策划表决的提案。验收时补录决定、适用版本/提交、依据和影响条目。

| 编号 | 状态 | 决定与依据 |
| --- | --- | --- |
| DOC-001 | 已由任务说明确认 | 项目采用 A 视觉结构重建、B 时序运动、C 视频修复三个独立可集成领域。旧 5–10 秒作者 Demo 转为历史切片。各域各自定义 Demo、真值和验收。见[新路线](SVM_PROGRAM_ROADMAP.md)。 |
| DOC-002 | 现有约束 | Core Invariants、Artifact / Proposal / Revision 权限、测试与编码和原子 Schema 变更要求继续适用。见 [AGENTS](../../AGENTS.md)、[格式](../../spec/02-document-format-v0.1.md)及 [README](../../README.md)。 |
| DOC-003 | 待策划决定 | 批准 P0/P1、路线的优先级地位、五线 RACI 以及 [AGENTS 建议](AGENTS_UPDATE_PROPOSAL.md)。命名具体责任人时单独确认。影响全仓调度。 |
| DOC-004 | 待策划决定 | P3 选哪一段共同素材及哪个媒体 profile。建议保留同一来源的可核验二值灰度与 RGB8 派生表示。若要统一摄取，须确认容器、codec、色彩、时间/PTS 和版本范围。依据 [S11D](../../spec/59-deterministic-video-frame-ingestion.md)及 [C 管线](../c-video-repair/pipeline-contract-v0.1.md)。 |
| DOC-005 | 待策划决定 | 冻结 Mask 交换类型、原点与映射、Layer Candidate 和单帧 Object ID。决定 POP 行程、LayerD alpha 是否纳入首期。依据 [A 说明](DOMAIN_A_VISUAL_STRUCTURE.md)。 |
| DOC-006 | 待策划决定 | 冻结 Track/Keyframe Candidate、Occlusion Evidence 和 Failure Interval 的状态及边界。确认研究 UNKNOWN、人工重锚、spec/55/61 证据各自允许的用途，以及 B 运动提示对 C 的消费和弃权规则。依据 [B 说明](DOMAIN_B_TEMPORAL_MOTION.md)和[跨域契约](CROSS_DOMAIN_INTERFACE_CONTRACT.md)。 |
| DOC-007 | 待策划决定 | 确认 C 正式契约的 G1 评审、摄取/导出清单及独立验收 profile，决定是否批准移动相机空间配准立项。选定 C 运行环境和 CI 覆盖。依据 [C 说明](DOMAIN_C_VIDEO_RESTORATION.md)和 [C 专项验收](../c-video-repair/acceptance-criteria-v0.1.md)。 |
| DOC-008 | 待策划决定 | 为三个领域分别冻结 Demo、独立真值、测量口径和通过阈值。确认 CI_TEST 与 REVIEW 对同候选提交的证据、最低平台覆盖与最终签收顺序。依据[项目门禁](SVM_QUALITY_GATES.md)。 |

策划审阅后在对应行记录批准范围、负责角色、验收结果及生效提交。
