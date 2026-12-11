# SVM-A19-CI · A-013.1 双平台专项 CI 报告

日期：2026-12-09
候选分支：`codex/a19-admission-remediation`
候选工作区：`C:\Users\85290\Desktop\创新创业项目\SVM-A19-DOC`
上游 PR：`https://github.com/Gay-wushuang/Structured-Vector-Motion/pull/19`

**结论：BLOCKED / NOT_RUN（双平台 CI 未完成）。**
Windows 3.12 本地专项 36/36 通过；Ubuntu 与 Windows 3.11 无执行环境；候选未推送，PR #19 head 不是候选 SHA；候选 CI 配置未包含 A 域专项步骤；真实获准素材为 BLOCKED。

## 1. 候选确认

| 项目 | 值 |
| --- | --- |
| 候选完整 SHA | `7ff04391fd87b7cad87be32ed8dad66bb0f8d0ec` |
| 基线 SHA | `51dabfdcded91570ebb1321e0c653d48cffa037a`（上游 main，候选的 merge-base） |
| 候选分支 | `codex/a19-admission-remediation`（工作区 `SVM-A19-DOC`，clean） |
| 当前主工作区分支 | `codex/a0131-review-fix` @ `ece07f6`（与候选无关） |
| PR #19 head | `21b1e66e182a68fece31776e1a018561eceb4a89`（不是候选；不是 `7ff0439` 的祖先） |
| 候选远端 ref | 无；`origin` 无 `codex/a19-admission-remediation` |
| `git status --short`（候选工作区） | 空 |
| 实际变更范围 | 仅新增 6 个 A 域文件：`ADMISSION.md`、`README.md`、`manifest_validation.py`、`mask_geometry.py`、`tests/test_admission.py`、`tests/test_admission_smoke.py`；2916 insertions，0 deletions |
| 非 A 域改动 | 无：未修改 `svm/`、`schema/`、Core、公共 API、CI 配置或 B/C 代码 |

候选提交链：

```text
7ff0439 fix(A19): separate approval from machine checks and verify material derivation and support
0d368b9 docs(A): define real-material admission boundaries and remediation rules
51dabfd docs: separate domain acceptance from roadmap approval (#18)   ← 基线
```

PR #19 的 head 是另一条分支线（父提交 `c44cb39`），与候选 `7ff0439` 分叉。**CI 与独立审查必须统一到 `7ff0439`；当前 PR #19 不满足这一点。**

## 2. CI 配置现状

候选 HEAD 的 `.github/workflows/ci.yml`：

- 保留四组矩阵：Ubuntu/Windows × Python 3.11/3.12。
- 只包含 `python -m unittest discover -s tests -v` 和 Armor 步骤。
- **没有** `python -m unittest discover -s prototype/mask_geometry/tests -v` 专项步骤。

因此即使把候选推送到 Fork，现有 workflow 也不会执行本次要求的 A 域专项。若新增该步骤，属于候选 CI 配置变更，必须在最终候选冻结前完成并产生新 SHA；当前候选已冻结，本任务不修改它。

## 3. 双平台/四平台执行结果

| 环境 | Python | 状态 | 专项测试 | 主测试 | Ruff/Pyright |
| --- | --- | --- | --- | --- | --- |
| Windows | 3.12.10 | **已执行（本地）** | 36 / 36 通过，0 失败，0 跳过，8.897s | 584 项：583 通过，1 错误，0 跳过，511.109s；错误见 §5 | Ruff format 279 files formatted；Ruff check 通过；Pyright 0 errors |
| Windows | 3.11 | **NOT_RUN** | N/A | N/A | N/A |
| Ubuntu | 3.11 | **NOT_RUN** | N/A | N/A | N/A |
| Ubuntu | 3.12 | **NOT_RUN** | N/A | N/A | N/A |

- Workflow Run URL：**无**。候选 SHA `7ff0439` 未推送，GitHub Actions 无运行。
- Job ID：**N/A**（无候选运行）。
- 未确认 Fork 推送授权，未推送；未创建/合并 PR。
- 上游最低要求“Windows 和 Ubuntu 均有专项证据”未满足。

### 执行命令（Windows 3.12 本地）

```powershell
# 专项（候选工作区 SVM-A19-DOC）
python -m unittest discover -s prototype/mask_geometry/tests -v

# 主测试
python -m unittest discover -s tests -v

# Ruff / Pyright
python -m ruff format --check .
python -m ruff check .
python -m pyright --pythonpath .../.venv/Scripts/python.exe
```

## 4. 七类专项验证

`test_admission.py` 覆盖，非仅旧 `test_admission_smoke.py`。全部 36 项通过。

| 类别 | 代表用例 | 结果 |
| --- | --- | --- |
| 正常派生一致性 | `test_machine_only_and_deterministic`、`test_rgb_formula`、`test_visible_support_and_completion`、`test_mounted_external_fixture` | PASS |
| 灰度转换/阈值错误拒绝 | `test_light_equal_threshold`、`test_gray_with_matching_sha_and_wrong_pixels`、`test_binary_with_matching_sha_and_wrong_pixels`、`test_threshold_and_polarity`、`test_invalid_png_and_metadata`、`test_wrong_dimensions` | PASS |
| 标注合法性 | `test_object_fields`、`test_coordinate_and_ring_rejections`、`test_holes`、`test_strictly_nested_and_touching_holes`、`test_cropped_needs_evidence`、`test_cropped_outside_frame_is_not_visible`、`test_unknown_or_wrong_type` | PASS |
| 路径安全 | `test_path_policy`、`test_root_overlap`、`test_linked_component`、`test_replaced_between_preflight_and_open`、`test_writable_mount_stops_admission_before_open` | PASS |
| 资源限制 | `test_sha_before_decode`、`test_file_and_total_limit_before_read`、`test_dimensions_before_decode`、`test_record_budgets` | PASS |
| 授权未确认拒绝 | `test_denied_or_missing_rights`、`test_no_machine_report_can_grant_approval`、`test_visibility_policy_cannot_be_downgraded` | PASS |
| CLI 正常/拒绝 | `test_cli`、`test_cli_usage_is_distinct_from_unverified`、`test_missing_blocks_and_bad_sha` | PASS |

证据日志：`build/a19-specialty.log`（本地，忽略目录）。

## 5. CLI 退出码证据

实际实现与通过测试：

| 退出码 | 含义 | 证据 |
| ---: | --- | --- |
| 0 | `VERIFIED` | `test_cli`：合法 manifest → exit 0，status VERIFIED |
| 1 | `BLOCKED` | `test_cli`：非法 JSON、重复键、超限 → exit 1 |
| 2 | `CLI_USAGE` | `test_cli_usage_is_distinct_from_unverified`：无参数 → exit 2，errors[0]=CLI_USAGE |
| 3 | `UNVERIFIED` | `test_cli`：admission 外部引用但无根 → exit 3，status UNVERIFIED |

发现文档不一致：`ADMISSION.md` §7.3 的退出码表仍写 `2 = UNVERIFIED`，但实现与测试使用 `3 = UNVERIFIED`、`2 = CLI_USAGE`。这是候选文档的未解决问题，本任务不修改实践线文件。

## 6. 主测试错误（未隐藏）

Windows 3.12 全量主测试首次运行：

```text
Ran 584 tests in 511.109s
FAILED (errors=1)
ERROR: test_missing_editor_authority_header_is_rejected
ConnectionAbortedError: [WinError 10053] 你的主机中的软件中止了一个已建立的连接。
```

- 隔离重跑同一用例：`Ran 1 test ... OK`。
- 判定：本地 HTTP editor-server 环境抖动，不是 A19 专项失败，也未证明是候选代码缺陷；但首次全量结果按 **1 error** 记录，未计为通过。
- 证据：`build/a19-main-tests.log`。

## 7. 真实获准素材

- `ADMISSION.md` 明确：“当前没有真实获准素材，真实正例状态为 **BLOCKED**。”
- 全部专项使用合成夹具；未上传照片、Mask、受限标注或授权凭证。
- 本任务未获得用户提供的真实获准素材，未制造真实正例。

## 8. 未解决问题

1. **候选未推送**：`7ff0439` 无远端 ref；无 GitHub Actions Run URL / Job ID；未确认 Fork 推送授权，未推送。
2. **PR #19 SHA 不一致**：PR head `21b1e66` ≠ 候选 `7ff0439`，且两者分叉；不能用 PR 现有运行代替候选结果。
3. **候选 CI 缺少专项步骤**：workflow 只有主测试与 Armor；需在最终候选冻结前加入 `python -m unittest discover -s prototype/mask_geometry/tests -v`，并产生新候选 SHA 后重跑。
4. **平台缺口**：Windows 3.11、Ubuntu 3.11/3.12 无执行环境；上游最低 Windows+Ubuntu 专项证据未满足。
5. **主测试 flaky**：首次 1 error，隔离重跑通过；需在 CI 中观察是否复现。
6. **文档不一致**：`ADMISSION.md` §7.3 的 UNVERIFIED 退出码为 2，实现/测试为 3。
7. **真实素材 BLOCKED**：无用户提供或确认授权的素材；未生成真实正例。

## 9. 最终判定

| 对象 | 判定 |
| --- | --- |
| Windows 3.12 专项 | **PASS**（36/36，0 skip） |
| Windows 3.12 主测试 | **FAILED（首次 1 error；隔离复跑 OK）** |
| Windows 3.11 专项 | **NOT_RUN** |
| Ubuntu 3.11/3.12 专项 | **NOT_RUN** |
| 候选双平台 CI | **NOT_RUN / BLOCKED** |
| 真实获准素材正例 | **BLOCKED** |
| 总体 | **BLOCKED**，不得作为 A-013.1 双平台专项通过证据 |

未修改实践线源代码、未修改候选 CI、未推送、未创建或合并上游 PR。交审查线最终复核。
