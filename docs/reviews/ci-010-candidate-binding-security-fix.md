# CI-010 · CandidateBinding 安全修复报告

基线：`b133638d6416931b793c75d6d7f308481b0d999d`
测试时 HEAD：`b133638d6416931b793c75d6d7f308481b0d999d`（本任务改动尚未提交，工作区为脏；形式验收需先提交并使用 `--require-clean`）
代码范围：仅 `tools/acceptance` 与 `tests/`。未修改 `svm/`、`schema/`、公共 API 或 Core；本文件是交付报告。

## 1. 修复前的问题

| 编号 | 问题 | 后果 |
| --- | --- | --- |
| S-1 | 显式 `--candidate-sha` 只做非空检查，直接写入绑定 | 可以声明一个与 checkout HEAD 无关的候选版本 |
| S-2 | 显式 SHA 路径把 `worktree_dirty` 置为 `None` | `--require-clean` 对显式 SHA 完全不生效 |
| S-3 | `git status` 失败时返回 `None`，被 `bool(None)` 当作干净 | 无法验证工作区时仍可能继续 |
| S-4 | 只有 CLI 解析绑定，stage 直接信任传入对象 | 手工构造的绑定可绕过 HEAD 与干净检查 |
| S-5 | summary 只比较 `candidate_sha` 字符串 | 未验证 HEAD 的报告也可能被汇总 |

## 2. 修复内容

### 2.1 `tools/acceptance/util.py`

- 新增 `_COMMIT_SHA`：只接受完整 40 或 64 位小写十六进制 commit。
- `CandidateBinding` 新增 `head_sha` 字段，区分“声明的候选”和“实际验证到的 HEAD”。
- `resolve()`：
  - 先校验显式 SHA 格式；非法值直接 `AcceptanceError`。
  - 始终执行 `git rev-parse --verify HEAD` 与 `git status --porcelain --untracked-files=normal`。
  - 显式 SHA 必须等于真实 HEAD。
  - 工作区脏时，`--require-clean` 必须失败；显式 SHA 不能绕过。
  - `git` 不可用、HEAD 不可解析、`git status` 失败，均视为无法验证并失败。
- 新增 `verify()`：在 PRODUCE/SCORE 真正开始前重新观察 HEAD 与工作区。
  - SHA 必须等于当前 HEAD。
  - 绑定记录的 `head_sha` 必须与当前 HEAD 一致。
  - 绑定记录的 `worktree_dirty` 若已过期则拒绝。
  - `require_clean` 再次检查真实工作区。
- `to_json()` 现在同时记录 `candidate_sha`、`head_sha`、`worktree_dirty`、`source`。

### 2.2 `tools/acceptance/stages.py`

- `produce()` 在读取任何 fixture 之前调用 `candidate.verify()`。
- `score()` 在评分前调用 `candidate.verify()`；失败时写出 `BLOCKED` 报告。
- `score()` 对比封存产物时新增：
  - `sealed.candidate.candidate_sha == scoring candidate_sha`
  - `sealed.candidate.head_sha == scoring head_sha`
  - 封存 `candidate_sha` 必须等于封存 `head_sha`
  - 封存必须记录 `worktree_dirty`；缺失即 `BLOCKED`
  - `--require-clean` 时，封存的生产工作区不得为脏
- 报告新增证据字段：`head_sha`、`candidate_source`、`candidate_verified`、`producer_head_sha`、`producer_candidate_source`、`producer_candidate_verified`。

### 2.3 `tools/acceptance/cli.py`

- `--produce-only` 现在把 `--require-clean` 传入 `stages.produce()`，不再只在 CLI 解析阶段检查一次。

### 2.4 `tools/acceptance/summary.py`

- 汇总时要求每份报告满足：
  - `candidate_sha == head_sha`
  - `candidate_verified is True`
  - `producer_candidate_sha == producer_head_sha`
  - `producer_candidate_verified is True`
- 任一报告未绑定已验证 HEAD，汇总为 `BLOCKED`。

## 3. 证据绑定说明

一次验收现在形成如下绑定链：

```text
git checkout HEAD
  -> CandidateBinding.head_sha
  -> CandidateBinding.candidate_sha（显式时必须等于 head_sha）
  -> CandidateBinding.worktree_dirty（真实 git status）
  -> produce-manifest.json.candidate
  -> acceptance-report.json.producer_* / candidate_*
  -> acceptance-summary.json（所有报告必须同一 candidate_sha，且均 verified）
```

封存产物仍绑定输入 SHA、truth digest、工具版本、产物 SHA 与生产命令；本次修复只强化候选版本与工作区状态，不改变这些既有摘要。

- 显式 SHA 与 HEAD 不一致：`BLOCKED`。
- 非法 SHA（短 SHA、大写、非十六进制、`HEAD`、空值）：`BLOCKED`。
- HEAD 或 `git status` 无法读取：`BLOCKED`。
- 脏工作区 + `--require-clean`：`BLOCKED`，显式 SHA 不例外。
- PRODUCE 与 SCORE 候选不同（包括 HEAD 在两个阶段之间移动）：`BLOCKED`。
- 旧封存缺少 `head_sha` 或 `worktree_dirty`：`BLOCKED`，不视为可验证证据。

## 4. 新增负向测试

`tests/test_acceptance_binding.py`（13 项）：

- 干净工作区解析真实 HEAD。
- 显式 SHA 等于 HEAD 时通过；不等时失败。
- 非法 SHA：空值、短 SHA、大写、非十六进制、`HEAD`、尾巴污染。
- 受控文件修改与未跟踪文件均使工作区判定为脏。
- 脏工作区 + `--require-clean` 失败。
- 脏工作区 + 显式 SHA + `--require-clean` 仍失败（绕过测试）。
- 非 git 目录无法验证 HEAD。
- 解析后工作区变化导致绑定过期。
- 手工构造绑定必须被 stage 重新验证。
- PRODUCE 在脏显式绑定 + `--require-clean` 时拒绝。
- 两个 commit 的仓库中，PRODUCE 使用 A、SCORE 使用 B，报告 `BLOCKED` 且记录双方 SHA。
- CLI 非法 SHA 与错误 SHA 均返回 `BLOCKED`（exit 2）。

`tests/test_acceptance_pipeline.py` 同步更新：

- 所有端到端运行使用 `CandidateBinding.resolve()` 的真实 HEAD 绑定。
- 未验证候选绑定评分返回 `BLOCKED`。
- summary 测试补充 verified 字段；跨候选汇总仍为 `BLOCKED`。

## 5. 测试结果

```text
python -m unittest tests.test_acceptance_binding -v
Ran 13 tests ... OK

python -m unittest tests.test_acceptance_fixtures tests.test_acceptance_scoring \
  tests.test_acceptance_pipeline tests.test_acceptance_binding
Ran 35 tests ... OK

python -m unittest discover -s tests
Ran 573 tests in 560.149s
OK (skipped=1)

python -m pyright --pythonpath .venv/Scripts/python.exe
0 errors, 0 warnings, 0 informations
```

本次改动文件的 Ruff 检查通过。仓库级 `ruff format --check .` 仍会指出 `prototype/mask_geometry/manifest_validation.py`，该文件属于其他工作线且不在本任务范围内，未修改。

## 6. 复现命令

```powershell
# 先构建 D/V Fixture（如尚未生成）
python -m tools.acceptance.fixtures --output build/acceptance-fixtures --domain a --split dev --replace

# 形式验收：必须在干净工作区，且 PRODUCE/SCORE 都带 --require-clean
$sha = git rev-parse HEAD

python -m tools.acceptance.gt_a `
  --manifest build/acceptance-fixtures/a-dev@0.1/manifest.json `
  --produce-only --output build/acceptance/a-dev `
  --candidate-sha $sha --require-clean

python -m tools.acceptance.gt_a `
  --manifest build/acceptance-fixtures/a-dev@0.1/manifest.json `
  --score-only --input build/acceptance/a-dev `
  --report build/acceptance/a-dev-report.json `
  --candidate-sha $sha --require-clean

# 负向：脏工作区 + 显式 SHA
git status --short   # 非空
python -m tools.acceptance.gt_a ... --candidate-sha $sha --require-clean
# 预期 BLOCKED / exit 2

# 负向：错误 SHA
python -m tools.acceptance.gt_a ... --candidate-sha 0000000000000000000000000000000000000000
# 预期 BLOCKED / exit 2
```
