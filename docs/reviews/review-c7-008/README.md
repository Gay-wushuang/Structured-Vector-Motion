# REVIEW-C7-008 · Video Restoration 独立验证

**CHANGES_REQUIRED**。指定 SHA 上，六个标准场景重现了 C7 报告的像素结果，三路媒体的时间和文件摘要与实物相符。阻止签收的是授权输入的完整性校验、非标准 Hint 的处理，以及结果清单对实际像素和预览 tick 的描述。

## 第一部分　独立复现

在初始 `git status --porcelain` 为空的 detached worktree 上执行，SHA 为 `0ac8b65eff684a494211ae2d0c7e0d19d87ff9aa`。测试、C7 模块和素材生成器均取自该 checkout。用 C 报告的 Python 3.12.4 运行 `python -m prototype.video_restoration.c7 fixture --output <fixture>`，使用默认种子 20261202。随后用 CLI 的 `run` 子命令逐案运行，每次使用新的输出目录。六案均开启媒体导出，每案运行后均从磁盘重新计算整个 fixture 的文件哈希。输入为 C 自有的 24 帧受控合成样本，Hint 为 C 自有 mock sidecar。[运行命令与日志](reproduction.txt) · [环境](environment.txt)

| 场景 | Hint 审计 | 状态 / 退出码 | 请求 / 已解析 / 未解析 | 实际变化像素 | 授权外变化 | 修复 PNG 与无 Hint 相同 |
|---|---|---|---:|---:|---:|---|
| 无 Hint | ABSENT | COMPLETE / 0 | 1328 / 1328 / 0 | 13424 | 0 | 基准 |
| 有效 | USABLE | COMPLETE / 0 | 1328 / 1328 / 0 | 13424 | 0 | 是 |
| 低置信度 | REJECTED_LOW_CONFIDENCE | COMPLETE / 0 | 1328 / 1328 / 0 | 13424 | 0 | 是 |
| 不匹配 | REJECTED_MISMATCH | COMPLETE / 0 | 1328 / 1328 / 0 | 13424 | 0 | 是 |
| 含授权字段 | REJECTED_AUTHORIZATION_FIELD | COMPLETE / 0 | 1328 / 1328 / 0 | 13424 | 0 | 是 |
| 遮挡 | USABLE | PARTIAL / 5 | 1328 / 705 / 623 | 12801 | 0 | 否 |

有效 Hint 排除了 746 个候选供体像素样本，最终输出与无 Hint 一致。遮挡 Hint 排除了编号 6 至 19 的供体帧。独立读取离线 clean PNG 测得，有效 Hint 下 defect / ghost 的 RGB MAE 分别从 69.6917 / 28.2884 DN 降为 0 / 0，遮挡下则为 26.3176 / 15.7045 DN。[逐案统计、解码记录与 SHA-256](verification.json)

## 第二部分　核心不变量

- **授权来源及范围。** 六案的授权 ID 均为 `sha256:4cbaf126e171fa5f24661a763aba7491222429f8a5e0c20b42f9e5883c601b82`，半开 ROI 均为 `x ∈ [20,216), y ∈ [90,180)`。提供有效 Hint 并移走掩膜输入后，CLI 退出 2，未产生运行清单。实现先从 C 的掩膜和配置计算授权，再读取 Hint。另有掩膜摘要绑定缺陷，见问题 1。
- **逐像素比对与输入不可变性。** 独立读取原始 PNG 和 repaired PNG，任一 RGB 通道不同即计一个像素。逐帧以原始 defect、ghost、photometric 三种 PNG 的并集重建授权掩膜。每案比较 1,572,864 个像素位置，写域外和 ROI 外变化均为 0。输出的 original PNG 逐帧等于输入像素，全部七次 CLI 运行前后的 fixture 文件名集合和 SHA-256 均一致。
- **时间映射及导出清单。** 独立用 PyAV 打开六案的 18 支 MP4 并解码到 EOF，共 432 帧。每个文件恰有一条 H.264 / yuv420p 视频流、24 帧、12 fps。原始 PTS 为 0 至 23，实际展示时间逐帧精确等于 `i/12` 秒。同序号比较 before、after 与左右拼接 PNG，重新计算文件 SHA-256、完整解码 RGB 摘要、最大逐帧 MAE 和 PSNR，并与各自 Video Export Manifest 核对。另直接核验基线随附的三支 MP4 和 PNG，归档三支 MP4 与本次 valid 输出分别逐字节相同。非单位 tick 的预览另见问题 4。
- **确定性。** 再从同一种子生成第二份 fixture，249/249 个文件的相对路径与内容一致。valid 在第二个新目录重跑，62/62 个输出文件逐字节一致，包括 48 张输出帧、三支 MP4、清单和日志。归档运行记录的代码 SHA 是 `f4365ff`，当前为 `0ac8b65`。run ID 包含代码 SHA，semantic digest 又包含 run ID，跨 SHA 的两个运行标识有差异。[比较结果](verification.json) · [重复生成与负例记录](additional-checks.txt)

| valid 文件 | 解码尺寸 | 解码帧数 | 最大逐帧 RGB MAE (DN) | PSNR (dB) |
|---|---:|---:|---:|---:|
| before.mp4 | 256 × 256 | 24 | 1.6352 | 40.7119 |
| after.mp4 | 256 × 256 | 24 | 1.6299 | 40.7641 |
| comparison.mp4 | 512 × 256 | 24 | 1.8217 | 40.7919 |

## 问题清单

1. **P1 · 掩膜清单摘要不参与授权前校验。** 在独立副本里用第 7 帧的空 defect PNG 替换第 8 帧，保留原清单。实际文件哈希以 `5933d4c4` 开头，清单仍声明 `16eae406`。无 Hint 运行退出 0 并签发新授权，请求像素从 1328 减至 1184。加载器重新哈希当前文件，却未核对 manifest 中逐 role 的既有声明。修复应在签发授权前核对声明的角色、索引、文件及像素摘要。此反例证明过期证据被接受，六案中观测到的授权外变化仍为零。[授权入口](../../../prototype/video_restoration/c7/pipeline.py#L506) · [掩膜加载](../../../prototype/video_restoration/c7/regions.py#L188)
2. **P1 · 不可靠的可选 Hint 未必回退。** 在 valid sidecar 中只把 `camera_motion` 改为数组，CLI 抛出未捕获的 `TypeError`，退出 1，无运行清单。另两个单独运行中，编号 12 的 confidence 为 2.0，或 STATIC 区间为 `23 → 24`（共 24 帧，最大索引 23），均被判为 `USABLE` 并退出 0。应先校验枚举类型、置信度范围及两端索引，无效输入应记录拒绝并完成 standalone。复验时应比较 fallback 的逐帧哈希。[Hint 校验](../../../prototype/video_restoration/c7/hints.py#L376) · [CLI 实测](additional-checks.txt)
3. **P2 · 授权及帧状态统计失真。** valid 的 `write_pixel_occurrences` 为 2000，按 24 帧独立求掩膜并集得到 17456。常量 photometric 掩膜的 672 个像素只被计入一次。帧 0、21、22 标为 `UNCHANGED`，但各自有 672 个输出像素改变。第 0 帧的 photometric 子记录还报告了 17640 个变化像素，包含中间归一化区域。应区分供体处理与最终写出，逐帧统计输出状态和实际写域。[授权统计](../../../prototype/video_restoration/c7/regions.py#L97) · [帧状态](../../../prototype/video_restoration/c7/donors.py#L487) · [独立计数](verification.json)
4. **P2 · 对照预览把帧索引作为源 tick。** 在输入副本中保留 12 fps，将时基设为 24 ticks/s，源 ticks 改为 `0,2,…,46`，展示时刻不变。运行完成，帧记录正确给出索引 8、tick 16、PTS 2/3，对照摘要却给出 tick 8，三张预览文件名也使用 0008。应以索引取图，以该索引对应的源 tick 标记预览。[预览生成](../../../prototype/video_restoration/c7/pipeline.py#L374) · [实测两条记录](additional-checks.txt)

## 第三部分　全量回归与历史记录


两次都在上述同一份干净 checkout 上执行 `-m unittest discover -s tests -v`。两个进程的运行时间有重叠，耗时只作实验记录。结束时再次核对 HEAD 和工作树，SHA 相同，`git status --porcelain` 为空。日志和临时输出均放在 checkout 之外。

| 解释器 | 发现 | 通过 | 跳过 | 失败 / 错误 | 耗时 | 退出码 |
|---|---:|---:|---:|---:|---:|---:|
| B 报告指向的项目 .venv，Python 3.12.10 | 538 | 537 | 1 | 0 / 0 | 625.028 s | 0 |
| C 报告指向的 D 盘 Python 3.12.4 | 538 | 538 | 0 | 0 / 0 | 746.010 s | 0 |

两个解释器均通过 `test_entity_reconciliation` 的 12 项。项目 venv 缺少 PyAV 和 imageio-ffmpeg，唯一跳过的是 C7 的完整解码单测。D 盘环境有 PyAV 19.0.2 和 imageio-ffmpeg 0.8.2，C7 的 12 项全部执行并通过。[项目 venv 全量日志](full-suite.txt) · [D 盘解释器全量日志](full-suite-c.txt) · [运行环境](environment.txt)

两个历史报告都写明开发基线 `f4365ffe3f677f88f326d811168e4e6d2779d852`。B 报告注明运行时存在并行工作区变更，记录了 524 项和 663.064 秒。C 报告记录了一次人工中止，随附的测试日志仅含 C7 专项。两份历史记录均未提供能还原当时完整工作树及全量测试 ID 的原始日志。现在审查的提交相对该开发基线增加 34 个测试方法，分布为 B 20 个、C7 12 个及 SVG Import 2 个。当前 538 比 B 记录多 14，在数量上与 C7 加 SVG 的增量相符。历史记录不足以指认 B 当时恰好漏跑哪 14 项，也不足以判断 C 当时的静默由何引起。[B Task 6 报告](../b-temporal-motion-task6-report.md) · [C7 报告](../c7-video-restoration-task7-report.md) · [归档专项日志](../../../prototype/video_restoration/evidence/c7/test-report.txt)

本次可确认测试集合、解释器依赖和记录完整性均影响结论：指定提交实际发现 538 项，含媒体依赖时全数通过，两个解释器都完成了实体协调用例。本次签收范围限于 C7 受控合成输入和 C 自有 Mock Hint。审查交付仅含报告和运行证据。
