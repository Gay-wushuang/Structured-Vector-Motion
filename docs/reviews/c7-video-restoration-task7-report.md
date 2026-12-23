# C 领域任务 7 · Video Restoration 独立实现与验收报告

基线：`f4365ffe3f677f88f326d811168e4e6d2779d852` · 2026-12-02 · C 领域独立实现报告。

本文记录 C 领域在本基线上的独立视频修复实现、受控样本、可执行测试、修复前后对比、Video Export Manifest、独立运行结果与剩余风险。本文不依赖 A/B 的新接口，不修改共享 Schema、Core、Document 或 A/B 数据格式。

## 1. 结论摘要

1. **C 可独立运行。** 无 Motion Hint 时，受控 24 帧样本完成修复、前后对比、MP4 导出和完整解码，状态 `COMPLETE`。
2. **修复授权完全由 C 产生。** 授权仅来自显式 `roi` / `defect` / `ghost` / `donor_valid` / `photometric` 掩膜和版本化配置；Hint 不参与授权 ID，也不能扩张写域。
3. **Hint 只做减法。** 有效 Hint 可用于供体排除和整数平移对齐；低置信度、失配、越权字段的 Hint 均被拒绝，并回退到独立路径。
4. **受控验收通过。** 12 项 C7 测试全部通过；Ruff format/check 通过。修复后局部缺陷与拖影相对 clean reference 的 RGB MAE 均为 `0.0`，未授权区域变化像素为 `0`。
5. **输出可完整解码。** 三支 MP4 均为 24 帧、12 fps、H.264 `yuv420p`，解码 PTS 精确为 `0..23`，最大单帧 RGB MAE ≤ `1.8217 DN`，PSNR ≥ `40.7119 dB`。
6. **结果可复现。** 同一输入、配置和 Hint 的第二次运行，三支 MP4、Manifest、Metrics、预览 PNG 均逐字节一致；源输入目录 SHA 前后不变。

本切片只证明受控合成素材上的 C 独立能力，**不声称真实视频泛化能力**，也不构成 C-MVP 正式留出验收。

## 2. 范围与交付

| 交付 | 路径 |
| --- | --- |
| C7 实现包 | [prototype/video_restoration/c7/](../../prototype/video_restoration/c7/) |
| 受控样本生成器 | [fixture.py](../../prototype/video_restoration/c7/fixture.py) |
| 可执行测试 | [tests/test_c7_video_restoration.py](../../tests/test_c7_video_restoration.py) |
| 独立运行证据 | [prototype/video_restoration/evidence/c7/](../../prototype/video_restoration/evidence/c7/) |
| 三支对比视频 | [before.mp4](../../prototype/video_restoration/evidence/c7/before.mp4) · [after.mp4](../../prototype/video_restoration/evidence/c7/after.mp4) · [comparison.mp4](../../prototype/video_restoration/evidence/c7/comparison.mp4) |
| 运行清单 | [run-manifest.json](../../prototype/video_restoration/evidence/c7/run-manifest.json) · [video-export-manifest.json](../../prototype/video_restoration/evidence/c7/video-export-manifest.json) |
| 测试报告 | [test-report.txt](../../prototype/video_restoration/evidence/c7/test-report.txt) |
| Hint 对照矩阵 | [hint-matrix.json](../../prototype/video_restoration/evidence/c7/hint-matrix.json) |
| 输出摘要 | [summary.json](../../prototype/video_restoration/evidence/c7/summary.json) |

## 3. 实现边界

新增代码全部位于 `prototype/video_restoration/c7/`，只新增 C 领域内部模块与测试：

```text
RGB8 PNG frame bundle
  + explicit mask bundle
  + versioned C config
  + optional fixed mock hint sidecar
        |
        v
C Repair Region -> C Repair Authorization -> Temporal Donor Selection
        |                                      |
        +--> optional integer alignment -------+
        |
        v
Restoration Result -> Before/After Comparison -> MP4 + Video Export Manifest
```

明确不做：

- 不读取 SVM Document、Revision、Motion Track、作者化动画或 clean reference。
- 不导入 Domain A/B 新接口；Hint 使用 C 自己的固定 mock profile，不是 B 的公共 API。
- 不修改 `schema/`、`svm/`、A/B 数据格式或共享契约。
- 不把修复像素写回 Document、Track、Entity 或 Revision。
- 不声称自动识别缺陷、遮挡、运动或真实视频泛化。

本切片的“受控视频样本”按 C 契约草案的 canonical RGB8 PNG 帧包表示；
未实现受限 MP4 摄取，MP4 是导出结果。“原始视频不可修改”验证的是输入帧包、
掩膜、配置和 Hint 的 SHA 前后不变，而不是容器级 MP4 重封装。

## 4. 八项重点实现

| 重点 | 实现位置 | 语义 |
| --- | --- | --- |
| Restoration Pipeline | [pipeline.py](../../prototype/video_restoration/c7/pipeline.py) | 载入并校验输入、授权、配置、Hint；修复；结果；对比；MP4；Manifest；源输入不变性检查 |
| Repair Region | [regions.py](../../prototype/video_restoration/c7/regions.py) | 半开 ROI、保护域、逐帧 defect/ghost、donor_valid、photometric、static sample |
| Repair Authorization | [regions.py](../../prototype/video_restoration/c7/regions.py) | C 自有 `RepairAuthorization`；授权 ID 由掩膜与配置计算；逐像素写域检查 |
| Motion-guided Alignment | [hints.py](../../prototype/video_restoration/c7/hints.py) · [donors.py](../../prototype/video_restoration/c7/donors.py) | 仅接受整数、`VIEW_SPACE`、`GLOBAL_VIEW_TRANSLATION`；用于供体采样偏移 |
| Temporal Donor Selection | [donors.py](../../prototype/video_restoration/c7/donors.py) | 窗口内同坐标/对齐候选、Hint 排除、C 自身多数一致校验、实际观测选择 |
| Restoration Result | [pipeline.py](../../prototype/video_restoration/c7/pipeline.py) | 逐帧 `UNCHANGED` / `REPAIRED` / `UNRESOLVED`、计数、原因、供体候选、输出摘要 |
| Before / After Comparison | [pipeline.py](../../prototype/video_restoration/c7/pipeline.py) · [metrics.json](../../prototype/video_restoration/evidence/c7/metrics.json) | 三支 MP4、左右对照 PNG、局部/ROI/全帧变化计数、时序平稳指标 |
| Video Export Manifest | [media7.py](../../prototype/video_restoration/c7/media7.py) · [video-export-manifest.json](../../prototype/video_restoration/evidence/c7/video-export-manifest.json) | 帧数、FPS、tick、PTS、编码参数、文件 SHA、完整解码与逐帧 MAE/PSNR |

### 4.1 Repair Authorization 与 Hint 的硬分离

授权由 `authorize(region, config_digest)` 创建，输入只有显式掩膜和配置摘要。核心检查：

- `roi` 必须是半开矩形，且严格匹配掩膜；
- `defect` / `ghost` 必须互斥且位于 ROI 内；
- `stable` 必须在 ROI 外；
- `photometric` 必须位于保护域内；
- 每帧 write mask 仅由 `defect | ghost | photometric` 组成；
- 修复后逐像素检查 `changed & ~write_mask == 0`，否则失败。

`RepairAuthorization` 不接收 Hint；Hint 审计记录固定写入
`authorization_effect: "NONE"` 和 `motion_hint_used_for_authorization: false`。
本切片的 `test_hint_cannot_supply_repair_authorization` 进一步验证：携带
`repair_roi` 的 Hint 被拒绝，且授权 ID 与 standalone 完全一致。

### 4.2 固定 Mock Motion Hints

Hint 是 C 自己的固定 sidecar，profile 为
`svm-c-mock-motion-hints@0.1`，不是 B 的公共接口。逻辑字段：

```text
profile / clip_id / lineage=MOCK_DEGRADED_INPUT
source: width, height, frame_count, ticks_per_second, frame_ticks, pixel_format
camera_motion: STATIC | TRANSLATED
subjects[]:
  subject_id
  frames[]: index, status, confidence, bounds_xyxy, subject_occluded
global_alignment[]:
  source_index, target_index, status, confidence,
  reference=VIEW_SPACE, semantics=GLOBAL_VIEW_TRANSLATION,
  translation {dx,dy}
```

消费规则：

- 只接受 `SUPPORTED` 且 `confidence >= C 配置阈值` 的帧/区间；
- `lineage` 必须是 `MOCK_DEGRADED_INPUT`；clean/authorship lineage 拒绝；
- 时间映射、帧数、尺寸、tick 必须与 C 输入完全一致；
- `TRANSLATED` 必须提供完整相邻链；平移必须为整数且在配置上限内；
- Hint 不得包含任何授权字段；发现即整段拒绝；
- 任一必需项失败即整段拒绝，回退到 standalone；不做部分 Hint 使用；
- `subject_occluded=true` 的供体帧被整体排除，只能让结果更保守。

## 5. 测试矩阵与结果

命令：

```powershell
D:\python\python2\python.exe -m unittest tests.test_c7_video_restoration -v
D:\python\python2\python.exe -m ruff format --check prototype/video_restoration/c7 tests/test_c7_video_restoration.py
D:\python\python2\python.exe -m ruff check prototype/video_restoration/c7 tests/test_c7_video_restoration.py
```

结果：**12 项全部通过**，耗时约 32 秒；Ruff format/check 全部通过。

| 必须测试 | 测试 | 结果 | 关键断言 |
| --- | --- | --- | --- |
| 无 Motion Hint 时独立运行 | `test_standalone_without_motion_hint` | PASS | Hint `ABSENT`；完成修复；未授权变化 `0`；源不变 |
| 有效 Motion Hint 时运行 | `test_valid_motion_hint_is_usable_and_audited` | PASS | `USABLE`、`used_in_donor_selection=true`、授权 ID 与 standalone 相同 |
| 低置信度 Hint 被拒绝 | `test_low_confidence_hint_rejected_and_falls_back` | PASS | `REJECTED_LOW_CONFIDENCE`；输出与 standalone 逐帧相同 |
| 遮挡或失配时降级 | `test_occlusion_hint_degrades_without_corruption` · `test_mismatched_hint_rejected_and_falls_back` | PASS | 遮挡导致更多 `UNRESOLVED`；失配回退 standalone；无越权写入 |
| 未授权区域像素不发生变化 | `test_unauthorized_pixels_never_change` | PASS | `changed & ~write_mask == 0` |
| 原始视频不可被修改 | `test_original_input_is_not_modified` | PASS | 输入/掩膜/配置/Hint SHA 前后相等 |
| 帧索引和时间戳正确对应 | `test_frame_indices_and_timestamps_are_exact` | PASS | tick=`0..23`；PTS=`i/12`；导出 Manifest 一致 |
| 输出视频完整解码 | `test_exported_video_fully_decodes` | PASS | 24 帧；PTS `0..23`；MAE ≤ 2.0 DN；PSNR ≥ 40 dB |
| 修复失败可以保留原始帧 | `test_default_config_temporarily_disable_donors_keeps_original` | PASS | 无供体时全部 `UNRESOLVED`；修复请求像素与输入逐字节相等 |
| Hint 不能产生授权 | `test_hint_cannot_supply_repair_authorization` | PASS | 越权字段拒绝；授权 ID/ROI 不变；输出等于 standalone |
| Motion-guided Alignment | `test_motion_guided_integer_alignment` | PASS | 整数平移使供体对齐并恢复正确背景；无 Hint 时保持未解析 |

说明：全仓 `unittest discover -s tests -v` 在本机环境的既有
`test_entity_reconciliation` 用例处长时间无输出并被中止；该用例未导入或调用
C7 代码，本报告不将其计入 C7 结论。C7 套件与静态检查均独立通过。

## 6. 独立运行结果

受控样本：`c7-controlled`，256 × 256、12 fps、24 帧、2 秒，固定相机、静态
纹理背景、单个运动目标、局部缺陷、短暂拖影和有界加性闪烁。所有素材由
[fixture.py](../../prototype/video_restoration/c7/fixture.py) 以固定种子
`20261202` 生成。

| 项目 | 值 |
| --- | --- |
| 运行 profile | `svm-c7-video-restoration@0.1` |
| Run ID | `run:ba61b12d5ceaa15992f1dff6e7b8c9671ef00a4ef10224090c5d8de11989d0cc` |
| Semantic digest | `sha256:019b71c23319d191629044f4eac8e6f8932614f6048e593c8c80aed9785cf1e4` |
| 状态 | `COMPLETE`，退出码 `0` |
| Hint | `USABLE`；`used_in_donor_selection=true`；`authorization_effect=NONE` |
| 授权 ID | `sha256:4cbaf126e171fa5f24661a763aba7491222429f8a5e0c20b42f9e5883c601b82` |
| 请求修复像素 | `1328` |
| 已解析像素 | `1328` |
| 未解析像素 | `0` |
| 实际变化像素 | `13424`（含授权光度校正 `12096`） |
| 未授权变化像素 | `0` |
| 源输入 SHA 不变 | `true` |
| 媒体状态 | `VERIFIED` |

逐帧状态：

- 帧 `1..20` 均有修复请求且全部 `REPAIRED`；
- 帧 `0`、`21..23` 无修复请求，为 `UNCHANGED`；
- 无 `UNRESOLVED`。

## 7. 修复前后对比

### 7.1 相对离线 clean reference（仅评估侧读取）

| 区域 | 修复前 RGB MAE (DN) | 修复后 RGB MAE (DN) |
| --- | ---: | ---: |
| 局部缺陷区域 | 69.6917 | **0.0** |
| 拖影区域 | 28.2884 | **0.0** |
| 授权 ROI | 4.6430 | 4.3124 |
| 全帧 | 4.5385 | 4.4495 |

ROI 与全帧残余主要来自运动目标自身外观、目标边缘和未注入退化的自然帧差；
本切片没有对这些区域做时间平滑或空间重合成。

### 7.2 仅使用可见输入的运行时指标

| 指标 | 修复前 | 修复后 |
| --- | ---: | ---: |
| 光度 ROI 相邻帧 RGB MAE (DN) | 9.0435 | **0.0** |
| 未授权变化像素 | — | 0 |
| defect 变化像素 | — | 720 |
| ghost 变化像素 | — | 608 |

预览证据：

- [修复前帧](../../prototype/video_restoration/evidence/c7/preview-before-tick-0008.png)
- [修复后帧](../../prototype/video_restoration/evidence/c7/preview-after-tick-0008.png)
- [左右对照帧](../../prototype/video_restoration/evidence/c7/preview-comparison-tick-0008.png)

## 8. Hint 对照矩阵

| 用例 | Hint 状态 | 结果状态 | 请求/解析/未解析 | defect/ghost 变化 | 输出等于 standalone |
| --- | --- | --- | --- | --- | --- |
| standalone | `ABSENT` | `COMPLETE` | 1328 / 1328 / 0 | 720 / 608 | 是（基准） |
| valid | `USABLE` | `COMPLETE` | 1328 / 1328 / 0 | 720 / 608 | 是 |
| low-confidence | `REJECTED_LOW_CONFIDENCE` | `COMPLETE` | 1328 / 1328 / 0 | 720 / 608 | 是 |
| occluded | `USABLE` | `PARTIAL` | 1328 / 705 / 623 | 432 / 273 | 否（保守降级） |
| mismatch | `REJECTED_MISMATCH` | `COMPLETE` | 1328 / 1328 / 0 | 720 / 608 | 是 |
| forbidden-authorization | `REJECTED_AUTHORIZATION_FIELD` | `COMPLETE` | 1328 / 1328 / 0 | 720 / 608 | 是 |

有效 Hint 在本受控样本中没有改变最终像素，因为显式 `donor_valid` 已经排除了
运动目标覆盖；它仍被完整校验、审计，并在供体选择中排除了 `746` 个
donor-pixel 样本。遮挡 Hint 则实际减少了可用供体，导致更多像素保持原值并
标记 `UNRESOLVED`，符合“只做减法”的设计。
`test_motion_guided_integer_alignment` 用独立合成序列证明整数平移对齐本身
可以将错位供体校正到正确背景；无 Hint 时同一缺陷保持未解析。

## 9. Video Export Manifest 与完整解码

三支 MP4 由 `imageio-ffmpeg` 提供的 FFmpeg 9.0.2 编码，`PyAV` 完整解码核验：

| 视频 | 尺寸 | 帧数 | 编码 | 最大单帧 RGB MAE (DN) | PSNR (dB) |
| --- | --- | ---: | --- | ---: | ---: |
| `before.mp4` | 256 × 256 | 24 | H.264 `yuv420p` | 1.6352 | 40.7119 |
| `after.mp4` | 256 × 256 | 24 | H.264 `yuv420p` | 1.6299 | 40.7641 |
| `comparison.mp4` | 512 × 256 | 24 | H.264 `yuv420p` | 1.8217 | 40.7919 |

- 三支视频均为 12/1 fps、无音轨、PTS 精确 `0..23`，展示时间 `i/12` 秒。
- `comparison.mp4` 为同 PTS 左 before、右 after，无重定时、标签或边框。
- Manifest 同时记录帧索引、tick、PTS、输入/输出像素 SHA、逐帧状态与供体候选。
- 完整解码使用与编码相同的固定 FFmpeg 构建和 PyAV 解码，避免仅依赖容器元数据。

## 10. 确定性与不可变性

- 同一输入、配置和 Hint 的第二次运行：`before.mp4`、`after.mp4`、
  `comparison.mp4`、`run-manifest.json`、`video-export-manifest.json`、
  `metrics.json`、`run.log` 与三张预览 PNG 全部逐字节一致。
- `source_unchanged=true`；输入帧、掩膜、配置和 Hint 的 SHA 前后相等。
- 修复失败/证据不足时，`frames-repaired` 中未解析像素保持输入原值；
  `frames-original` 始终保留完整输入快照。
- `run_id` 由输入 bundle digest、授权 ID、配置 digest、Hint digest/状态、
  算法 ID 和代码 SHA 组成；`semantic_digest` 绑定逐帧输出像素与状态。

## 11. 剩余风险与限制

1. **Mock Hint 不是 B 接口。** 本切片使用 C 自有固定 sidecar，不能证明 B→C
   集成、B 证据链或跨域时间映射已通过。接入 B 必须另立接口评审。
2. **仅受控合成素材。** 没有真实视频、压缩噪声、光照变化、复杂背景或跨平台
   解码证据；不得声称泛化能力。
3. **对齐能力有限。** 只支持整数、`VIEW_SPACE` 的全局平移供体采样；不支持
   旋转、缩放、非整数位移、全帧 warp 或移动相机配准。
4. **修复域限于静态背景。** 运动目标内部、从未观测细节、空间 inpainting 和
   通用遮挡恢复不在范围内；供体仍是实际观测像素，不做生成式合成。
5. **光度校正受限。** 仅作用于显式 `photometric` ROI，稳定样本在 ROI 外只读；
   持续同向亮度变化、超限偏移和不稳定样本会弃权。
6. **上下文可靠性依赖显式掩膜。** defect 邻域校验使用 C 自有
   `donor_valid`/ROI 掩膜，不做自动目标分割；掩膜错误会直接影响结果。
7. **Hint 采用整段拒绝。** 任一必需项失败即不使用 Hint，不支持部分区间或逐
   分量降级；这更保守，但可能损失可用证据。
8. **正式 C 契约未冻结。** MP4 色彩标记、PSNR/MAE 门槛、`semantic_digest`
   与 `run_id` 字段仍属 C7 profile；不等同于 `c-video-repair-contract@0.1`
   的正式 `verify` 或留出验收。当前 PSNR 40.71 dB 接近草案 40 dB 门槛。
9. **全仓回归未作为本切片结论。** C7 套件和静态检查通过；全仓 discover 在
   既有 `test_entity_reconciliation` 用例处长时间无输出并被中止，未完成
   全量回归。
10. **未授权区域保证仅针对无损 PNG。** MP4 有损编码后只能在解码误差范围内
    比较，不能把 MP4 的逐像素相等当作授权保证。

## 12. 复现命令

```powershell
$py = 'D:\python\python2\python.exe'
$run = 'build/c7'

& $py -m prototype.video_restoration.c7 fixture --output "$run/fixture"
& $py -m prototype.video_restoration.c7 run `
  --input "$run/fixture/input" `
  --mask "$run/fixture/mask" `
  --config "$run/fixture/config.json" `
  --hints "$run/fixture/hints/valid.json" `
  --output "$run/run-final"

& $py -m unittest tests.test_c7_video_restoration -v
```

无 Hint 独立运行：

```powershell
& $py -m prototype.video_restoration.c7 run `
  --input "$run/fixture/input" `
  --mask "$run/fixture/mask" `
  --config "$run/fixture/config.json" `
  --output "$run/run-standalone"
```

## 13. 验收结论

| 验收项 | 结论 |
| --- | --- |
| C 独立运行结果 | 通过：`COMPLETE`，三支 MP4 `VERIFIED` |
| 测试报告 | 通过：C7 12/12；Ruff 通过 |
| 修复前后对比 | 通过：defect/ghost clean MAE 归零；未授权变化为 0 |
| 输出摘要 | 通过：Run ID、授权 ID、逐帧状态、PTS、媒体摘要齐全 |
| 剩余风险 | 已列明：Mock Hint、受控素材、有限对齐、正式契约未冻结等 |

本切片满足任务 7 的 C 领域独立实现目标；不构成跨域集成签收或真实视频泛化声明。
