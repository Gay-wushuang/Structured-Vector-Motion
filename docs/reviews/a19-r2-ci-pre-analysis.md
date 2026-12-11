# SVM-A19-R2-CI-PRE · CI 失败分析与测试准备

日期：2026-12-10
仓库：`https://github.com/Aqua210/Structured-Vector-Motion`
CI 运行：`48473711293`
基线/运行 SHA：`4cb3a5e6781d22422e5a0138a4622b00509b1f10`
分支：`codex/a19-admission-remediation`
运行尝试：1

**结论：四组 CI 均因 Ruff 格式检查失败而停止，测试步骤全部 skipped。**
根因是单文件单行格式问题，不是 Lint、依赖或功能测试失败。基线 A-013.1 专项覆盖仅 11 项，路径安全、资源限制、授权拒绝基本未覆盖；需实践线补测并重新冻结候选。

## 1. 四平台状态矩阵

| 平台 | Job ID | 结论 | 耗时 | 失败步骤 | 测试步骤 |
| --- | --- | --- | ---: | --- | --- |
| Windows / Python 3.12 | `148904019321` | failure | 45s | 5 · Check formatting | skipped |
| Windows / Python 3.11 | `148904019752` | failure | 56s | 5 · Check formatting | skipped |
| Ubuntu / Python 3.11 | `148904019785` | failure | 22s | 5 · Check formatting | skipped |
| Ubuntu / Python 3.12 | `148904019821` | failure | 23s | 5 · Check formatting | skipped |

共同点：

- Step 4 `Install project and development tools` 为 **success**；依赖安装没有失败。
- Step 5 `Check formatting` 为 **failure**，退出码 1。
- Step 6–47 均为 **skipped**，包括 Lint、Type check、Run tests、Run A photo-admission、Armor、CLI、Golden、OpenCV、结构关系。
- 四平台失败形态一致，没有观察到 Windows/Ubuntu 功能差异；只是耗时不同（Ubuntu 22–23s，Windows 45–56s）。

## 2. 根因

运行页面标注：四个 Job 均为 `Process completed with exit code 1`，位置 `step:5`。
在同 SHA `4cb3a5e` 的只读 worktree 中复现：

```text
$ python -m ruff format --check .
unformatted: File would be reformatted
   --> prototype\mask_geometry\tests\test_admission.py:131:1
    |
130 |
    - 
131 |     def test_malformed_enum_values_are_structured_rejections(self):
    |

1 file would be reformatted, 282 files already formatted
exit=1
```

精确 diff：

```diff
@@ -128,7 +128,6 @@
         self.assertEqual(result.returncode, 1, result.stderr)
         self.assertEqual(json.loads(result.stdout)["errors"][0]["code"], "MANIFEST_INVALID")
 
-
     def test_malformed_enum_values_are_structured_rejections(self):
```

即 `test_admission.py` 第 130 行多一个空行。纯格式问题，无语义变化。

### 失败分类

| 类别 | 状态 | 证据 |
| --- | --- | --- |
| Ruff format | **FAILED** | 四组 Job step 5；本地同 SHA 复现 1 file would be reformatted |
| Ruff lint | **NOT_RUN**（CI skipped）；本地 PASS | `ruff check .` → All checks passed |
| 依赖安装 | **PASS** | 四组 Job step 4 success |
| Pyright | **NOT_RUN**（CI skipped）；本地 PASS | `pyright` → 0 errors |
| 功能测试 | **NOT_RUN** | 所有测试步骤 skipped；无 CI 通过/失败数据 |

### 日志完整性说明

- 四个 Job 的页面与 step 级 API 已获取：失败步骤、耗时、skipped 步骤可核对。
- 原始日志下载端点返回 GitHub API rate limit（未认证 403）；未能取得完整文本。
- 根因使用同 SHA 本地复现，输出与 CI 失败步骤一致；未把未运行测试记为 PASS。

## 3. 未执行/跳过步骤

从 Step 6 起全部 skipped：

```text
6  Lint
7  Type check
8  Run tests
9  Run A photo-admission prototype tests
10 Run Armor validation research tests
11 Smoke-test installed CLI
12 Validate styled showcase
13 Validate SVG import golden
14 Smoke-test Geometry Backend
15–21 Golden D/E/F/G/H/I/J
22 Smoke-test OpenCV Analysis
23–24 Component Promotion / Golden J
25 Smoke-test Structural Relations preview
...
47 Post Set up Python
```

- 该 workflow **没有**失败日志上传步骤；格式失败只有 Job 页面/原始日志，没有 artifact。
- 建议在正式 CI 中增加失败日志/关键输出版本信息的 artifact 上传。

## 4. 依赖核对

`pyproject.toml`（`4cb3a5e`）与本机分析环境：

| 依赖 | 约束 | 本机版本 | 结论 |
| --- | --- | --- | --- |
| Pillow | `>=11,<13` | 12.3.0 | 满足；CI 安装成功 |
| Shapely | `>=2.1.2,<2.2` | 2.1.2 | 满足；CI 安装成功 |
| OpenCV | `opencv-python-headless==4.14.0.94` | 4.14.0（包 4.14.0.94） | 固定版本；CI 安装成功 |
| NumPy | 未单独固定 | 2.5.5 | 满足当前测试 |

- 四组 CI 的 step 4 均 success，**没有依赖失败**。
- 未取得 CI 安装日志中的精确版本；建议正式 CI 增加 `python -m pip show Pillow shapely opencv-python-headless numpy` 或 `pip freeze` 输出。
- 格式失败与依赖版本无关。

## 5. A-013.1 专项覆盖矩阵（基线 4cb3a5e）

基线 `prototype/mask_geometry/tests` 本地分析运行：**11 tests OK，0 fail，0 skip，5.987s**。
注意：这是本地分析结果，CI 的专项步骤为 **skipped**，不能记为 CI PASS。

| 要求 | 基线覆盖 | 缺口 |
| --- | --- | --- |
| 正常派生一致性 | 部分：`test_fixture_chain_and_threshold_boundary` | 缺 machine-only 确定性、RGB 公式、binding key order、visible support/completion、mounted external fixture |
| 灰度转换/阈值拒绝 | 部分：`test_light_polarity`、`test_gray_pixels_must_agree_with_declared_source`、`test_mask_pixels_must_agree_with_declared_threshold` | 缺 equal-threshold、matching SHA/wrong pixels、binary、invalid PNG/metadata、unsupported declarations、wrong dimensions |
| 标注合法性 | 部分：`test_degenerate_annotation_rejected`、`test_hole_outside_contour_rejected` | 缺 object fields、coordinate/ring、nested/touching holes、cropped evidence/outside、unknown/wrong type |
| 路径安全 | **无** | 缺 path policy、root overlap、linked component、preflight/open 替换、writable mount、denied/missing rights |
| 资源限制 | **无** | 缺 SHA before decode、file/total limit、dimensions before decode、record budgets |
| 授权未确认拒绝 | **无** | 缺 no-machine-report-grant、visibility policy downgrade、denied/missing rights |
| CLI 正常/拒绝 | 部分：`test_cli_reports_fixture_and_invalid_input_as_json`、`test_cli_rejects_duplicate_json_keys`、`test_cli_rejects_nonstandard_json_numbers` | 缺 0/1/2/3 退出码语义、usage vs unverified、missing blocks/bad SHA |

基线 smoke：`test_missing_manifest_fields_are_not_admitted` 仅覆盖必填字段拒绝。

## 6. 缺失回归测试需求（提交实践线）

参考 A19 线 `7ff0439` 的 35 项 admission 测试，但需按 A-013.1 语义逐项核对后移植，不要直接复制分叉代码。

### 6.1 正常/派生

- `test_machine_only_and_deterministic`
- `test_rgb_formula`
- `test_binding_changes_with_annotation_not_key_order`
- `test_visible_support_and_completion`
- `test_mounted_external_fixture`

### 6.2 灰度/阈值

- `test_light_equal_threshold`
- `test_gray_with_matching_sha_and_wrong_pixels`
- `test_binary_with_matching_sha_and_wrong_pixels`
- `test_threshold_and_polarity`
- `test_invalid_png_and_metadata`
- `test_unsupported_declarations_before_decode`
- `test_wrong_dimensions`

### 6.3 标注合法性

- `test_object_fields`
- `test_coordinate_and_ring_rejections`
- `test_holes`
- `test_strictly_nested_and_touching_holes`
- `test_visible_digest_and_file_replacement`
- `test_cropped_needs_evidence`
- `test_cropped_outside_frame_is_not_visible`
- `test_unknown_or_wrong_type`

### 6.4 路径安全

- `test_denied_or_missing_rights`
- `test_path_policy`
- `test_root_overlap`
- `test_linked_component`
- `test_replaced_between_preflight_and_open`
- `test_writable_mount_stops_admission_before_open`

### 6.5 资源限制

- `test_sha_before_decode`
- `test_file_and_total_limit_before_read`
- `test_dimensions_before_decode`
- `test_record_budgets`

### 6.6 授权

- `test_no_machine_report_can_grant_approval`
- `test_visibility_policy_cannot_be_downgraded`

### 6.7 CLI

- `test_cli_usage_is_distinct_from_unverified`
- `test_missing_blocks_and_bad_sha`
- `test_cli`（0 VERIFIED / 1 BLOCKED / 2 CLI_USAGE / 3 UNVERIFIED）

## 7. 测试方案

### 7.1 文件资源边界

- 单文件大小：limit−1 / limit / limit+1。
- 多文件总大小：各文件单独合法但合计超限。
- 在读取前拒绝：文件大小、总大小、声明的巨大尺寸；确认未 decode。
- SHA/摘要：先校验 SHA，再 decode；SHA 不匹配拒绝。
- 记录预算：超预算结构化拒绝，不产生部分输出。
- 竞争条件：preflight 后文件增长/替换/删除。
- 特殊文件：稀疏文件、截断 PNG、超大尺寸头、压缩炸弹、非普通文件、symlink/hardlink 重复计数。
- 断言：fail-closed，退出码 1/BLOCKED，无越界读取。

### 7.2 路径安全

- root 重叠、`..` 穿越、绝对/相对路径。
- Windows：junction/reparse point、UNC、drive-relative、大小写不敏感碰撞、ADS、长路径。
- Unix：symlink 循环、linked component、挂载点变化、权限拒绝。
- preflight 与 open 之间替换（TOCTOU）；可写 mount 拒绝。
- 断言：BLOCKED（1）或 UNVERIFIED（3），不读取未授权路径。

### 7.3 CLI

- 退出码：0 VERIFIED、1 BLOCKED、2 CLI_USAGE、3 UNVERIFIED；`--help` 为 0。
- 输入：缺失 manifest、非法 JSON、重复键、非标准数字、坏 SHA、无授权。
- 输出：JSON 结构与错误码稳定；stderr 不混入正常 JSON。
- 平台：Windows/Ubuntu 路径与编码；参数含空格/Unicode；broken pipe。
- 断言：同一输入在 Windows/Ubuntu 返回同一退出码与状态。

## 8. 正式 CI 执行方案

1. 实践线删除 `test_admission.py:130` 多余空行，运行 `ruff format`；不改变测试语义。
2. 补齐第 6 节缺失回归测试，更新 A-013.1 专项矩阵。
3. 重新冻结候选 SHA；确认 CI workflow 在该 SHA 包含：
   - Ruff format、Ruff lint、Pyright；
   - 全项目 unittest；
   - `python -m unittest discover -s prototype/mask_geometry/tests -v`；
   - Armor、CLI、Golden、OpenCV、结构关系；
   - 四组矩阵。
4. 增加 CI 依赖版本输出与失败日志 artifact。
5. 推送/触发需有明确授权；四平台使用**同一个新候选 SHA**。
6. 获取四组 Job ID、完整日志与测试计数；skipped 不计为 passed。
7. 真实获准素材仍按 BLOCKED 处理；仅在仓库外执行，脱敏记录绑定新 SHA。

## 9. 最终判定

| 对象 | 判定 |
| --- | --- |
| 四平台 CI | **FAILED**（均卡在 Ruff format，测试未执行） |
| Ruff format | **FAIL**：`prototype/mask_geometry/tests/test_admission.py:131` |
| Ruff lint | CI **NOT_RUN**；本地 PASS |
| Pyright | CI **NOT_RUN**；本地 PASS |
| 依赖 | **PASS**（安装步骤成功） |
| A 域专项 | CI **NOT_RUN**；本地分析 11/11 OK，不作为 CI PASS |
| 功能测试 | **NOT_RUN** |
| 候选签收 | **不可签收**，等待格式修复、补测与新 SHA 冻结 |

本阶段只读分析；未修改实践线文件、未推送、未创建/合并 PR。完成后停止，等待候选 SHA 冻结。
