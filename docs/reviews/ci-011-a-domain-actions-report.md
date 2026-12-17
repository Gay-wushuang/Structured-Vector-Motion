# CI-011-F · A 域原型测试四平台 CI 最终签收

2026-12-04，提交 `70a401f817551cbeee7cfc160e476dbdc32c354d` 的 CI #14 已完成。四个矩阵任务均为 `success`，每组都执行了主测试和独立的 A 域原型测试。以下计数取自该次 GitHub Actions 的逐任务日志。[Run 47267967336](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336)

## 四组实测结果

测试列依次为 **通过 / 跳过 / 失败或错误**。A-013 是 A 域的子集，耗时单位为秒。

| 矩阵任务与日志 | Job 结论 | 主测试（573 项） | A 域原型（87 项） | 其中 A-013（20 项） | 主测试 / A 域耗时 |
| --- | --- | ---: | ---: | ---: | ---: |
| [ubuntu Python 3.11](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213538) | success | 572 / 1 / 0 | 87 / 0 / 0 | 20 / 0 / 0 | 452.293 / 30.888 |
| [ubuntu Python 3.12](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213165) | success | 572 / 1 / 0 | 87 / 0 / 0 | 20 / 0 / 0 | 421.193 / 28.848 |
| [windows Python 3.11](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213623) | success | 572 / 1 / 0 | 87 / 0 / 0 | 20 / 0 / 0 | 708.641 / 52.308 |
| [windows Python 3.12](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/job/144823213556) | success | 572 / 1 / 0 | 87 / 0 / 0 | 20 / 0 / 0 | 494.539 / 34.784 |

主测试命令为 `python -m unittest discover -s tests -v`。每个任务均报告 `Ran 573 tests` 和 `OK (skipped=1)`。四次跳过的都是 `test_c7_video_restoration.C7RestorationTests.test_exported_video_fully_decodes`，原因为 `FFmpeg/PyAV media tools unavailable`。因此每组实际通过 572 项，该媒体解码用例在本次 CI 中没有通过记录。

A 域命令为 `python -m unittest discover -s prototype/mask_geometry/tests -v`。每个任务均报告 `Ran 87 tests` 和 `OK`。逐条核对 verbose 日志，每组都有 20 条 `test_a013.A013ManifestSecurityTests` 用例记录，全部为 `ok`；其余 67 项 A 域测试也全部通过。

## Windows symlink / junction

Windows Python 3.11 和 3.12 的日志均明确记录以下两项为 `ok`，共四次执行、零跳过。

| A-013 用例 | Windows 3.11 | Windows 3.12 |
| --- | --- | --- |
| `test_repo_symlink_escape_is_rejected` | 通过 | 通过 |
| `test_external_symlink_escape_is_rejected` | 通过 | 通过 |

该提交的测试先用 `os.symlink` 创建目录链接；在 Windows 上创建失败时，再尝试 PowerShell 的 `New-Item -ItemType Junction`。两组结果均验证了目录链接逃逸被拒绝。测试没有输出创建成功的链接类型，因此无法从本次日志分别判定原生 symlink 和 junction 的分支覆盖情况。[该提交的测试辅助函数](https://github.com/Aqua210/Structured-Vector-Motion/blob/70a401f817551cbeee7cfc160e476dbdc32c354d/prototype/mask_geometry/tests/test_a013.py#L302-L331)

## 失败日志 artifact

该 run 的 artifact 列表为空（0 个）。四组 A 域测试步骤均成功，四个 `Upload A-domain prototype test log on failure` 步骤均因条件不成立显示 `skipped`。这是上传步骤的状态，不计入 unittest 跳过数。本次运行未触发失败上传路径；测试的完整输出保存在上表各 job 日志中。[Run artifacts](https://api.github.com/repos/Aqua210/Structured-Vector-Motion/actions/runs/47267967336/artifacts)

## 既有 CI 步骤

与父提交 `29675244270e112a1e7134b83744b8ff15e9e4aa` 对比，原 workflow 的 **22 个步骤全部保留**，内容与相对顺序一致。此提交仅在 `Run tests` 后插入 A 域测试和条件上传，合计 24 个 workflow 步骤，四组矩阵配置保持一致。[本次 workflow 差异](https://github.com/Aqua210/Structured-Vector-Motion/compare/29675244270e112a1e7134b83744b8ff15e9e4aa...70a401f817551cbeee7cfc160e476dbdc32c354d)

逐任务核对，四组均完成了原有 22 个步骤，包括格式、lint、类型检查、主测试、Armor 研究测试（每组 7 项通过）及后续 CLI、Golden、OpenCV 和结构关系检查。每组 24 个配置步骤中，23 个成功，1 个条件上传跳过。
