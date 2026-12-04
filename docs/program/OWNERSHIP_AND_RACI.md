# 领域归属与 RACI

SVM-DOC-002 · 角色草案。R 执行，A 对该行最终负责，C 咨询，I 知会，— 无常设职责。每行一个 A。A 栏中的字母是 RACI 记号，DA、DB、DC 分别指三个领域负责人。表按角色分配，人员名单待确认。

| 工作事项 | 策划 | DA | DB | DC | 文档 | 实施 | CI_TEST | REVIEW |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 全项目范围、优先级、接口决议 | A/R | C | C | C | R | C | C | C |
| A 空间结构、Demo 与真值 | I | A | C | C | C | R | C | C |
| B 跨帧身份、运动、Demo 与真值 | I | C | A | C | C | R | C | C |
| C 像素修复、导出、Demo 与真值 | I | C | C | A | C | R | C | C |
| 来源、记录、数据规范和文档维护 | C | C | C | C | A/R | C | C | C |
| 专项及跨域测试执行与证据归档 | I | C | C | C | C | C | A/R | C |
| A → B → C 集成实施 | A | C | C | C | C | R | R | C |
| 架构、算法、数据与集成审查 | I | C | C | C | C | C | C | A/R |
| 阶段验收、AGENTS.md 更新批准 | A/R | C | C | C | R | I | C | C |

A 拥有单帧几何、Mask、Layer Candidate 和单帧 Object Identity。B 拥有跨帧 Temporal Identity、运动、遮挡和跟踪失败记录。C 拥有修复授权、像素结果、输出媒体及导出清单。媒体摄取与共享公共字段由策划决策，接入实现由对应消费领域承担。责任不改变 [Artifact / Proposal / Revision 权限边界](../../spec/05-system-boundaries.md)。[跨域契约](CROSS_DOMAIN_INTERFACE_CONTRACT.md) · [五条工作线](SVM_WORKSTREAMS.md)
