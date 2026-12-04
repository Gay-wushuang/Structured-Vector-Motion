# SVM 工程工作线

SVM-DOC-002 · 策划验收草案。A/B/C 定义研发领域。以下五条工作线定义跨领域协作职责，领域负责人对领域交付负责，人员覆盖由策划线确认。REVIEW 由可独立评估相应产物的人承担。

| 工作线 | 主要产出 | 交接条件 |
| --- | --- | --- |
| PROJECT PLANNING | 章程、路线、优先级、接口决议、阶段验收 | 记录负责角色、影响范围、适用版本、基线 SHA 和验收结论 |
| DOCUMENTATION | 能力矩阵、领域文档、统一契约、决策与缺口记录 | 可回查规范、实现和测试；草案与冻结接口有明确标识 |
| IMPLEMENTATION | A/B/C 各自的实现、适配入口、复现配置与诊断 | 在本领域受支持输入上可执行，提供正反例及相应工件来源 |
| CI_TEST | 专项测试、共享契约测试、A → B → C 集成与回归 | 固定候选 SHA、依赖、样本和运行结果，保存失败记录 |
| REVIEW | 架构、算法、数据、权限、质量及集成审查 | 核对对应证据、测试边界及限制，提交可签收结论或待整改项 |

各领域负责人负责定义支持域、提供 Ground Truth、确认交付与消费约定的技术可行性。实施者编写领域实现，CI_TEST 独立复核，REVIEW 给出审查结论，策划作最终决策。[责任分配](OWNERSHIP_AND_RACI.md) · [阶段安排](SVM_PROGRAM_ROADMAP.md)

现有 [Motion 策划](../planning/motion-studio-next-slice.md)、[C 五线分派](../planning/video-repair-v0-dispatch.md)及 [R3 审查](../reviews/r3-001-pr4-post-merge.md)可追溯各自切片与技术背景。全项目优先级在[新路线](SVM_PROGRAM_ROADMAP.md)获批后统一维护。
