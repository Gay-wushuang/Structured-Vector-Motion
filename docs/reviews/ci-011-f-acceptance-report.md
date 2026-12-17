# SVM-CI-011-F · A 域最终候选 CI 验收报告

**R05 核验日期为 2026-12-06。A-013.1 与 A-014 的候选四平台 CI 均为 `NOT_RUN`，A 域正式签收仍为 `BLOCKED`。** 两份独立复审已经完成，均要求修订。仓库最新的 CI #17 有四份可核对的 job 日志，均绑定另一提交。本文供审查线复核。

## 候选、远端与独立复审

| 对象 | 完整 commit SHA | 本轮核实结果 |
| --- | --- | --- |
| Aqua210 远端 main | `a72b9962e78b6b1abbf3d0f188f5b6ac14f5056b` | `git ls-remote --heads origin` 实查；该 SHA 的 push run 为 [CI #15](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47314294625) |
| A-013.1 最终送审候选 | `fdac46f100ca3bff4b90aca42740ff312c4deeab` | R03 以此 SHA 独立检出，结论 **RETURN FOR REVISION**。该对象可经远端分支头 `282bcb1` 到达；无精确 SHA 的 CI |
| A-014 最终送审候选 | `7d9de1cb8bf71e00e7031fa910dee16659c5ca02` | R04 以此 SHA 独立检出，结论 **RETURN FOR REVISION**。本地 `codex/a014-geometry-acceptance` 指向此提交，直接父提交为 A-013.1 候选；无精确 SHA 的 CI |
| 远端 `codex/a-013.1-a-014` | `cbf74d2494b2107aff4e89366d7672d7844ed2de` | 该 SHA 的运行是 [CI #16](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47367910727)，早于两份复审的候选 |
| 远端 `codex/a0131-review-fix` | `282bcb1fe7be38c784f0551d0c37ab5fb2baa3a4` | 最新 [CI #17](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47483149403) 实际 checkout。相对 `fdac46f` 仅新增两份 CI 文档；与 `7d9de1c` 为同父的不同提交 |

R03 在 A-013.1 的授权与来源核验、NTFS ADS 等方面仍发现准入缺口。R04 对 A-014 的 native fallback、阈值依据和性能可复现性要求修订。两份本地复审有各自的测试记录；此表中的 `NOT_RUN` 专指 GitHub Actions 候选矩阵。[R03 独立复审](../../../SVM-A-R03-A013.1-review/SVM-A-R03-report.md) · [R04 独立复审](../../../SVM-A-R04/A-014-independent-review.md)

## 两个最终候选的四平台结果

下列每格涵盖主测试、A 域原型测试、Armor、Ruff format、Ruff lint、Pyright 和媒体完整解码。已按完整 SHA 分别查询 workflow 配置的 `push` 和 `pull_request` 事件，两候选各自的两类查询均返回空列表。

| 平台 | Python | A-013.1 · `fdac46f100ca3bff4b90aca42740ff312c4deeab` | A-014 · `7d9de1cb8bf71e00e7031fa910dee16659c5ca02` |
| --- | --- | --- | --- |
| Ubuntu | 3.11 | NOT_RUN | NOT_RUN |
| Ubuntu | 3.12 | NOT_RUN | NOT_RUN |
| Windows | 3.11 | NOT_RUN | NOT_RUN |
| Windows | 3.12 | NOT_RUN | NOT_RUN |

以上八个候选与平台组合均无 workflow run ID、无 job ID。各项测试的总数、通过数、失败数和跳过数均为 **N/A**，跳过原因也为 **N/A**。没有 runner 输出可用于判断媒体依赖或失败原因，也没有候选失败日志 artifact。[A-013.1 精确 SHA 查询](https://api.github.com/repos/Aqua210/Structured-Vector-Motion/actions/runs?head_sha=fdac46f100ca3bff4b90aca42740ff312c4deeab) · [A-014 精确 SHA 查询](https://api.github.com/repos/Aqua210/Structured-Vector-Motion/actions/runs?head_sha=7d9de1cb8bf71e00e7031fa910dee16659c5ca02)

## 最新实际运行：CI #17，仅归属其 checkout SHA

以下四行共同绑定完整 SHA **`282bcb1fe7be38c784f0551d0c37ab5fb2baa3a4`**、workflow run ID **`47483149403`**。已重新核对仓库 Actions 列表、该 SHA 的 push run、各 job 的 checkout SHA、测试摘要及步骤结论。三个测试列均按 **总数 / 通过 / 失败或错误 / 跳过** 记录。最后一列依次为 Ruff format、Ruff lint、Pyright。[仓库运行列表](https://github.com/Aqua210/Structured-Vector-Motion/actions) · [CI #17](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47483149403)

| 平台 | Python | Job ID 与日志 | 主测试 | A 域 | Armor | format / lint / Pyright |
| --- | --- | --- | --- | --- | --- | --- |
| Ubuntu | 3.11 | [145558549720](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47483149403/job/145558549720) | 573 / 572 / 0 / 1 | 137 / 137 / 0 / 0 | 7 / 7 / 0 / 0 | 成功 / 成功 / 成功 |
| Ubuntu | 3.12 | [145558549354](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47483149403/job/145558549354) | 573 / 572 / 0 / 1 | 137 / 137 / 0 / 0 | 7 / 7 / 0 / 0 | 成功 / 成功 / 成功 |
| Windows | 3.11 | [145558549682](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47483149403/job/145558549682) | 573 / 572 / 0 / 1 | 137 / 137 / 0 / 0 | 7 / 7 / 0 / 0 | 成功 / 成功 / 成功 |
| Windows | 3.12 | [145558549660](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47483149403/job/145558549660) | 573 / 572 / 0 / 1 | 137 / 137 / 0 / 0 | 7 / 7 / 0 / 0 | 成功 / 成功 / 成功 |

**媒体解码。** 每个 job 唯一跳过的测试都是 `test_c7_video_restoration.C7RestorationTests.test_exported_video_fully_decodes`，日志原因为 `FFmpeg/PyAV media tools unavailable`。同一用例在四个环境各跳过一次，均未计入通过。A 域与 Armor 均无失败或跳过。四组 A 域失败日志上传步骤因条件不成立而跳过，run 的 artifact 数为 0。[CI #17 artifacts](https://api.github.com/repos/Aqua210/Structured-Vector-Motion/actions/runs/47483149403/artifacts)

## 历史差异与待复核项

- [CI-011-F 首次四平台签收](ci-011-a-domain-actions-report.md)与[其独立复核](ci-011-f-review.md)对应 `70a401f817551cbeee7cfc160e476dbdc32c354d` 的 [CI #14](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336)，当时各组 A 域 87 项。#17 各组实际为 137 项。两个 run 均有各自的 C7 解码跳过记录。
- 上一版最终验收报告中“独立复审尚未完成、远端只有旧分支、Actions 查询受限”的描述已更新。本轮直接取得了 R03、R04、远端引用，以及 #17 的运行记录。两份复审的退修结论和两候选的 CI 缺口分别保留。
- **未完成测试清单**：两个候选在四个平台的主测试、A 域、Armor、Ruff format、Ruff lint、Pyright、C7 媒体解码，以及 workflow 中的 CLI、Golden、OpenCV、结构关系检查，均缺少同 SHA 的 Actions 记录。#17 自身仍缺少四个平台的 C7 完整解码通过记录。后续整改若产生新 SHA，复审与 CI 均须按新 SHA 重新绑定。

本轮仅更新本报告，未触发远端 workflow，未推送或合并。等待审查线复核。
