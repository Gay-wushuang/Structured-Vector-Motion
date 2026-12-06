# SVM-A-R06 · CI-011-F 独立证据复核报告

日期：2026-12-06
审查线：SVM 审查线 R06
复核对象：R05 的 CI-011-F 最新报告 `docs/reviews/ci-011-f-acceptance-report.md`（工作区最新版；未修改）
仓库：`https://github.com/Aqua210/Structured-Vector-Motion`

**总体结论：PASS WITH CONDITIONS。**
R05 报告的核心结论成立：A-013.1 与 A-014 两个最终候选均没有同 SHA 的四平台 CI，A 域正式签收为 `BLOCKED / NOT_RUN`。R05 未把 skip 计为 pass，也未把历史 CI 当作候选结果。条件与未解决问题见第 5、6 节。

## 1. 候选与审查材料

| 对象 | SHA / 位置 | R06 核实 |
| --- | --- | --- |
| A-013.1 最终送审候选 | `fdac46f100ca3bff4b90aca42740ff312c4deeab` | 真实 commit；是远端 `origin/codex/a0131-review-fix`（`282bcb1`）的祖先；`fdac46f..282bcb1` 只新增两份 CI 文档，无代码/测试变化 |
| A-014 最终送审候选 | `7d9de1cb8bf71e00e7031fa910dee16659c5ca02` | 真实 commit；本地 `codex/a014-geometry-acceptance`；远端无该 ref；不是 `282bcb1` 的祖先 |
| R03 A-013.1 独立复审 | `C:\Users\85290\Desktop\创新创业项目\SVM-A-R03-A013.1-review\SVM-A-R03-report.md` | 候选 SHA 为 `fdac46f`；§8 明确 **RETURN FOR REVISION**；A 域签收 BLOCKED |
| R04 A-014 独立复审 | `C:\Users\85290\Desktop\创新创业项目\SVM-A-R04\A-014-independent-review.md` | 候选 SHA 为 `7d9de1c`；结论 **RETURN FOR REVISION** |
| R05 报告 | `docs/reviews/ci-011-f-acceptance-report.md` | 工作区最新版；本报告只读，未修改 |

## 2. 证据逐项核对

| # | 核对项 | SHA | Run ID | Job ID | 证据位置 | 结论 |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | R05 声称最新运行 #17 绑定 `282bcb1` | `282bcb1fe7be38c784f0551d0c37ab5fb2baa3a4` | `47483149403` | — | [Run #17](https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/47483149403)：`Triggered via push`、`282bcb1`、`codex/a0131-review-fix`、Status Success、总计 14m31s、Artifacts 0 | **PASS** |
| 2 | 四个平台全部完成 | `282bcb1` | `47483149403` | 145558549720 / 145558549354 / 145558549682 / 145558549660 | 四个 Job 页面均显示 `succeeded`：Ubuntu 3.11 8m48s、Ubuntu 3.12 12m35s、Windows 3.11 14m27s、Windows 3.12 10m51s | **PASS** |
| 3 | 是否存在失败/取消 Job | `282bcb1` | `47483149403` | 上述四个 | Run 页面 Status Success；四个 Job 均 succeeded；无失败/取消 | **PASS** |
| 4 | 报告测试数量与日志一致 | `282bcb1` | `47483149403` | 上述四个 | R05：主测试 573/572/0/1，A 域 137/137/0/0，Armor 7/7/0/0。R06 本地 Windows 3.12 复跑：主测试 `Ran 573 tests ... OK (skipped=1)`，A 域 `Ran 137 tests ... OK`，Armor `Ran 7 tests ... OK` | **PASS（Windows 3.12 已独立复核；其余三平台原始计数见条件 C1）** |
| 5 | 是否遗漏跳过项 | `282bcb1` | `47483149403` | 上述四个 | R05 报告每个 Job 唯一 skip 为 `test_exported_video_fully_decodes`，原因 `FFmpeg/PyAV media tools unavailable`。R06 本地复跑同一 skip；历史 #14 独立复核也记录同一 skip | **PASS（skip 未被隐藏；未计为通过）** |
| 6 | 是否把 SKIPPED 计入 PASS | `282bcb1` | `47483149403` | 上述四个 | R05 计数 573 = 572 通过 + 1 跳过；A 域 137 全部通过、0 skip；Armor 7 全部通过、0 skip | **PASS** |
| 7 | Ruff / Pyright 是否实际运行 | `282bcb1` | `47483149403` | 上述四个 | 282bcb1 的 workflow 中 `Check formatting`、`Lint`、`Type check` 均无 `if`/`continue-on-error`；四个 Job 页面均列出这些步骤且 Job succeeded。R06 本地同 SHA：`ruff format --check` 358 files already formatted；`ruff check` All checks passed；`pyright` 0 errors | **PASS** |
| 8 | A 域测试是否对应实际候选 | `282bcb1` | `47483149403` | 上述四个 | #17 的 checkout SHA 是 `282bcb1`；`282bcb1 = fdac46f + 两份 CI 文档`，A 域代码对应 A-013.1 候选 `fdac46f`。`7d9de1c` 不在 `282bcb1` 中；`282bcb1..7d9de1c` 包含 A-014 的 `experiments_a014.py`/`test_a014.py` 等 5 个文件 | **PASS（#17 不能作为 A-014 证据）** |
| 9 | 是否引用过期 CI | 各历史 SHA | 47267967336 / 47314294625 / 47367910727 | — | #14 = `70a401f`（历史 87 项 A 域）；#15 = `a72b996`（main）；#16 = `cbf74d2`；#17 = `282bcb1`。R05 将前三者标为历史/非候选，候选结论只使用“无精确 SHA 运行” | **PASS** |
| 10 | 是否存在缺失日志/不可访问 Artifact | `282bcb1` | `47483149403` | 上述四个 | Run 页面 Artifacts 为 0；四个 Job 页面可访问且步骤/结论可见。原始日志文本在当前未认证环境需要 GitHub 登录，API 返回 rate limit/403；R05 的逐平台精确计数无法由 R06 直接重读 | **PASS WITH CONDITIONS（C1）** |

## 3. 候选四平台状态

| 候选 | SHA | Ubuntu 3.11 | Ubuntu 3.12 | Windows 3.11 | Windows 3.12 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| A-013.1 | `fdac46f` | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | 无精确 SHA 运行 |
| A-014 | `7d9de1c` | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | 远端无 ref，无运行 |

- `fdac46f` 只能经远端分支头 `282bcb1` 到达；`282bcb1` 的 #17 不是 `fdac46f` 本身的运行。
- `7d9de1c` 不是 `282bcb1` 的祖先，且远端 `codex/a014-geometry-acceptance` 不存在；#17 不可能覆盖 A-014。
- 因此 R05 的“两个候选四平台均 NOT_RUN、A 域签收 BLOCKED”结论成立。

## 4. 独立复审结论

| 审查 | 候选 SHA | 结论 | 对 R05 的影响 |
| --- | --- | --- | --- |
| R03 | `fdac46f` | **RETURN FOR REVISION**；A 域签收 BLOCKED（授权、来源、NTFS ADS、repo_visibility、未知字段等阻断） | R05 的“A-013.1 需修订”正确 |
| R04 | `7d9de1c` | **RETURN FOR REVISION**；native fallback、阈值依据、性能可复现性阻断正式签收 | R05 的“A-014 需修订”正确 |

## 5. 总体判定

| 对象 | 判定 |
| --- | --- |
| R05 CI-011-F 报告 | **PASS WITH CONDITIONS** |
| #17 运行（`282bcb1`） | **PASS WITH CONDITIONS**：四平台 job 成功；Ruff/Pyright/A 域/Armor 已独立佐证；逐平台原始日志计数未能在未认证环境重读 |
| A-013.1 候选四平台 CI | **NOT_RUN** |
| A-014 候选四平台 CI | **NOT_RUN** |
| 候选测试失败 | **FAILED：无**（没有候选运行，不能判定失败） |
| 无法核实项 | **UNKNOWN**：`fdac46f`/`7d9de1c` 的 push/PR 空列表 API 查询；#17 四平台原始日志的逐平台计数；原始日志 artifact |

## 6. 条件与整改要求

R05 报告无事实性错误，核心结论可采信；以下为交付前必须补齐的证据条件：

1. **C1 · 原始日志归档**：R05 报告引用了 #17 的逐平台计数（573/572/0/1、137/137/0/0、7/7/0/0），但原始日志文本在未认证环境不可重读。请在 CI 线归档四份 job 日志的摘要/尾部（含 `Ran ...`、`OK (skipped=...)`、A 域与 Armor 计数）或提供可访问的 artifact/摘要文件。
2. **C2 · 复审材料可移植**：R03/R04 报告位于仓库外相对路径；请把报告 SHA-256 或受控副本纳入审查归档，确保策划线/Codex 可追溯。
3. **C3 · 空列表查询证据**：R05 声称按完整 SHA 查询 push/PR 运行均为空；R06 独立查询遇到 GitHub API rate limit（403）。请归档查询时间、URL、HTTP 状态或截图，避免无法复现。
4. **C4 · 计数归属澄清**：#17 的 A 域 137 项属于 `282bcb1`（`fdac46f` + 两份文档），不是 A-014 `7d9de1c` 的 147 项原型套件。R05 已区分，但请在报告中显式加一句防止下游混淆。
5. **C5 · 媒体 skip**：四平台 C7 完整解码均因 FFmpeg/PyAV 缺失跳过；保持 skip，不得签为通过。#17 自身仍缺媒体完整解码通过记录。
6. **C6 · R05 报告版本固定**：R05 最新报告当前是工作区未提交修改；`282bcb1` 中提交的是旧版报告。请提交最新版并记录报告 SHA；若分支头因文档提交变化，必须声明代码仍等于 `282bcb1`（仅文档变更），否则需按新 SHA 重新绑定 CI 证据。

以上条件不改变“候选四平台 NOT_RUN、A 域正式签收 BLOCKED”的结论。R05 报告无需改写核心结论；补齐 C1–C3、C6 证据后交策划线。

## 7. 证据摘录

本地 Windows 3.12、`282bcb1`：

```text
A 域: Ran 137 tests in 52.867s — OK (0 skip)
Armor: Ran 7 tests in 0.977s — OK
全量: Ran 573 tests in 475.168s — OK (skipped=1)
skip: test_exported_video_fully_decodes ... 'FFmpeg/PyAV media tools unavailable'
ruff format --check . : 358 files already formatted
ruff check . : All checks passed!
pyright : 0 errors, 0 warnings, 0 informations
```

Git 证据：

```text
origin/codex/a0131-review-fix = 282bcb1
fdac46f is ancestor of 282bcb1
fdac46f..282bcb1 = 2 docs only
7d9de1c is NOT ancestor of 282bcb1
282bcb1..7d9de1c = A-014.md / experiments_a014.py / test_a014.py + 2 docs
origin has no codex/a014-geometry-acceptance ref
```

GitHub：

```text
#17 47483149403 · 282bcb1 · push · Success · 14m31s · Artifacts 0
Ubuntu 3.11  job 145558549720 · succeeded · 8m48s
Ubuntu 3.12  job 145558549354 · succeeded · 12m35s
Windows 3.11 job 145558549682 · succeeded · 14m27s
Windows 3.12 job 145558549660 · succeeded · 10m51s
```

**审查输出位置**：本文件位于审查报告目录，未修改 R05 报告、CI workflow、源代码；未推送、未合并。
