# B 领域任务 6 · Temporal Motion 实现与测试报告

基线：`f4365ffe3f677f88f326d811168e4e6d2779d852` · 2026-12-02 · B 领域独立实现报告。

本文记录 B 领域时序身份的补充实现、Mock Fixtures、可执行测试和已知限制。本文不冻结跨域接口，不修改 Document Schema、Core、公共 Change 或 A/C 领域实现。

## 1. 范围与交付

| 交付 | 路径 |
| --- | --- |
| B 内部遮挡/失败区间证据模块 | [svm/temporal_evidence.py](../../svm/temporal_evidence.py) |
| Mock Fixtures | [tests/fixtures/b_temporal_motion/](../../tests/fixtures/b_temporal_motion/) |
| 可执行测试 | [tests/test_b_temporal_motion.py](../../tests/test_b_temporal_motion.py) |
| 本报告 | `docs/reviews/b-temporal-motion-task6-report.md` |

本切片覆盖任务列出的九项重点：Temporal Correspondence、Temporal Identity、Motion Evidence、Translation / Rotation / Scale、Track / Keyframe、Occlusion Evidence、Tracking Failure Interval、Sparse Observation / 重复帧、低置信度 Abstention。其中遮挡证据、失败区间和覆盖率记录此前只有规范草案与研究原型，本次补充了可执行的 B 内部实现。

## 2. 实现边界

新增模块是纯函数式 B 内部记录构建器：

- 输入：已接受的 Temporal Identity 实际 `(tick, observation_id)` 绑定、显式计划 tick 日程、调用方显式可见性声明。
- 输出：确定性的遮挡区间、Tracking Failure Interval、覆盖率、弃权列表和内容摘要 ID。
- 不创建 Entity、Track、Keyframe、observation binding 或 Revision。
- 不读取 A 的 Mask、局部对象 ID 或摘要；不调用 C。
- 不改变现有 R0/R1/S0/S4、spec/55/spec/61、Track 作者化或 Document 格式。

核心不变量：

1. **缺失不是遮挡。** 未声明的缺失 tick 只能是 `UNKNOWN`，绝不生成遮挡区间。
2. **显式声明才成立。** `OCCLUDED` 必须显式给出原因，可选遮挡者引用；遮挡者是候选引用，不是自动验证。
3. **插值不是观测。** 两端有观测的缺失 tick 只进入 `interpolated_render_ticks`，不进入 `observed_bindings`，也不产生 Keyframe。
4. **不能凭局部 ID 或 Mask Digest 建立身份。** R0 只消费 `bounds`、`fill`、`primitive_type`；重复 observation ID 或额外 `local_object_id` / `mask_digest` 字段被拒绝。身份仍只能由显式 R1 建立。
5. **冲突原子拒绝。** 已绑定到不同 Temporal Identity 的观测不能通过桥接证据合并。
6. **失败区间端点闭合。** `first_tick` / `last_tick` 均包含；开放端单独标记，且不声称可插值。

## 3. 记录结构

`build_temporal_evidence()` 输出字段：

| 字段 | 含义 |
| --- | --- |
| `planned_ticks` | 调用方声明的严格递增计划日程 |
| `observed_bindings` | 实际存在的 Temporal Identity 绑定，按 tick 排序 |
| `missing_ticks` | 无绑定的 tick，含 `status`、`declared`、`reason`、可选 `occluder_reference` |
| `coverage.status` | `UNOBSERVED` / `SINGLE_OBSERVATION` / `PARTIALLY_OBSERVED` / `FULLY_OBSERVED` |
| `coverage.interpolated_render_ticks` | 可运行时插值、但无观测的 tick |
| `coverage.unbracketed_missing_ticks` | 首观测之前或末观测之后、无插值端点的 tick |
| `occlusion_intervals` | 连续 `OCCLUDED` tick；仅证据，`evidence_only: true` |
| `failure_intervals` | 连续缺失 tick；含首末 tick、原因明细、前后相邻观测、开放端标记 |
| `abstentions` | 证据不足的显式弃权 |

弃权原因当前包括：

- `motion/insufficient-observations`：少于两个实际观测，不能形成运动证据。
- `visibility/missing-cause-not-declared`：存在未声明原因的缺失 tick。
- `failure/mixed-failure-causes`：同一失败区间混合了遮挡与未知原因。
- `interpolation/no-bracketing-observations`：缺失区间没有前后观测端点。

`report_id` 由不包含自身的规范 JSON 计算 SHA-256；记录本身按规范 JSON 输出。

## 4. Mock Fixtures

所有 fixture 位于 `tests/fixtures/b_temporal_motion/`，使用固定画布、tick 日程、观测和图真值。

| Fixture | 场景 | 关键点 |
| --- | --- | --- |
| `normal-continuous-motion.json` | 正常连续运动 | 4 个相邻对，位移 `(6,2)`，5 个绑定 |
| `repeated-content.json` | 相同像素内容出现在不同时间 | 相同 bounds/fill，不同 observation ID；先证据后显式身份 |
| `brief-disappearance.json` | 对象短暂消失 | 缺失 12/36，未声明原因，应只产生 UNKNOWN 失败区间 |
| `occluded-reappearance.json` | 遮挡后重新出现 | 显式 `OCCLUDED` 与遮挡者引用，重新出现后绑定 |
| `similar-decoy-ambiguous.json` | 相似对象诱饵（歧义） | 两个等距同色诱饵，R0 必须弃权 |
| `unique-decoy-known-limitation.json` | 相似对象诱饵（唯一可见） | 记录外观证据无法区分唯一诱饵的已知限制 |
| `non-uniform-sampling.json` | 非均匀采样 | tick 为 0/7/30/31，无固定节奏假设 |
| `identity-conflict.json` | 身份冲突 | 两段已提升身份之间的支持桥接必须原子拒绝 |
| `bounds-only-insufficient-geometry.json` | 运动证据不足 | 无有序地标，S4 必须 `UNCERTAIN(insufficient_geometry)` |
| `rotation-scale-motion.json` | 旋转与等比缩放 | 有序地标给出 30°、1.5 倍与 `(10,10)` 位移 |

## 5. 场景与验收矩阵

| 要求 | 测试 | 主要断言 |
| --- | --- | --- |
| 正常连续运动 | `test_normal_continuous_motion_requires_explicit_identity_and_translation_evidence` | 每对 R0 为 `SUPPORTED`，位移匹配真值；R0 接受后无身份；显式 R1 后一个身份 5 个绑定；S0 区间位移匹配；无 Track |
| 相同像素内容不同时间 | `test_repeated_content_and_local_ids_never_create_identity` | 同内容不同 ID 仅产生证据；重复 observation ID 拒绝；额外 `local_object_id` / `mask_digest` 拒绝；显式 R1 后才绑定 0/12 |
| 对象短暂消失 | `test_brief_disappearance_abstains_without_an_occlusion_declaration` | 缺失 12/36 为 UNKNOWN 且 `declared=false`；无遮挡区间；有弃权；12/36 只标记为可插值 |
| 遮挡后重新出现 | `test_declared_occlusion_reappearance_is_evidence_only` | 遮挡区间 [12,12]、[36,36]；失败区间状态 OCCLUDED；遮挡者引用保留；身份仅绑定 0/24/48 |
| 缺口身份恢复 | `test_multi_gap_identity_never_binds_or_invents_missing_ticks` | 显式多缺口策略只绑定 0/24/48；policy 记录缺失 12/36；无动画/Keyframe 产生 |
| 相似对象诱饵（歧义） | `test_ambiguous_decoys_abstain_and_cannot_be_promoted` | 无 `SUPPORTED`；全部 `UNCERTAIN`；提升被拒绝且 Revision 不变 |
| 相似对象诱饵（唯一） | `test_unique_decoy_is_evidence_only_and_never_automatic_identity` | 外观证据可产生 `SUPPORTED`，但不自动创建身份；明确记录为已知限制 |
| 非均匀采样 | `test_non_uniform_sampling_uses_actual_pair_spacing` | 0→7、7→30、30→31 均按实际间距匹配；绑定 4 个 tick；无失败区间 |
| 身份冲突 | `test_identity_conflict_rejects_atomically` | 桥接两个已提升身份被拒绝；身份数、文档和 Revision 数不变 |
| 运动证据不足 | `test_bounds_only_observations_abstain_from_similarity` | S4 状态 `UNCERTAIN`，原因 `insufficient_geometry`，旋转/缩放值为空 |
| 少于两个观测 | `test_single_observation_abstains_from_motion` | `SINGLE_OBSERVATION` 与 `insufficient-observations` 弃权 |
| 错误目标绑定 | `test_wrong_target_binding_is_rejected_without_mutation` | 缺失身份、缺失 Group、缺少静态变换均拒绝；无 Revision 变化；合法绑定仍可成功 |
| 插值不得冒充观测 | `test_interpolation_is_not_an_observation` | tick 12 可被 Track 求值为插值，但只出现在 `interpolated_render_ticks`；无观测绑定；Keyframe tick 不变 |
| 旋转/缩放 | `test_rotation_and_scale_are_observed_from_ordered_landmarks` | 30°、1.5、`(10,10)` 在 `1e-6` 内匹配；仅追加证据，不创建 Track |
| 遮挡/失败记录约束 | `TemporalEvidenceRecordTest` 六个测试 | 规范 JSON 确定性、声明顺序无关、开放端弃权、输入冲突拒绝、插值不进入观测 |

## 6. 测试结果

本报告使用的本地环境：Windows，Python 3.12.10，仓库声明的 `dev,geometry,svg,trace,analysis` 依赖。`.venv` 为本地忽略目录。

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_b_temporal_motion -v
```

结果：**20 项全部通过**，耗时约 0.04 秒。

全量回归命令：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

结果：**524 项全部通过**，耗时 663.064 秒；其中本切片新增 20 项全部通过。工作区同时存在其他并行变更的测试文件，因此 524 不等同于基线 504 项与本切片 20 项的简单相加。日志中的 FFV1 解码告警来自既有视频负例，不影响退出码与通过结论。

静态检查：

```powershell
.\.venv\Scripts\python.exe -m ruff format --check svm/temporal_evidence.py tests/test_b_temporal_motion.py
.\.venv\Scripts\python.exe -m ruff check svm/temporal_evidence.py tests/test_b_temporal_motion.py
.\.venv\Scripts\python.exe -m pyright --pythonpath .venv\Scripts\python.exe
```

新增文件通过 Ruff 格式与 lint；全仓 Pyright 在指定 venv 解释器后为 0 错误、0 警告。直接运行 `python -m pyright` 而不指定解释器时，Pyright 的 Node 环境无法解析 Pillow、NumPy、Shapely、jsonschema 等可选依赖，属于本机路径配置问题，与新增模块无关。

逐场景计数（来自断言，不是统计抽样）：

| 指标 | 结果 |
| --- | --- |
| 正常运动支持配对 | 4/4 |
| 重复内容证据配对 | 1/1 |
| 歧义诱饵被错误支持 | 0 |
| 歧义诱饵被提升 | 0 |
| 身份冲突导致的部分合并 | 0 |
| 缺失 tick 被当作观测 | 0 |
| 插值 tick 被当作观测 | 0 |
| 遮挡区间与真值不一致 | 0 |
| 失败区间与真值不一致 | 0 |
| 错误绑定造成的 Revision 变化 | 0 |

## 7. 已知限制

1. **遮挡必须显式声明。** 本模块不发现遮挡者、不读取其他对象 Mask、不推断可见性；未声明的缺失只能是 UNKNOWN。
2. **失败区间只基于整数 tick 日程。** 不处理有理时间、timebase 换算、墙钟时长或末尾开放区间的业务含义；开放端只标记，不补观测。
3. **没有在线跟踪或跨镜头重识别。** 关联仍是两帧 R0 证据加显式 R1；本模块不自动串联多帧轨迹，也不跨越未声明缺口。
4. **唯一诱饵仍是外观歧义。** 当原始对象消失、画面中只有一个同外观诱饵时，R0 可能给出 `SUPPORTED` 证据；本模块保证不自动建立身份，但显式提升仍可能接受错误对应。这是当前外观/几何证据的固有限制，已由 `unique-decoy-known-limitation` fixture 固定。
5. **旋转/缩放依赖有序地标。** 只有 bounds 的 v0.1 观测在 S4 中必须弃权；对称形状的旋转仍为 `UNCERTAIN`。
6. **插值可用性只是渲染标记。** 模块不创建 Keyframe，也不证明插值姿态与真实姿态一致；`interpolated_render_ticks` 不得被消费者当作观测覆盖率。
7. **记录尚未持久化。** 新记录没有 Artifact 媒体类型、Change 或 Document 字段，不进入 Revision；跨域记录 15/16 的正式 schema 仍待策划决定。
8. **遮挡者引用未验证。** `occluder_reference` 是不透明候选引用，模块不校验它是否对应真实观测、Temporal Identity 或 Entity。
9. **fixture 为合成数据。** 不覆盖噪声、形变、透视、自然视频、长遮挡或部分可见对象。
10. **没有 C 耦合。** 本切片不修改 C，也不向 C 发布运动提示；B→C 的消费条件仍是后续集成决定。

## 8. 提交 Codex 技术审查的问题

1. Occlusion Evidence 与 Tracking Failure Interval 应持久化为 B 侧 Artifact、Document 引用，还是保持派生记录？若持久化，需要哪个 Change authority 与验证器？
2. 失败区间应按 Temporal Identity、跟踪任务还是按属性（平移/旋转/缩放）分组？开放端与混合原因如何映射到跨域记录 16？
3. `UNKNOWN`（未声明）、`UNKNOWN`（声明原因不可用）、`OCCLUDED`、`MIXED` 的统一状态词汇如何冻结，才能不引入第二套状态机？
4. `occluder_reference` 应指向 observation ID、Temporal Identity ID 还是 Entity ID？所有权与跨域校验在哪一层？
5. `interpolated_render_ticks` 是否应独立于观测覆盖率记录，并在消费者契约中明确禁止回写为观测？
6. 跨域边界应接受完整 Temporal Identity 记录，还是只接受规范化的 `(tick, observation_id)` 绑定列表？
7. 计划日程或 timebase 变化时，证据 record 的 policy/version 迁移规则是什么？
8. 误关联率、失败区间漏报/误报和弃权率是否需要独立的 B-GT-03 oracle 与冻结阈值？当前报告只提供逐场景断言计数。

## 9. 复现命令

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,geometry,svg,trace,analysis]"
.\.venv\Scripts\python.exe -m unittest tests.test_b_temporal_motion -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m ruff format --check svm/temporal_evidence.py tests/test_b_temporal_motion.py
.\.venv\Scripts\python.exe -m ruff check svm/temporal_evidence.py tests/test_b_temporal_motion.py
.\.venv\Scripts\python.exe -m pyright --pythonpath .venv\Scripts\python.exe
```
