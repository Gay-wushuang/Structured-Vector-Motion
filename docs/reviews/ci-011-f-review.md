# SVM-CI-011-F-REVIEW · 策划线交接

**CI PASS WITH CONDITIONS**

2026-12-05 独立复核。签收范围为候选 `70a401f817551cbeee7cfc160e476dbdc32c354d` 的 GitHub Actions CI #14。按该 SHA 查询 push 事件得到 run `47267967336`，四个 job 的 checkout 日志均打印同一完整 SHA，与 CI-011-F 报告一致。最终报告收录于后续文档提交 `a72b996`；本次比较代码和测试时使用了运行候选及其父提交。此结论仅覆盖该候选。[原报告](ci-011-a-domain-actions-report.md) · [实际运行](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336)

| 实际任务与日志 | 主测试通过 / 跳过 / 失败或错误 | A 域通过 / 跳过 / 失败或错误 | 其中 A-013 通过 | Armor 通过 |
| --- | ---: | ---: | ---: | ---: |
| [Ubuntu 3.11](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213538) | 572 / 1 / 0 | 87 / 0 / 0 | 20 | 7 |
| [Ubuntu 3.12](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213165) | 572 / 1 / 0 | 87 / 0 / 0 | 20 | 7 |
| [Windows 3.11](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213623) | 572 / 1 / 0 | 87 / 0 / 0 | 20 | 7 |
| [Windows 3.12](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213556) | 572 / 1 / 0 | 87 / 0 / 0 | 20 | 7 |

**签收条件。** 每组主测试均为 `Ran 573 tests`、`OK (skipped=1)`。同一条 C7 用例 `test_exported_video_fully_decodes` 在四个任务中均因 `FFmpeg/PyAV media tools unavailable` 被跳过。本候选的媒体完整解码仍缺少通过证据。策划线应保留此项为跳过；如需将其签为通过，须取得同一候选在具备依赖的环境中实际执行该用例的成功记录。[候选测试条件](https://github.com/Aqua210/Structured-Vector-Motion/blob/70a401f817551cbeee7cfc160e476dbdc32c354d/tests/test_c7_video_restoration.py#L296)

**A 域执行证据。** 四份日志均有 A 域独立 discovery 的 87 项结果，各含 20 条 A-013 的 `ok` 记录。两个 Windows 任务的仓库内和外部目录链接逃逸用例均实际通过；日志未记录使用原生 symlink 或 junction 回退，不能单独确认各分支覆盖。报告中的各组计数和主测试、A 域耗时均与日志一致。[链接创建逻辑](https://github.com/Aqua210/Structured-Vector-Motion/blob/70a401f817551cbeee7cfc160e476dbdc32c354d/prototype/mask_geometry/tests/test_a013.py#L302-L331)

**步骤与测试完整性。** 对比父提交 `29675244270e112a1e7134b83744b8ff15e9e4aa`，既有测试文件无修改或删除，候选新增 A-013 测试文件。原 22 个 workflow 步骤内容和顺序均保留，四组均执行成功。新增 A 域步骤成功，条件失败日志上传步骤在每组均跳过，run 有 0 个 artifact。上传步骤未计入测试通过数或测试跳过数。[提交差异](https://github.com/Aqua210/Structured-Vector-Motion/compare/29675244270e112a1e7134b83744b8ff15e9e4aa...70a401f817551cbeee7cfc160e476dbdc32c354d) · [运行 artifacts](https://api.github.com/repos/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/artifacts)
