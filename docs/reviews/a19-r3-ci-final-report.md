# A19-R3-CI-FINAL-REPORT

日期：2026-12-11
仓库：`https://github.com/Aqua210/Structured-Vector-Motion`
固定候选 SHA：`bbb59ff779d3c35c46bd5f22d39af51323377776`
分支：`codex/a19-r3-impl`
CI Run：`https://github.com/Aqua210/Structured-Vector-Motion/actions/runs/48713003596`
运行状态：Success，总计 14m12s，Artifacts 0

**最终结论：BLOCKED。**
代码与本地同 SHA 复跑显示 R2 关闭条件均已覆盖并通过；但四个 Job 的原始日志在当前环境不可读取，无法独立核实 CI 的逐平台测试数量、Skip 明细和 Windows 短路径“无 Skip”证据；第一批独立 CI 测试文件也未进入最终候选。按“不伪造”原则暂不签收。

## 1. 固定候选与四平台 Job

| 平台 | Job ID | 结论 | 耗时 |
| --- | --- | --- | ---: |
| Windows / Python 3.11 | `149740666095` | success | 10m38s |
| Windows / Python 3.12 | `149740666494` | success | 14m09s |
| Ubuntu / Python 3.11 | `149740666485` | success | 8m32s |
| Ubuntu / Python 3.12 | `149740666397` | success | 8m04s |

- Run 页面与 jobs API 均显示 `head_sha=bbb59ff779d3c35c46bd5f22d39af51323377776`。
- 四个 Job 页面均显示 `succeeded`；步骤包含 Check formatting、Lint、Type check、Run tests、Run A photo-admission prototype tests、Armor、CLI、Golden、OpenCV、结构关系。
- 没有任何失败或取消 Job。

## 2. 原始日志访问状态

- Run/Job 页面显示 `Sign in to view logs`。
- GitHub API job logs 端点返回 HTTP 403；环境无 `GITHUB_TOKEN`、无 `GH_TOKEN`、无 `gh`。
- 已取得：Run 页面、四个 Job 页面、jobs API 的 step 级结论；未取得原始日志文本。
- 测试数量/Skip 采用同 SHA `bbb59ff` 本地复跑；**不冒充 CI 原始日志**。
- 证据边界：CI step 成功可证明步骤执行，但不能证明测试内部是否 Skip。

## 3. 测试数量

同 SHA `bbb59ff` 本地 Windows 3.12 复跑：

| 套件 | 结果 | 耗时 |
| --- | --- | ---: |
| 主测试 `discover -s tests` | **597 / 597 通过，0 失败，0 跳过** | 572.093s |
| A 专项 `discover -s prototype/mask_geometry/tests` | **33 / 33 通过，0 失败，0 跳过** | 26.993s |
| Armor | **7 / 7 通过，0 失败，0 跳过** | 2.268s |
| Ruff format | **283 files already formatted** | — |
| Ruff lint | **All checks passed** | — |
| Pyright | 本地 `nodeenv failed`，未能复跑；CI Type check step 为 success | — |

CI 逐平台预期（原始日志不可读，不能标为已核实）：

- Windows 3.11 / 3.12：A 专项 33 项；关键 Windows-only 测试应实际执行、0 Skip。
- Ubuntu 3.11 / 3.12：A 专项 33 项中 2 项 Windows-only 正常平台 Skip，31 项执行。
- 主测试 597 项、Armor 7 项在四平台均应执行；CI step 均 success。

## 4. 九项 R2 原失败关闭矩阵

本地同 SHA 复跑 A 专项 **33/33 通过，0 Skip**；九项均包含在通过集合中。

| # | R2 原失败测试 | 候选测试/修复 | 本地结果 |
| ---: | --- | --- | --- |
| 1 | `test_cli_reports_fixture_and_invalid_input_as_json` | 候选保留并修正路径/CLI 读取 | **PASS** |
| 2 | `test_corrupt_or_nonregular_source` | 候选保留类型检查分支 | **PASS** |
| 3 | `test_fixture_chain_and_threshold_boundary` | 路径别名修复后正常 fixture 通过 | **PASS** |
| 4 | `test_gray_pixels_must_agree_with_declared_source` | 灰度派生检查保留 | **PASS** |
| 5 | `test_light_polarity` | light 阈值边界保留 | **PASS** |
| 6 | `test_mask_pixels_must_agree_with_declared_threshold` | Mask 派生检查保留 | **PASS** |
| 7 | `test_resource_limits_before_decode_or_read` | 字节/像素上限前置拒绝保留 | **PASS** |
| 8 | `test_visible_digest_binds_bytes` | 可见 Mask SHA 绑定保留 | **PASS** |
| 9 | `test_visible_dimensions` | 可见尺寸检查保留 | **PASS** |

CI 侧：四个 Job 的 A 专项 step 均 success；但原始日志不可读，无法把逐项 CI 结果与本地结果逐条对照。上表“PASS”仅代表同 SHA 本地复跑，不代表已读取到 CI 原始日志中的对应行。

## 5. 两项 MEDIUM

| 发现 | 候选测试 | 本地结果 |
| --- | --- | --- |
| MEDIUM 1：声明 color_space/bit_depth 未绑定实际源 | `test_source_profile_matches_png_and_jpeg`、`test_source_profile_rejects_false_declarations`、`test_source_profile_rejects_encoded_16_bit_before_grayscale_conversion` | **PASS** |
| MEDIUM 2：可见 Mask 未绑定对象轮廓/孔洞 | `test_visible_mask_must_belong_to_its_own_object`、`test_visible_mask_uses_pixel_centers_and_excludes_holes_and_boundaries`、`test_visible_mask_still_requires_global_foreground` | **PASS** |

CI A 专项 step success；原始日志不可读，未逐条读取 CI 测试名。

## 6. Windows 短路径专项

候选测试：`test_windows_cli_accepts_long_and_short_local_paths`

- 组合：清单长/短 × 素材根长/短，共 4 种；每种再测合法 JSON（0/VERIFIED）与坏 JSON（1/BLOCKED）。
- 本地 Windows 3.12：`... ok`，A 专项 0 Skip；说明本机 8.3 短名可用且四种组合真实执行。
- 测试内部在卷不提供 8.3 别名时会 `skipTest`；因此 CI 的 Windows Job success 不能证明“没有 Skip”。
- CI 原始日志不可读，**Windows CI 无 Skip 证据未独立核实**；这是本次不能签收的关键项。
- Ubuntu 上该测试与 `test_windows_rejects_a_different_opened_target_before_reading` 属于正常平台专属 Skip；Windows 上它们属于关键验收测试，必须实际执行。

## 7. Junction / 文件身份 / 句柄 / 替换

| 项目 | 候选证据 | 本地结果 |
| --- | --- | --- |
| Junction 拒绝 | `test_link_component_rejected`：同根内、根外 Junction 均拒绝，正常文件对照 VERIFIED | **PASS** |
| 文件身份替换 | `test_file_identity_changed_since_resolution`：先断言 resolved/info/原文件可读，再替换，读取返回 None | **PASS** |
| 错误句柄读取前拒绝 | `test_windows_rejects_a_different_opened_target_before_reading`：`_windows_handle_matches` 被调用，`fdopen` 前拒绝 | **PASS** |
| 短路径四组合 | `test_windows_cli_accepts_long_and_short_local_paths` | **本地 PASS，CI Skip 状态 UNKNOWN** |

## 8. 第一批独立 CI 测试整合情况

- 候选 `bbb59ff` 的测试文件只有 `test_admission.py` 与 `test_admission_smoke.py`。
- 第一批独立交付的 `test_a19_r3_windows_paths.py`、`test_a19_r3_medium_findings.py`、`a19_r3_fixture.py`、`a19_r3_diagnose.py` **均不在候选**，`git ls-files` 无 `a19_r3`。
- 因此：**第一批文件本身没有被 CI 执行，不能宣称它们已运行。**
- 候选在 `test_admission.py` 内提供了等价覆盖（短路径、Junction、句柄、替换、MEDIUM 1/2）；本地这些等价用例通过，但这是候选测试，不是第一批文件。

## 9. 未关闭事项

1. **原始日志缺失（阻塞）**：四个 Job 原始日志需 GitHub 登录，API logs 403；无法核实 CI 逐平台测试计数、Skip 明细和失败上下文。
2. **Windows 关键无 Skip 未在 CI 证明**：本地 Windows 3.12 短路径测试 0 Skip；CI 日志不可读，不能证明 Windows CI 未 Skip。
3. **第一批独立测试文件未整合**：仅等价用例进入 `test_admission.py`；第一批文件与诊断脚本未进入候选。
4. **Pyright 本地未复跑**：本地 `nodeenv failed`；CI Type check step success，但缺少原始输出。
5. **Ubuntu 平台 Skip 明细未核实**：预期 2 项 Windows-only Skip，原始日志不可读。
6. **CI Artifacts 为 0**：无失败日志或测试报告 artifact 可供交叉核对。

## 10. 判定

| 对象 | 判定 |
| --- | --- |
| 固定 SHA / 四平台 checkout | **PASS**（run/API 均 bbb59ff） |
| 四平台 Job 完成 | **PASS**（4/4 success） |
| Ruff format / lint | **PASS**（CI step success；本地 283 files + lint pass） |
| Pyright | **PASS（CI step success）**；本地复跑受 nodeenv 限制 |
| 主测试 / Armor | **PASS（本地 597/597、7/7；CI step success）** |
| R2 九项失败关闭 | **PASS（本地 33/33，0 Skip）**；CI 原始日志未逐行核实 |
| MEDIUM 1 / 2 | **PASS（本地候选测试通过）** |
| Windows 短路径四组合无 Skip | **UNKNOWN（CI）**；本地 PASS |
| 第一批独立 CI 测试整合 | **FAIL（未整合）** |
| 原始日志证据 | **BLOCKED（不可访问）** |

**最终：BLOCKED。** 不建议在缺少四个 Job 原始日志、无法证明 Windows CI 关键测试无 Skip、且第一批独立测试文件未整合的情况下签收。若策划线接受同 SHA 本地复跑 + CI step 级结论作为替代证据，可将代码关闭条件视为通过；但本报告不把未读取的 CI 日志或未整合的测试记为 PASS。

未修改代码、测试、候选 SHA 或上游 PR；未推送、未合并。交策划线决定是否补授权日志后复验。
