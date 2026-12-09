# B-009 · B 域时序运动开发集 / 验证集验收报告

日期：2026-12-02 · 基线：`831cc73a5dde1e418315299e665da839bab7fbcc`

本报告只记录 `tools/acceptance/gt_b.py` 在 B 域开发集与验证集上的实际运行结果。未修改 A/C 接口、Core、Document Schema、Proposal Acceptor 或任何公共 API；未建立 B→C Motion Hint 正式接口。

## 0. 结论摘要

| 项 | 结果 |
| --- | --- |
| 开发集 `b-dev@0.1` | 2 个用例，聚合状态 `MEASURED`，0 FAIL / 0 BLOCKED |
| 验证集 `b-validation@0.1` | 2 个用例，聚合状态 `MEASURED`，0 FAIL / 0 BLOCKED |
| E0 结构检查 | 全部 PASS（可见观测覆盖、身份/绑定/Track 目标、假观测、Failure Interval、采样 tick 完整性） |
| E3 数值指标 | 全部 `MEASURED`，未判定 PASS/FAIL（阈值未批准） |
| 正式验收 | 不成立：`thresholds_approved = false`，且工作区存在其他领域未提交修改 |

结论的范围：本次运行证明了在 4 个受控解析 SVG 恢复夹具上，显式身份提升、四类 Track 目标、缺失 tick 的 Failure Interval 与会话观测记录一致；数值误差为 `10^-10` 量级。它**不**证明遮挡/重新出现、诱饵歧义、关键帧候选或跨缺口非线运动的验收能力。

## 1. 候选绑定与环境

- `candidate_sha`：`831cc73a5dde1e418315299e665da839bab7fbcc`（显式传入；`worktree_dirty` 记为 `null`）
- 说明：运行期间工作区存在其他实践线（A-009 / C-009）的未提交修改；B 生产路径只导入 `svm`，未导入 `prototype/*`，因此 B 结果不受这些文件影响。但正式验收要求干净工作区，本次不构成正式验收。
- 环境：Windows-11-10.0.26200，CPython 3.12.10，shapely 2.1.2，svgpathtools 1.8.0，jsonschema 4.26.0，numpy 2.5.5，Pillow 12.3.0，opencv-python-headless 4.14.0.94。

## 2. 数据集与命令

夹具由 `tools/acceptance/fixtures.py` 确定性生成，并执行了 `--check-splits` 跨 split 字节不相交检查（通过）。

| split | dataset_id | fixture manifest SHA-256 | truth digest | 用例 |
| --- | --- | --- | --- | --- |
| dev | `b-dev@0.1` | `sha256:a157ff569b5b37f44795fde7c84209d172586b401a986b83f77531f77a7d61bd` | `sha256:fb23900465c91d6486a348b44f18f55dcd2f70a4a3cbd14f28f0abd74e2c0c6a` | B-P-01 full-motion (seed 2101)，B-P-02 sparse-occlusion (seed 2102) |
| validation | `b-validation@0.1` | `sha256:64efdeefe3cd0eb8b332aedfd2693c98e9c40fbcf41a6d07a2076b8c9c883f45` | `sha256:b67b3a46723a3de835926d2f6b550ddb064743bc110a62bd4f768318f856411a` | B-P-11 reverse-hold (seed 2201)，B-P-12 multi-gap (seed 2202) |

执行命令：

```powershell
.\.venv\Scripts\python.exe -m tools.acceptance.fixtures --output build/gt-b/fixtures --domain b --split all --check-splits
.\.venv\Scripts\python.exe -m tools.acceptance.gt_b --manifest build/gt-b/fixtures/b-dev@0.1/manifest.json --produce-only --output build/gt-b/prod-dev --candidate-sha 831cc73a5dde1e418315299e665da839bab7fbcc
.\.venv\Scripts\python.exe -m tools.acceptance.gt_b --manifest build/gt-b/fixtures/b-dev@0.1/manifest.json --score-only --input build/gt-b/prod-dev --report build/gt-b/report-dev.json --candidate-sha 831cc73a5dde1e418315299e665da839bab7fbcc
# validation 同构，见 build/gt-b/report-validation.json
```

封存摘要：

| 项 | 开发集 | 验证集 |
| --- | --- | --- |
| production manifest SHA-256 | `sha256:f4f0124b479d73c8b011d62fecb221530a745285b90f7b5a05ee61c2ba100f3c` | `sha256:33ec1863a7a294882a4ee6ce352488c09d17a2e7b1271654a760b66a7c06e094` |
| production view digest | `sha256:1ee825ddba5cb1af2847645cf663c134393bab3b074b9707a520621cc99348d7` | `sha256:3699e4cd73ea8b708293aa61fa2d9f8daa6e2bfaa3fa9b425537163872079b8` |
| outputs digest | `sha256:4c1b13e3c0f6fca5b267dbfa9d01ba078695fd93aefdfba0c8809b92179a6e9e` | `sha256:dac05960f83ee442b93865096a5c0558b15b000356adeb8a1af362486de1e460` |

确定性复核：开发集在全新封存目录重复执行 PRODUCE，`products` 列表的规范摘要完全一致（`True`）。

## 3. 开发集报告

聚合：`passed=0, failed=0, blocked=0, measured=2, not_applicable=0, status=MEASURED`。两个用例均为 `MEASURED`，`first_failure=null`，`first_blocker=null`。

### 3.1 B-P-01（full-motion）

观测 tick：`0, 12, 24, 36`；采样 tick：`0..36`（37 个）；Track：4 条（`translate.x`、`translate.y`、`rotation_degrees`、`scale`），均为 `linear`，目标均为绑定 Group；Temporal Identity：1 个；Binding：1 个。

| 指标 | 状态 | 实际值 |
| --- | --- | --- |
| B-M1 可见观测覆盖 | PASS | 1.0 |
| B-M6a 身份/绑定/Track 目标错误 | PASS | 0 |
| B-M7 假观测 | PASS | 0 |
| B-M9 Failure Interval | PASS | 期望与实际均为 `[[1,11],[13,23],[25,35]]` |
| B-M11.sampled_ticks 缺失 | PASS | `[]` |
| B-M2 平移误差（观测 tick） | MEASURED (E3) | n=4，mean `6.403882561881651e-11` px，max `2.061552983382475e-10` px，RMSE `1.0606602595392375e-10` px |
| B-M3 旋转误差（观测 tick） | MEASURED (E3) | n=4，mean 0，max 0，RMSE 0 deg |
| B-M4 等比缩放误差（观测 tick） | MEASURED (E3) | n=4，mean `2.385064368226608e-12`，max `7.000178214866537e-12`，RMSE `3.723388835356058e-12` |
| B-M5.observed 轨迹误差 | MEASURED (E3) | 与 B-M2 相同；最大值出现在 tick 24 |
| B-M5.interpolated 轨迹误差 | MEASURED (E3) | n=33，mean `8.109555675077195e-11` px，max `1.9003011012216244e-10` px（tick 23），RMSE `9.941943993386691e-11` px |

### 3.2 B-P-02（sparse-occlusion）

观测 tick：`0, 6, 12, 24, 30, 36`；采样 tick 37 个；Track 4 条；Identity 1 个；Binding 1 个。

| 指标 | 状态 | 实际值 |
| --- | --- | --- |
| B-M1 | PASS | 1.0 |
| B-M6a | PASS | 0 |
| B-M7 | PASS | 0 |
| B-M9 | PASS | `[[1,5],[7,11],[13,23],[25,29],[31,35]]` |
| B-M11.sampled_ticks | PASS | `[]` |
| B-M2 | MEASURED (E3) | n=6，mean `1.0331979754455968e-10` px，max `2.4999735614983365e-10` px（tick 30），RMSE `1.3228746460967427e-10` px |
| B-M3 | MEASURED (E3) | n=6，mean `3.167125820861353e-11` deg，max `9.99875737761613e-11` deg，RMSE `4.60070899805201e-11` deg |
| B-M4 | MEASURED (E3) | n=6，mean `2.9627411635146927e-12`，max `7.670752921740132e-12`，RMSE `3.951200037700627e-12` |
| B-M5.observed | MEASURED (E3) | 与 B-M2 相同 |
| B-M5.interpolated | MEASURED (E3) | n=31，mean `6.826286335178091e-11` px，max `1.9184997477756625e-10` px（tick 29），RMSE `8.048942655527331e-11` px |

## 4. 验证集报告

聚合：`passed=0, failed=0, blocked=0, measured=2, not_applicable=0, status=MEASURED`。两个用例均为 `MEASURED`，`first_failure=null`，`first_blocker=null`。

### 4.1 B-P-11（reverse-hold）

观测 tick：`0, 10, 20, 30`；采样 tick `0..30`（31 个）；Track 4 条；Identity 1 个；Binding 1 个。`10->20` 的位移为 `[0,0]`，对应 hold 段。

| 指标 | 状态 | 实际值 |
| --- | --- | --- |
| B-M1 | PASS | 1.0 |
| B-M6a | PASS | 0 |
| B-M7 | PASS | 0 |
| B-M9 | PASS | `[[1,9],[11,19],[21,29]]` |
| B-M11.sampled_ticks | PASS | `[]` |
| B-M2 | MEASURED (E3) | n=4，mean `1.7969912306901217e-10` px，max `2.69259087288414e-10` px（tick 10），RMSE `2.1065444690727551e-10` px |
| B-M3 | MEASURED (E3) | n=4，mean 0，max 0，RMSE 0 deg |
| B-M4 | MEASURED (E3) | n=4，mean `1.4773182677174646e-12`，max `2.708722135480457e-12`，RMSE `1.7648610959685178e-12` |
| B-M5.observed | MEASURED (E3) | 与 B-M2 相同 |
| B-M5.interpolated | MEASURED (E3) | n=27，mean `2.092668897668957e-10` px，max `2.69259087288414e-10` px（tick 11），RMSE `2.2070059238497048e-10` px |

### 4.2 B-P-12（multi-gap）

观测 tick：`0, 6, 18, 24, 36`；采样 tick 37 个；Track 4 条；Identity 1 个；Binding 1 个。最长缺口为 `7..17`（11 个 tick），另有 `25..35`（11 个 tick）。

| 指标 | 状态 | 实际值 |
| --- | --- | --- |
| B-M1 | PASS | 1.0 |
| B-M6a | PASS | 0 |
| B-M7 | PASS | 0 |
| B-M9 | PASS | `[[1,5],[7,17],[19,23],[25,35]]` |
| B-M11.sampled_ticks | PASS | `[]` |
| B-M2 | MEASURED (E3) | n=5，mean `8.162332537796177e-11` px，max `2.00003569261753e-10` px（tick 36），RMSE `1.1619050375603191e-10` px |
| B-M3 | MEASURED (E3) | n=5，mean `3.799982550845016e-11` deg，max `8.998313205665909e-11` deg，RMSE `5.19572558517928e-11` deg |
| B-M4 | MEASURED (E3) | n=5，mean `2.5191404517954654e-12`，max `8.61732907253554e-12`，RMSE `4.1509354087730076e-12` |
| B-M5.observed | MEASURED (E3) | 与 B-M2 相同 |
| B-M5.interpolated | MEASURED (E3) | n=32，mean `8.274241790849345e-11` px，max `1.8333423668095552e-10` px（tick 35），RMSE `9.505519597581436e-11` px |

## 5. 七项重点检查

### 5.1 Temporal Correspondence

每个相邻观测对都恰好产出 1 个 `SUPPORTED`、0 个 `UNCERTAIN`、0 个 `REJECTED`。支持分数与分项证据：

| 用例 | 观测对 | support / conflict | centroid_proximity | size_similarity | color / type | source_margin | ambiguity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B-P-01 | 0→12 | 0.829454 / 0.170546 | 0.783070 | 0.635364 | 1.0 / 1.0 | 0.829454 | 0.0 |
| B-P-01 | 12→24 | 0.793565 / 0.206435 | 0.674604 | 0.699966 | 1.0 / 1.0 | 0.793565 | 0.0 |
| B-P-01 | 24→36 | 0.801933 / 0.198067 | 0.777052 | 0.511300 | 1.0 / 1.0 | 0.801933 | 0.0 |
| B-P-02 | 0→6 | 0.922267 / 0.077733 | 0.907645 | 0.819133 | 1.0 / 1.0 | 0.922267 | 0.0 |
| B-P-02 | 6→12 | 0.909913 / 0.090087 | 0.884955 | 0.808417 | 1.0 / 1.0 | 0.909913 | 0.0 |
| B-P-02 | 12→24 | 0.828307 / 0.171693 | 0.722936 | 0.764928 | 1.0 / 1.0 | 0.828307 | 0.0 |
| B-P-02 | 24→30 | 0.908786 / 0.091214 | 0.837302 | 0.910000 | 1.0 / 1.0 | 0.908786 | 0.0 |
| B-P-02 | 30→36 | 0.914092 / 0.085908 | 0.823431 | 0.967737 | 1.0 / 1.0 | 0.914092 | 0.0 |
| B-P-11 | 0→10 | 0.907754 / 0.092246 | 0.876331 | 0.817028 | 1.0 / 1.0 | 0.907754 | 0.0 |
| B-P-11 | 10→20 | 1.0 / 0.0 | 1.0 | 1.0 | 1.0 / 1.0 | 1.0 | 0.0 |
| B-P-11 | 20→30 | 0.831880 / 0.168120 | 0.769911 | 0.677101 | 1.0 / 1.0 | 0.831880 | 0.0 |
| B-P-12 | 0→6 | 0.886485 / 0.113515 | 0.853472 | 0.762113 | 1.0 / 1.0 | 0.886485 | 0.0 |
| B-P-12 | 6→18 | 0.862228 / 0.137772 | 0.800000 | 0.761142 | 1.0 / 1.0 | 0.862228 | 0.0 |
| B-P-12 | 18→24 | 0.908994 / 0.091006 | 0.858579 | 0.863167 | 1.0 / 1.0 | 0.908994 | 0.0 |
| B-P-12 | 24→36 | 0.873913 / 0.126087 | 0.783070 | 0.857659 | 1.0 / 1.0 | 0.873913 | 0.0 |

**限制**：所有夹具每帧只有 1 个 primitive，`source_margin`/`target_margin` 等于 support 本身（无竞争者），`ambiguity = 0`。因此这些 `SUPPORTED` **不能**证明系统能在外观相似或位置接近的候选之间正确判定身份连续；它们只证明单候选情形下证据可被生成。当前支持公式中 centroid proximity 权重 0.45、size 0.20、color 0.20、type 0.15，本质上仍是接近度/外观信号。本次运行不把该结果当作身份连续性的证明。

### 5.2 Temporal Identity Promotion

- 4 个用例均只产生 1 个 Temporal Identity；相邻观测对提升出的 identity ID 完全相同（例如 B-P-01 全部为 `temporal-identity:347a0bed...`，B-P-12 全部为 `temporal-identity:1b994c13...`）。
- 提升通过显式 `inference_ids` 选择完成，没有自动提升。
- 生产者在任一观测对的支持候选数不等于 1 时直接报错终止（fail-closed），不会猜测身份。
- **限制**：没有冲突身份、交叉绑定、诱饵或错误 inference 的负例；B-M6b（自动跟踪身份切换）未实现。单候选下 identity 连续是构造结果，不是被对抗验证的能力。

### 5.3 Translation / Rotation / Scale

- 4 个用例均生成 4 条 Track：`translate.x`、`translate.y`、`rotation_degrees`、`scale`，全部 `linear`，全部绑定同一个显式 Group；B-M6a 错误数为 0。
- 观测 tick 误差上限：平移 `2.69259087288414e-10` px，旋转 `9.99875737761613e-11` deg，缩放 `8.61732907253554e-12`。均远小于 028 夹具的 `1e-8` 解析恢复精度量级（B-T1），但这些数值由各自夹具测量，不能外推为通用精度承诺。
- `reverse-hold` 的 hold 段（10→20）位移为 `[0,0]`，Track 在该段保持常量，未出现漂移。
- 未覆盖：Camera、多个对象、光栅/视频来源（035 S11B、037 S11C）。

### 5.4 缺失帧与 Failure Interval

- 4 个用例的 Failure Interval 与独立真值**逐 tick 精确相等**（B-M9 全 PASS）：
  - B-P-01：`[1,11] [13,23] [25,35]`
  - B-P-02：`[1,5] [7,11] [13,23] [25,29] [31,35]`
  - B-P-11：`[1,9] [11,19] [21,29]`
  - B-P-12：`[1,5] [7,17] [19,23] [25,35]`
- 所有区间的 `state` 均为 `MISSING`，`reason` 均为 `no_observation`。
- 观测记录只包含真实提供的帧；假观测 B-M7 = 0。
- **限制**：评分器只比较区间端点，不比较 `state`/`reason`；也没有 `OCCLUDED`、`OUT_OF_FRAME`、`UNKNOWN` 区间，无法区分"缺失"与"遮挡"。自然视频容差未定义（E4）。

### 5.5 遮挡与重新出现

- **未验证**。夹具真值只使用 `VISIBLE` 与 `INTERPOLATED` 两种可见性；`sparse-occlusion` 场景族实际只是稀疏采样，被提供的每一帧都完整包含可见目标，没有任何遮挡帧或出画帧。
- 评分器没有实现 B-M8（遮挡后恢复）；没有首帧/末帧无邻帧、单帧遮挡、遮挡等于窗口长度、诱饵重识别等边界用例。
- 生产者在缺口期间不会输出 `OBSERVED`，但它也从未收到遮挡输入，因此"遮挡时必须 UNKNOWN"这一规则没有被实际执行验证。

### 5.6 关键帧候选

- **未纳入验收**。`gt_b` 的生产者没有调用 `KeyframeCandidateInferenceAdapter`；它把每个观测 tick 直接写成一条 keyframe（每个 Track 的 keyframe 数 = 观测帧数，例如 B-P-12 为 5 个）。
- 恢复出的 keyframe 值带 `10^-10` 量级浮点噪声（如 B-P-12 的 `translate.x` 在 tick 18 为 `19.99999999985`），但没有候选区间、候选合并、候选拒绝或阈值判定。
- `spec/62` 的候选推断与 `tests/test_keyframe_candidate_inference.py` 存在，但不属于本验收入口；真值 schema、指标 ID 与评分器均无对应项。

### 5.7 轨迹与 Ground Truth 的差异

- 观测 tick 的平移误差见 B-M2/B-M5.observed；最大值出现在各用例的最后一或多个观测点，量级 `10^-10` px。
- 非观测 tick 单独记为 B-M5.interpolated，未计入观测精度；B-M7 保证它们不会被报告为 `OBSERVED`。
- **限制**：夹具真值本身在观测 tick 之间是线性函数，而恢复出的 Track 也是线性插值，所以缺口内的低误差是构造使然，不能证明缺口内真实运动为线性的场景。B-M5.interpolated 没有候选阈值。

## 6. 尚未具备正式验收条件的项目

1. **全部数值阈值未批准**：报告 `thresholds_approved = false`。B-M2/B-M3/B-M4/B-M5 为 E3，只能 `MEASURED`，不能判定 `PASS`；B-T4/B-T6 仍待 V/H 校准。
2. **正式候选绑定**：工作区存在其他领域未提交修改，未以 `--require-clean` 运行；本次只能算 D/V 测量，不能作为正式验收结论。
3. **遮挡与重新出现**：无 `OCCLUDED`/`OUT_OF_FRAME`/`UNKNOWN` 夹具，B-M8 未实现，遮挡恢复率（B-T6）无实际数值。
4. **身份歧义与诱饵**：无多候选、相同外观、位置接近诱饵；Temporal Correspondence 的 margin/ambiguity 机制未被对抗测试；B-M6b 未实现。不得用本次单候选 `SUPPORTED` 推论身份连续能力。
5. **Failure Interval 语义**：只比较区间端点，未比较 `state`/`reason`；无自然视频容差（E4）。
6. **关键帧候选**：无验收用例、真值、指标或评分实现；当前只是逐观测 tick 直接写 keyframe。
7. **Motion 参数/几何误差（B-M10）**：评分器未实现；只比较 Group 变换采样值，没有比较变换后的顶点/轮廓几何。
8. **确定性与真值隔离（B-M11 完整项）**：评分器只检查采样 tick 完整性；证据 ID 稳定性、重复运行字节一致、生产进程未读取真值均未由验收工具断言（本次仅手工复核了开发集重复 PRODUCE 的 products 摘要一致）。
9. **跨缺口插值规则**：恢复 Document 的线性 Track 会跨越 MISSING 区间求值；验收只在"观测记录"层禁止假观测，并在 B-M5.interpolated 单列误差，没有阈值或负例验证"不得跨越不可用区间自动插值"的更强语义。
10. **其他 B profile 未接入**：028–039 受控夹具（含 032 重复帧、035 S11B、037 S11C、Camera）、研究型 48 帧平移/遮挡/诱饵、R1-002 Motion 来源均只存在于单元测试或原型，未进入 `gt_b` 的 D/V manifest。

## 7. 证据文件

- 开发集密封产物：`build/gt-b/prod-dev/`（`produce-manifest.json`、`production-view.json`、`products/B-P-01/*`、`products/B-P-02/*`）
- 验证集密封产物：`build/gt-b/prod-validation/`
- 开发集报告：`build/gt-b/report-dev.json`
- 验证集报告：`build/gt-b/report-validation.json`
- 确定性复核产物：`build/gt-b/prod-dev-repeat/`
