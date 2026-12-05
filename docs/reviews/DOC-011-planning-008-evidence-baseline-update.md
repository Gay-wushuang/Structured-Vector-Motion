# DOC-011 · PLANNING-008 决策体系证据基线更新

| 项目 | 内容 |
| --- | --- |
| 状态 | **修订报告 · DRAFT · 未批准 · 非规范** |
| 日期 | 2026-12-04 |
| 工作线 | DOCUMENTATION |
| 任务基线 / 当前 HEAD | `70a401f817551cbeee7cfc160e476dbdc32c354d` |
| 前版 | [DOC-010S](DOC-010S-planning-008-decision-system-revision.md)（历史基线 `b133638`） |
| 直接依据 | [DOC-010R](DOC-010R-independent-review.md)、[A-012](../../prototype/mask_geometry/A-012.md)、[A-013](../../prototype/mask_geometry/A-013.md)、[CI-011](ci-011-a-domain-actions-report.md) |
| 修改范围 | 仅 DOC-010S 的证据基线增量、DOC-011 修订报告、审查响应矩阵、证据基线更新记录 |
| 用途 | 供策划线复核并签收证据基线；不批准任何 Decision ID |

> 本文件包含三部分：**A. DOC-011 修订报告**、**B. 审查意见响应矩阵**、**C. 证据基线更新记录**。
>
> 32 项决策保持不变；已批准 0 项；全部仍为 `待批准/DRAFT`（G-01 为形式确认）；P1、P3 核心、P3-H 均未签收。A-012/A-013 均为隔离实验/原型证据；A-013 未进入正式 Adapter。没有真实授权照片，因此没有制造真实数据实验结果。
>
> 未修改 Schema、Core、公共 API、B/C 接口、决策日志或任何已冻结规范；未自行批准任何决策。

---

# A. DOC-011 修订报告

## 0. 结论摘要

1. **证据基线已从 `b133638` 更新到 `70a401f`**；DOC-010S 正文保留历史值，新增 §1.4 增量说明。
2. **A-012 证据已纳入**：非二值校验修复、边缘/高噪声回归、峰值 RSS、Manifest validator 与 internal-only 策略；仍为隔离实验。
3. **A-013 证据已纳入**：Manifest validator 路径安全加固、20 项测试、0.2 外部标注提案；A-013 未进入正式 Adapter。
4. **CI-011 证据已纳入但未验证 GitHub 结果**：workflow 在 `70a401f` 已提交，本地 Windows 3.12 87 tests OK；四组 GitHub runner 的 run 结论无法取得，状态 `UNVERIFIED`。
5. **真实授权照片仍未验证**：A-013 的 `admission` 正例仍是 `test-fixture`；不得把合成图或测试夹具写成真实照片结果。
6. **`external_root` 缺失仍是准入风险**：当前只是 warning，`ok = true` 不代表外部字节已验证；formal admission 需要 fail-closed 或双状态。
7. **32 项 / 0 批准 / DRAFT / 三阶段未签收** 全部保持不变；A-012/A-013 不新增 Decision ID，不改变推荐方向。

## 1. 证据基线更新记录（摘要）

完整记录见 **Part C**。核心提交：

| Commit | 内容 | 状态 |
| --- | --- | --- |
| `b133638` | A-011、DOC-010R、真实照片接入规范 | DOC-010S 历史基线 |
| `2967524` | A-012 非二值校验、RSS、Manifest validator、internal-only 策略 | 已提交 |
| `70a401f` | A-013 路径安全、CI-011 workflow/报告、A-012 文档更新 | **当前 HEAD；远程 `origin/main` 已验证为同一 SHA** |

- DOC-010S 的 `任务基线` 仍标注 `b133638`，并新增 `证据基线更新 = 70a401f` 与 §1.4。
- DOC-010S 的 32 项、计数、角色、依赖、T 表不做重写；DOC-011 只追加证据。
- `T-10` 的 `b133638` 更新是历史任务；DOC-011 以 `U-01` 追加 `70a401f`，不覆盖 T-10。

## 2. A-012 证据

来源：[A-012](../../prototype/mask_geometry/A-012.md)。

| 事实 | 结果 | 对决策的影响 |
| --- | --- | --- |
| 非二值输入 | 0/1、0/128/255 均返回 `NON_BINARY_MASK`；0/255 正常 | 修复 A-011 静默接受缺陷；不改变 A-03/A-04 推荐 |
| 对角接触 | native 接受为 1 个 polygon；Python 集合 `NON_MANIFOLD_BOUNDARY` | 原生轮廓新增“自接触未拒绝”风险；A-04 仍不能直接采用 native |
| 1 像素噪声 | native 跳过 1 个退化轮廓，面积误差 -60%；Python 集合 2 polygon、误差 0 | 原生需显式回退/拒绝；A-04/A-05 风险证据 |
| 1×6 细线 | native `NATIVE_DEGENERATE_CONTOUR`；Python 集合面积 6 | native 不能表示细线；A-03/A-04 风险 |
| 复杂孔洞 | native 4 polygon、hole_counts `[3,1,1,0]`、层级 4，面积误差 -25.42%；Python 集合精确 | 拓扑可保留、面积不等价；A-04 风险 |
| 256² 高噪声 | native 1710 contours 仅保留 5 polygon，面积误差 -99.87%；Python 集合失败 | 两种 producer 都不适合高噪声；新增开放风险 |
| 峰值 RSS | Python 2048² 峰值约 2.10 GB、增量 1.88 GB；tracemalloc 仅 761 MB；native 4096² 增量 16.8 MB；native 2048² 高噪声增量 68.2 MB | A-011 的内存结论需按 RSS 修正；不改变决策推荐 |
| Manifest validator | 可执行 `admission`/`fixture`；13 项 A-012 测试 | 只加强 A-01/A-02 的真实数据准入边界 |

**A-012 未做**：没有真实授权照片；没有创建 Entity/Document/Track；没有接入正式 Adapter；没有改变 pixel-edge 语义。

## 3. A-013 证据

来源：[A-013](../../prototype/mask_geometry/A-013.md)。

| 事实 | 结果 | 对决策的影响 |
| --- | --- | --- |
| 路径穿越/绝对路径/符号链接逃逸 | `PATH_ESCAPE` / `PATH_INVALID` 拒绝；`external://` 也做 resolve + 根内检查 | 修复 A-012 validator 的安全缺陷；仍为原型 |
| `external_root` 未提供 | `EXTERNAL_ROOT_NOT_PROVIDED` warning；与“文件缺失”区分 | **开放风险**：formal admission 需 fail-closed/双状态 |
| 仓库派生/可见 Mask 缺失 | `DERIVED_FILE_MISSING` / `VISIBLE_FILE_MISSING` error | 公开仓库不能把缺失文件当可接受 |
| internal-only + 仓库派生路径 | 逐字段拒绝；不再依赖 `image.storage` 单字段 | 降低 V4 绕过 |
| internal-only 内联标注 | `complete_polygon`/`holes`/`layer` 在公开仓库拒绝 | 降低 V5 结构泄漏；0.1 下 fail-closed |
| 0.2 外部标注提案 | 只提案，未实现；不写入 Schema | 不改变 0.1 行为；不得静默放行 |
| 测试 | A-013 20/20；原型全量 87/87；ruff 通过 | 只提供原型证据 |

**A-013 边界**：Manifest validator 仍是 `prototype/mask_geometry/` 内的原型；**没有进入正式 Adapter**，没有成为 Artifact/Proposal/Revision 的接受边界。

## 4. CI-011 与真实 GitHub 运行核对

来源：[CI-011](ci-011-a-domain-actions-report.md)。

### 4.1 已核实

| 项目 | 事实 | 证据 |
| --- | --- | --- |
| Workflow | `quality` job 保留 4 组矩阵：Ubuntu/Windows × Python 3.11/3.12 | `.github/workflows/ci.yml` |
| A 域步骤 | 无条件执行 `unittest discover -s prototype/mask_geometry/tests`；失败上传日志 artifact | 同上 |
| 本地 | Windows 3.12 全量 87 tests OK；prototype ruff check/format 通过 | 本机执行 |
| 远程提交 | `git ls-remote origin refs/heads/main` = `70a401f` | 远程引用 |

### 4.2 未核实

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| GitHub Actions 四组 run 结论 | **UNVERIFIED** | GitHub API 返回 403；Actions HTML/TLS 查询失败；未取得 run ID、conclusion 或 artifact |
| Ubuntu 3.11/3.12、Windows 3.11 | **UNVERIFIED** | CI-011 报告明确说本地无法触发；只确认矩阵静态存在 |
| CI-011 报告“未推送/未合并” | **已过期** | `70a401f` 已在 `origin/main`；报告写于 `2967524` |
| CI-011 的 A-013 lint 失败清单 | **已过期** | 当前 A-013 已提交，prototype `ruff check/format` 通过；不再复现 |

**结论**：CI-011 的本地 Windows 3.12 结果可记录；**不得**写成“GitHub Actions 四组通过”。真实 GitHub run 仍待有权限的策划/CI 负责人用 `gh run list` 或 Actions UI 核对。

## 5. 真实照片与 `external_root`

- **真实授权照片尚未验证**：仓库没有真实照片；A-013 的 `admission` 正例仍是 `test-fixture`。A-012/A-013 的所有准入测试均使用临时合成夹具，不构成真实数据实验结果。
- **`external_root` 缺失**：当前 validator 返回 warning，`ok = true` 只表示结构通过，不表示外部字节已验证。formal admission 应将其升级为阻塞，或区分“结构通过/字节已验证”双状态。
- **internal-only**：公开仓库只允许 `external://` 引用且不得内联结构；0.1 下 internal-only 外部标注是 fail-closed，0.2 提案未实现。
- A-013 未进入正式 Adapter；真实照片准入仍不能作为 P1/P3 证据。

## 6. 32 项状态保持不变

| 项目 | 状态 |
| --- | --- |
| 32 项数量 | 32（A 6 + DQ 13 + CS 6 + G 7） |
| 已批准 | **0** |
| 决策状态 | 31 项 `待批准（DRAFT）`；G-01 `待批准（形式确认）` |
| P1 | 未签收；23 无条件 + 2 条件，上限 25 |
| P3 核心 | 未签收；20 项 |
| P3-H | 未签收；默认 31、上限 32 |
| D-A9/D-A10/D-A11 | 仍为 32 项外的独立关联决策，未批准 |
| A-012/A-013 | 不新增 Decision ID，不改变推荐方向 |

---

# B. 审查意见响应矩阵

## 7. DOC-010R S-01…S-19 响应

DOC-010S 已逐项应用；DOC-011 只追加证据基线/新证据影响。状态定义：`已应用` = 文本落点已存在；`已更新` = DOC-011 追加证据；`保持不变` = 新证据不改变结论。

| 建议 | DOC-010S 响应 | DOC-011 增量 | 状态 |
| --- | --- | --- | --- |
| S-01 基线/证据 | §1.1–§1.3、T-10 | 基线 `b133638 → 70a401f`；增补 A-012/A-013/CI-011 | **已更新** |
| S-02 T-13/T-14 循环 | §7.5/§7.6 拆任务 | 无变化 | 已应用 |
| S-03 A 组无批准任务 | T-08A/T-08B | 无变化 | 已应用 |
| S-04 条件 P1 无任务 | T-13C/T-13D | 无变化 | 已应用 |
| S-05 T-15/T-16 缺 T-14A | T-14C/T-15/T-16 | 无变化 | 已应用 |
| S-06 T-18/T-26 倒置 | T-18A/T-26 | 无变化 | 已应用 |
| S-07 T-22 重复 DQ-11 | T-22 | 无变化 | 已应用 |
| S-08 T-19 顺序/重复 | T-19A/T-19B | 无变化 | 已应用 |
| S-09 DR-36 B6R | §1.2/§10.3 | A-012/A-013 不涉及 B6R | 已应用 |
| S-10 DR-41 DQ-10/13 | §10.3/T-22 | 无变化 | 已应用 |
| S-11 §7.2 #4 | 修正直接边 | 无变化 | 已应用 |
| S-12 §7.3 箭头 | 改为顺序说明 | 无变化 | 已应用 |
| S-13 P3-H 31/32 | §5.1/§5.2 | 无变化 | 已应用 |
| S-14 G-02 缺 DB | §6.2/§10.5 | 无变化 | 已应用 |
| S-15 CI 规则 | §6.3 | 无变化 | 已应用 |
| S-16 C7 映射/闭环 | §9/T-20/T-20A | CI-011 不关闭 C7 P1/P2 | 已应用 |
| S-17 D-A12 落点 | §2.5/§4 | 无变化 | 已应用 |
| S-18 DOC-003C 签收项 6 | §2.6/§3.6 | 无变化 | 已应用 |
| S-19 角色/摘要 | §6.2/§6.3 | 无变化 | 已应用 |

## 8. A-012/A-013/CI-011 新增审查项

| ID | 来源 | 审查意见/风险 | DOC-011 响应 | 状态 |
| --- | --- | --- | --- | --- |
| R-A012-01 | A-012 | 非二值输入曾静默接受 | 已修复并测试 0/1、0/128/255 | 已关闭 |
| R-A012-02 | A-012 | 只报 tracemalloc 低估内存 | 已补峰值 RSS；2048² 约 2.10 GB | 已记录 |
| R-A012-03 | A-012 | 对角接触 native 接受、高噪声 native 丢 99.87%、Python 集合失败 | 记录为开放风险；不得替换 pixel-edge | **开放** |
| R-A012-04 | A-012 | 真实照片准入无执行校验 | Manifest validator + 13 项测试 | 已应用 |
| R-A013-01 | A-013 | `external://` 路径可穿越/绝对/符号链接逃逸 | 已修复 `PATH_ESCAPE`/`PATH_INVALID` | 已关闭 |
| R-A013-02 | A-013 | `external_root` 缺失与文件缺失混淆 | 已区分 `EXTERNAL_ROOT_NOT_PROVIDED` warning / `EXTERNAL_FILE_MISSING` error | 部分关闭（warning 仍是风险） |
| R-A013-03 | A-013 | internal-only 内联标注/仓库派生路径泄漏 | 已逐字段拒绝 | 已关闭 |
| R-A013-04 | A-013 | 0.2 外部标注未实现 | 记录为提案；0.1 fail-closed | **开放（提案）** |
| R-A013-05 | A-013 | 真实 `admission` 正例未验证 | 记录“真实授权照片尚未验证” | **开放** |
| R-CI011-01 | CI-011 | workflow 未纳入 A 域测试 | 已在 `70a401f` 提交 | 已关闭 |
| R-CI011-02 | CI-011 | 四组 GitHub runner 未验证 | 记录 `UNVERIFIED`；未取得 run ID | **开放** |
| R-CI011-03 | CI-011 | 报告称“未推送/未合并” | 已过期：`origin/main = 70a401f` | 已更正 |
| R-CI011-04 | CI-011 | A-013 lint 失败清单 | 当前 prototype ruff 通过；清单已过期 | 已更正 |
| R-CI011-05 | CI-011 | 本地只有 Windows 3.12；报告中的 2 skipped 已过期 | 记录 3 组环境 `UNVERIFIED`；当前本地 87 OK、0 skip | **开放** |

**统计**：DOC-010R 19/19 已应用（S-01 已更新）；新增 14 项中 7 项关闭/更正、2 项记录/部分关闭、5 项开放（高噪声、0.2 提案、真实照片、GitHub run、环境覆盖）。

---

# C. 证据基线更新记录

## 9. 提交与产物

| 项目 | 值 |
| --- | --- |
| 当前 HEAD | `70a401f817551cbeee7cfc160e476dbdc32c354d` |
| 远程 `origin/main` | `70a401f817551cbeee7cfc160e476dbdc32c354d`（`git ls-remote` 验证） |
| DOC-010S 历史基线 | `b133638d6416931b793c75d6d7f308481b0d999d` |
| A-012 提交 | `29675244270e112a1e7134b83744b8ff15e9e4aa` |
| A-012 报告 | [A-012.md](../../prototype/mask_geometry/A-012.md) |
| A-013 报告 | [A-013.md](../../prototype/mask_geometry/A-013.md) |
| CI-011 报告 | [ci-011-a-domain-actions-report.md](ci-011-a-domain-actions-report.md) |
| Workflow | [.github/workflows/ci.yml](../../.github/workflows/ci.yml) |
| 真实照片规范 | [REAL_PHOTO_INTAKE.md](../../prototype/mask_geometry/data/a011/REAL_PHOTO_INTAKE.md) |
| internal-only 策略 | [INTERNAL_ONLY_POLICY.md](../../prototype/mask_geometry/data/a012/INTERNAL_ONLY_POLICY.md) |

## 10. 验证记录

| 检查 | 结果 | 边界 |
| --- | --- | --- |
| `unittest discover -s prototype/mask_geometry/tests` | 87/87 OK | Windows 3.12 本地；不是 GitHub runner |
| `ruff check prototype/mask_geometry` | 通过 | 仅 prototype |
| `ruff format --check prototype/mask_geometry` | 通过 | 仅 prototype |
| `git ls-remote origin refs/heads/main` | `70a401f` | 远程 SHA 已验证 |
| GitHub Actions run | 未取得 | API 403 / HTML TLS 失败；状态 `UNVERIFIED` |
| Ubuntu 3.11/3.12、Windows 3.11 | 未执行 | 3 组环境 `UNVERIFIED` |
| 真实照片 `admission` 正例 | 未执行 | 无授权真实照片 |

## 11. 不修改声明

本报告没有修改：

- `schema/`、`spec/`、`svm/`、`tests/`、B/C 接口。
- `SVM_DECISION_LOG.md` 或任何决策状态。
- A-012/A-013 的代码、测试、数据或策略。
- PLANNING-008、DOC-003A/B/C/D、CDC/ITP/QG/RACI。

本报告只修改 DOC-010S 的证据基线增量，并新增本文件。

本报告没有：

- 批准任何决策；32 项仍为待批准，已批准 0 项。
- 把任何推荐方案写成 `MUST`。
- 宣布 P1/P3/P3-H 通过。
- 把 A-013 写成正式 Adapter。
- 制造真实照片实验结果。
- 声称 GitHub Actions 四组已通过。

## 12. 待策划线签收

| 项目 | 当前结论 | 待签收 |
| --- | --- | --- |
| 证据基线更新到 `70a401f` | 已记录 |  |
| A-012/A-013/CI-011 证据纳入 | 已记录 |  |
| 32 项 / 0 批准 / DRAFT | 保持不变 |  |
| P1/P3/P3-H | 均未签收 |  |
| 真实照片准入 | 未验证 |  |
| `external_root` 缺失 | warning，开放风险 |  |
| GitHub Actions 四组 | `UNVERIFIED` |  |
| 是否接受 DOC-011 证据基线 | 未决定 |  |
