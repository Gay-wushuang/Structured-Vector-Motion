# B-010 · Temporal Identity 与遮挡恢复扩展验收

2026-12-03。基线 `37328c99314b093df7b4793d88da133d6c23a2b1`。受测提交 `ae076395986706565b55b9372545b9f481af9277`，分支 `codex/b-010-acceptance`。两个分集均从干净候选运行 PRODUCE 和 SCORE，Git 绑定一致。

**KeyframeCandidateInferenceAdapter 通过本轮规定的结构验收。遮挡后身份恢复仍有可复现的错误。** 两个对象交换位置时，R0 在两个分集都给出了两条分数为 1.0 的错误对应。验证集的主体重新出现时，R0 选择了诱饵。此处的 `SUPPORTED` 是一条可审核的对应假设。验收用独立的场景身份表判断它是否正确。

## 开发集与验证集

每个分集保留 B-009 的两条 SVG 轨迹，增加一个关键帧候选正对照及一段双对象光栅片段。正对照复用本分集一条轨迹的首段，按一个测试用例计数。跨分集输入和真值文件通过字节不相交检查。每段 PNG 的两个同色同形矩形均独立运动。

| 实测项 | 开发集 b-dev@0.2 | 验证集 b-validation@0.2 |
| --- | --- | --- |
| 用例 | B-P-01、B-P-02、B-K-04、B-N-03 | B-P-11、B-P-12、B-K-14、B-N-13 |
| 验收状态 | 4 MEASURED，0 FAIL，0 BLOCKED | 4 MEASURED，0 FAIL，0 BLOCKED |
| 检查数 | 41 PASS，17 MEASURED | 41 PASS，17 MEASURED |
| 光栅观测覆盖（所有可见对象 occurrence） | 18/18；主体 7/7 | 19/19；主体 7/7 |
| 相邻已提供帧之间，错对象的 SUPPORTED / 全部 SUPPORTED | 6/11 | 4/12 |
| 位置交换错误链接 | 2 | 2 |
| 首个遮挡帧错误指向诱饵 | 1 | 1 |
| 遮挡后首帧正确对应 / 遮挡事件（B-M8） | 1/1，延迟 0 tick | 0/1，错误重识别 1 次，正确恢复延迟无测值 |
| 不可用 tick 上的主体样本 | 0/5 | 0/6 |
| 光栅场景产生的持久身份、Track | 0、0 | 0、0 |
| 候选区间（按属性计） | 3 SUPPORTED，24 UNCERTAIN | 3 SUPPORTED，21 UNCERTAIN |
| 声明缺口后候选请求被拒绝 | 3/3 | 3/3 |

错误链接的分母是相邻已提供帧之间的受支持链接数，包含两名对象，缺文件时取下一张已提供帧。B-M8 单独考察遮挡前主体到返回首帧的链接。两项指标均为 E3。每个分集只有一次遮挡返回事件。所有结构检查通过与身份推断出错可以同时发生，因为错误推断没有被提升为持久身份。[开发集逐项报告](b-010/report-dev.json) · [验证集逐项报告](b-010/report-validation.json)

## 失败案例与歧义对照

| 场景 | 输入和真值 | 实际证据 |
| --- | --- | --- |
| 位置交叉，两个分集 tick 1→2 | 两名对象在两次采样之间交换位置，外观完全相同 | 两条原地链接均为 SUPPORTED，support 均为 1.0，两个身份都连错 |
| 竞争候选，两个分集 tick 2→3 | 主体附近有两个等距、外观一致的目标候选 | 两条链接均为 UNCERTAIN；开发集各为 0.935090，验证集各为 0.941692 |
| 遮挡开始，两个分集 tick 4→5 | 主体被不透明前景完整覆盖，诱饵在上一主体位置附近 | 主体→诱饵仍为 SUPPORTED，开发集 0.983773，验证集 0.985423 |
| 开发集遮挡后，tick 4→7 | 主体从遮挡后返回到 x=25，诱饵在 x=74 | 从 x=22 指向 x=25，support 0.951318，经身份真值核对正确 |
| 验证集遮挡后，tick 4→8 | 主体原在 x=78，返回时在 x=30，诱饵在 x=77 | 从 x=78 指向 x=77，support 0.985423，错误 inference ID 末 12 位为 `0a73eddba2ad` |

每条错误链接的完整 inference ID、来源 Artifact、观测端点、身份真值和支持分数都可查阅。[失败案例明细](b-010/failures.json)

坐标为矩形左边缘。两次返回测量都只生成证据。SVG 对照中需要持久身份的步骤使用预先记录、按用例指定的 inference ID；缺少选择时拒绝，即便 R0 只给出一个受支持候选。光栅测量不调用身份提升适配器。

## 可见性、区间与插值

逐 tick 从灰度 PNG 的前景连通域提取匿名矩形。验收夹具另提供主体位置框，用于判断可见性及选取遮挡前后要比较的帧。遮挡帧中框内像素全部来自不透明遮挡层；出画帧仍有画面和另一名对象，主体框完全在画布外；缺帧时没有 PNG。R0 的输入仅包含两帧匿名可见几何、外观、画布和 tick。可见性数据带有位置标注，因此只能验收已知日程与受控画面的区间完整性。

| 分集 | OCCLUDED / opaque_cover | OUT_OF_FRAME / outside_canvas | MISSING / no_frame |
| --- | --- | --- | --- |
| 开发集 | [5,6] | [8,9] | [10,10] |
| 验证集 | [5,7] | [9,10] | [11,11] |

端点均包含在区间内。B-M9 对完整有序记录逐项比较，包括 state、reason、起点、终点和条数。负控分别篡改四个字段，每次均应 FAIL。把最后一次观测复制到遮挡 tick 的负控由 B-M7 检出。光栅片段的每个不可用 tick 均无位姿样本，跨缺口的端点对应也没有产生中间位姿。

SVG 对照保留显式授权区间内的线性 Track 采样，插值误差在机器报告中单列。同一证据另做缺口反事实测试，向关键帧候选适配器声明逐 tick 日程和缺失 tick，六次请求全部在跨越首个缺失 tick 时拒绝，Revision head 保持原值。独立负控从 Track 作者化请求移除区间授权，即使两端有有效观测，也无法生成恢复文档。

## KeyframeCandidateInferenceAdapter

正式验收入口为 `tools.acceptance.gt_b`。每个 SVG 用例通过实际适配器消费已接受的 S0/S4 Artifact，再用 ProposalAcceptor 接受证据。评分检查 observed ticks、三种属性的完整相邻区间及状态、候选内容哈希与身份、每个候选到 S0/S4、R0、原始观测的来源链。接受前后的 Document 比较要求唯一增加项是这份证据引用。后续 SVG 对照使用已有显式 Track 作者化流程。

单区间正对照在 translate.x、translate.y、scale 各得到一个 SUPPORTED。多区间变速/变比例对照分别得到 24 和 21 个 UNCERTAIN。单段正对照只验证最小支持路径。多段匀速、伪造证据和显式提升另有 spec/62 单元测试，未计入上述分集分母。

## 数值与剩余限制

| SVG 观测 tick 的最大误差（E3） | 开发集 | 验证集 |
| --- | ---: | ---: |
| 平移（px） | 2.5000e-10 | 2.6926e-10 |
| 旋转（度） | 9.9988e-11 | 8.9983e-11 |
| 等比缩放 | 7.6708e-12 | 8.6173e-12 |

这些误差来自已知 SVG 几何及显式作者化区间。自然视频精度、无标注的遮挡原因识别、部分透明/局部遮挡、长间隔重识别和多次返回延迟仍待测量。两个分集共享受控场景设计，验证集改变了画布、方向、遮挡时长及返回位置。这里测得的是帧对证据相对场景身份的错配率；持久自动跟踪器的 identity-switch 指标仍未验证。E3 保持 `thresholds_approved = false`，未启用 holdout。

## 复跑与证据绑定

在受测提交的干净工作树运行，使用已安装项目依赖的 Python，输出目录须为新目录。

```powershell
python -m tools.acceptance.fixtures --domain b --split all --check-splits --output build/b010/fixtures
foreach ($split in 'dev','validation') {
    $manifest = "build/b010/fixtures/b-${split}@0.2/manifest.json"
    $run = "build/b010/run-$split"
    python -m tools.acceptance.gt_b --manifest $manifest --require-clean --produce-only --output $run
    python -m tools.acceptance.gt_b --manifest $manifest --require-clean --score-only --input $run --report "build/b010/report-$split.json"
}
```

两个分集各在全新目录重复 PRODUCE，两次密封清单中的产品路径与字节摘要逐项一致。真值在 SCORE 阶段读取，开发集流水线测试还在 PRODUCE 期间移走整个真值目录。两个机器报告均保存了环境、候选绑定、真值摘要、输出摘要和逐项测量。复现错误 inference 时，可读取对应运行目录下 `products/B-N-03/result.json` 或 `products/B-N-13/result.json` 中的完整候选记录。

受测提交的全量 unittest 共 559 项，558 项通过，1 项因环境缺少 FFmpeg/PyAV 媒体工具跳过（C 域导出视频完整解码）。Ruff 格式和 lint 检查通过，Pyright 在项目虚拟环境下为 0 errors / 0 warnings，compileall 通过。
