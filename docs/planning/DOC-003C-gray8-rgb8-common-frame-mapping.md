# DOC-003C · Gray8 / RGB8 共源帧映射技术决策提案

2026-12-02 · PROJECT PLANNING · 待策划批准

调查基线 `f4365ffe3f677f88f326d811168e4e6d2779d852`。本提案中的字段、配置和校验规则用于设计评审，现有接口继续按各自规范执行。

## 建议决策

P3 首期采用**单一受控 RGB8 源包、单一展示时钟、两条像素派生链**。冻结并登记 A/B/C 获准处理的源帧。C 消费原比例的 RGB8 输入，A/B 从同一实际帧确定性派生 Gray8 和按需二值表示。跨域以可复核的源 Frame Occurrence 联接。C 修复与导出产生独立工件，仍能回查每个输出展示帧的源 occurrence。清洁参考、注入参数、评分掩膜和真值仅供独立评测。

建议从 [P3 集成计划](../program/INTEGRATION_TEST_PLAN.md)的固定机位夹具开始，候选为 96 帧、12/1 fps、24 ticks/s，时域 `[0,8s)`。首期采用固定画布、方形像素、统一方向、全画幅同尺寸映射。尺寸和阈值由策划试跑后冻结。C 的 R1-002 已有 640 × 360、96 帧运行证据；这一点只说明可复用其配置和思路，选定共同夹具仍需新验收。[R1-002](../../prototype/video_restoration/README.md) · [C 画布定义](../../prototype/video_restoration/motion_scene.py) · [Ground Truth 计划](../program/GROUND_TRUTH_TEST_PLAN.md)

## 基线与 Profile 比较

| 设计 | 能复用的入口 | 代价与判定 |
| --- | --- | --- |
| **受控 RGB8 无损帧包作为共同来源（推荐 P3）** | C 原型直接读取受控 RGB8 PNG。A 的阈值分析可消费灰度派生，B 的受控 Raster Profile 可消费合格二值场景。需要 AVI 的回归另行生成派生 FFV1 并复验。 | 颜色保留，时钟与空间可精确复核。需冻结派生算法、两域最低轮廓条件及 C 输入格式；二值分支的稳定性由独立真值检查。 |
| **S11D 二值 AVI/FFV1 作为共同来源** | 直接复用现有 AVI 解码、整数 tick 及重复帧夹具。可把 Gray8 样点复制成 `(g,g,g)` 形成 C 所需的三通道存储。 | 适合联接冒烟验证。源仅含 0/255 灰度，复制无法恢复彩色、灰阶外观或真实颜色退化。C 项目验收仍需自己的彩色素材。 |
| **单一有色视频容器作为共同来源** | 可借鉴 C 的受限 MP4 摄取草案与时间/颜色验证；固定解码一次成 RGB8 后派生 A/B 表示。 | 色彩矩阵、范围、传递函数、色度取样、容器展示 PTS 和跨平台解码均需单独冻结。S11D 当前只接收严格的二值 AVI/FFV1。建议后续立项。 |
| **独立摄取 Gray8/二值视频与 RGB8 视频** | 两侧可沿用自己的入口。 | 只准用于已有可重放同源证明的派生副本。若来自独立录制或不同转码且来源不明确，需要单独的时间/空间配准契约。仅凭帧号或视觉类似无法证明同 occurrence，首期拒绝该联接。 |

现有 S11D 接受单流、零起点、严格 CFR 的黑白 AVI/FFV1，复核精确采样时间及 PNG 内容。OpenCV 分析接受不透明 Gray8 样点，输出独立二值 Mask；受控 Raster 观测还要求两值输入、显式组件、合格轮廓。C 当前原型直接接收 RGB8 PNG 并校验源文件及像素摘要，受限 MP4 摄取属于 C 草案。若复用冻结 D1 默认分析，现有前景为 `dark`（阈值 128）；派生二值输入须明确匹配极性。D1 的角色、选择器和画布仍有各自限制。[S11D](../../spec/59-deterministic-video-frame-ingestion.md) · [OpenCV 分析](../../spec/16-opencv-artifact-analysis.md) · [Raster 观测](../../spec/56-controlled-raster-observations.md) · [D1 冻结](../../spec/60-phase1-d1-freeze.md) · [D1 默认分析](../../svm/recovery_orchestration.py) · [C 输入](../../prototype/video_restoration/sequence.py) · [C 管线草案](../c-video-repair/pipeline-contract-v0.1.md)

## 四类等价关系

| 关系 | 判据 | 能支持的判断 |
| --- | --- | --- |
| 相同帧字节 | 编码文件逐字节一致，以 `file_sha256` 验证 | 同一文件内容，可复用存储。重复播放位置仍各有 occurrence。 |
| 相同帧内容 | 解码后的规范样点、尺寸、通道顺序、像素格式及颜色解释一致。比较同一像素定义下的 `pixel_sha256` | 同一画面样点可用不同 PNG 容器字节表示。跨 Gray8/RGB8 只能校验已声明的转换关系。 |
| 相同时间位置 | 同一已声明的时间轴和原点上，有理数展示时间相等 | 可检查同步和时钟映射。同一时间可对应多个资产或 stream。 |
| 相同 Frame Occurrence | 经授权的共同来源版本、stream 和源展示索引相同，且源 PTS、时间轴和映射证据复核通过 | 可联接 A/B/C 指向该实际源帧的派生表示或证据。一个 occurrence 可有多份不同像素的派生工件。 |

例如索引 7 与 8 可共享一份 PNG Blob，在 12 fps、24 ticks/s 时仍分别是 `7/12s, tick=14` 和 `2/3s, tick=16`。来源相同的一条 RGB8 和一条 Gray8 记录可在同一 occurrence 下拥有不同 Blob 和像素摘要。等价关系的判定保留映射上下文。[重复观测规范](../../spec/53-repeated-frame-observation-occurrences.md) · [S11D 内容与 occurrence](../../spec/59-deterministic-video-frame-ingestion.md#identity-manifest-and-verification)

## 逻辑字段映射

建议使用独立的媒体映射清单。全部 ID 为逻辑字段，具体命名空间和序列化待批准。资产关系采用有向无环父引用。源与派生都保留可追回的字节或带精确摘要的包内文件清单。

| 记录 | 建议字段与验证 | 对应的现有来源 |
| --- | --- | --- |
| **Source Asset** | `source_asset_id`、`asset_digest`、`media_type`、`stream_id`、画布与像素/颜色 profile、`timeline_id`、帧数与原始计时来源。容器登记字节摘要；PNG 包登记规范源清单摘要，清单逐帧绑定展示索引、声明时间及文件/像素摘要。原始媒体若另存，记录其父引用。 | S11D `source_video_reference`、`source`；C `bundle_digest` 与源快照。 |
| **Source Frame Occurrence** | `source_occurrence_id`、`source_asset_id`、`stream_id`、`frame_index`、`source_pts`、`source_time_base`、`origin_pts`、`timestamp`、`timestamp_origin`、`timing_authority`。建议 ID 由带版本的规范记录 `(source_asset_id,stream_id,frame_index)` 产生，时间和像素由该源清单独立约束。抽样、导出 Timebase 或 Gray/RGB 转换不改变这一公共来源键。 | S11D `occurrence_id`、`frame_index`、`source_timestamp`、`raster_artifact_id`。既有 occurrence ID 包含采样 tick、Timebase 和 PNG 等输入，继续保存其原值并建立映射。 |
| **Tick / 展示映射** | `ticks_per_second`、`tick` 和时间原点；另带 `selected_source_indices`。派生序列如有本地索引或 PTS，分别记录 `derived_frame_index`、`derived_pts`、`derived_time_base` 与源 occurrence 对应。 | S11D `sampling` 与 `tick`；C `index`、`fps`、`frame_ticks`、展示 PTS。 |
| **Derived Asset / Derived Frame** | `derived_asset_id`、父资产/父帧引用、`source_occurrence_id`、分支角色、`profile_id/version`、生产者代码/工具版本、配置摘要、`file_sha256`、`pixel_sha256`、宽高、像素/颜色解释和 `spatial_transform_id`。每个资产/分支和来源 occurrence 唯一绑定，保留本地成品 ID。 | A/B 的帧/Mask/分析 Artifact 及 observation ID；C 的帧包、修复及导出清单。 |
| **Coordinate Transform** | `from_space`、`to_space`、画布宽高和可用范围、方向、像素宽高比、样点定义、正逆适用性、明确矩阵/运算顺序与重采样策略。取值由版本和配置绑定。 | Raster 的 OpenCV 样点、POP 的像素中心、C 的半开 ROI、SVM SVG viewBox。 |
| **消费证据** | A Mask/Geometry 记录来源 occurrence、提供证据的派生帧、坐标与观测版本。B 记录实际观测端点与 Timebase，区分支撑、缺失及插值。C 保存有效提示、映射与独立授权 ROI 的引用，记录 before/after 对应及导出时基。 | A/B Observation 与 Motion Evidence、C Repair Region 与 Export Manifest。 |

`file_sha256` 计算精确文件字节。`pixel_sha256` 采用现行 C 的无填充、由上至下逐行连续样点，Gray8 单通道，RGB8 按 R/G/B 交错。摘要与宽高、格式及颜色定义联合校验。映射清单独立计算摘要，纳入版本、源、时钟、配置、坐标、每条父子帧关系和文件/像素摘要。建议复用 C 的规范 JSON 原则，按固定键序、UTF-8、整数或约分有理数序列化，数组顺序有语义；映射引用识别内容，位置仅用于解析。每个 Blob 的描述可复用，帧 occurrence 与来源关系保留于清单。验证由可信发布方冻结的源清单开始，重算摘要和派生关系。单凭提交者自己重算的一组哈希，只能证明其声明内部一致。[Artifact 实现](../../svm/artifacts.py) · [C 清单与可复核身份](../c-video-repair/pipeline-contract-v0.1.md#6-清单与可复核身份) · [跨域接口草案](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md)

## 转换和时间检查

1. **登记源帧及展示时钟。** 固定源包顺序、帧数、画布和色彩。帧索引为从零开始的**展示顺序**，独立于解码顺序、文件名和字节偏移。容器输入保留原始展示 PTS 和原始 time base。源时间按 `timestamp = (source_pts − origin_pts) × source_time_base` 以有理数计算。PNG 包的 PTS 来自冻结清单，例如 `source_pts=i, source_time_base=1/12`，记录它是清单声明而非容器采集值。S11D 按 AVI `dwRate/dwScale` 得到 `i/fps`，以解码器的序号时间检查一致性。首期要求完整有序的 CFR 源时间轴。对通用容器禁止把 DTS、到达时间或估算时间当作权威展示 PTS。FFmpeg 的 `best_effort_timestamp` 允许启发式估算，C 原型的对应输出核验只在其受控导出范围成立。[S11D 计时](../../spec/59-deterministic-video-frame-ingestion.md#exact-timing-and-explicit-sampling) · [C 媒体核验](../../prototype/video_restoration/media.py) · [FFmpeg AVFrame](https://www.ffmpeg.org/doxygen/trunk/structAVFrame.html)
2. **映射整数 tick。** 首期共同原点为零。按约分后的 `tick = timestamp × ticks_per_second` 精确计算，结果有分母时拒绝，并报告需要重新评审的 Timebase。12/1 fps 下建议 24 ticks/s，索引 `i` 映射 `2i`；同一时间在 C 本地 12 ticks/s 时可对应 tick `i`，校验时比较有理时间。索引 95 的展示点为 `95/12s`，末尾 8s 不再编码。明确子采样保留原索引与 tick。声明缺失观测与源帧解码丢失分别处理。前者保留实际帧记录、标记 A/B 无观测；后者拒绝首期共同包，防止补帧、插值和重新编号。[跨域测试计划](../program/INTEGRATION_TEST_PLAN.md) · [S11D 测试](../../tests/test_video_ingestion.py)
3. **派生颜色表示。** 候选输入为不透明、全范围、由受控生成器明确声明 sRGB 的 RGB8。样点直接读取。首期兼容帧包避开触发隐式色彩或方向变换的 PNG 元数据。建议在**编码码值**上冻结整数 Gray8 规则 `g = (2126R + 7152G + 722B + 5000) // 10000`，使用足够宽的整数运算。结果是该 Profile 的结构分析强度。二值阶段记录阈值、包含等号的比较方向、前景/背景样点、配置与父 Gray8 摘要。对外对象掩膜仍依 spec/16 用 255 表示前景。用于旧 D1 的二值输入若选择深色前景，应以不同角色声明 0 前景与 255 背景。A/B 从获准的源样点派生，避免读取合成 clean 真值。彩色受限 MP4 日后需要独立冻结矩阵、范围、primaries、transfer、色度取样与工具。转成 Gray8/二值后再复制通道只用于灰度回归演示。[OpenCV 分析](../../spec/16-opencv-artifact-analysis.md) · [PNG 色彩声明](https://www.w3.org/TR/png-3/) · [C 外部媒体 Profile](../c-video-repair/pipeline-contract-v0.1.md#7-外部媒体-profile)
4. **验证空间后再消费。** 首期要求各分支像素网格同尺寸、方向固定且无裁剪、旋转、缩放或留边。将画布几何统一解释为左上原点、x 右、y 下的像素边界空间，半开范围 `[0,W) × [0,H)`。源像素索引 `(i,j)` 的中心在此空间为 `(i+0.5,j+0.5)`；OpenCV 光栅地标使用整数样点，连接到边界空间时按约定加半像素。POP 已使用像素中心，保留其 producer 约定。连接到 Scene 时记录单位、viewBox、fit/letterbox、轴向和明确的 pixel-to-scene 变换。若后续开放变换，按声明顺序执行裁剪→旋转→缩放→摆放，记录整数半开 crop、旋转方向与枢轴、交换后的高宽、有理比例、插值与边界填充。逆变换只在保留区域内有定义，裁掉的支持域不能恢复。候选证据与写入授权各自变换与验证。[Raster 坐标](../../spec/56-controlled-raster-observations.md#coordinates-and-canonical-geometry) · [POP 像素中心](../../spec/27-pop-structure-reconciliation.md#pixel-coverage) · [SVG Renderer](../../spec/08-svg-renderer.md) · [C ROI](../c-video-repair/pipeline-contract-v0.1.md#4-roi掩膜与配置)
5. **发布与联接。** 独立复核程序从批准的源快照顺序重建帧索引及时间，重算文件和像素摘要、转换和派生产物，对每条映射检查帧来源唯一性。对 FFV1 兼容派生逐帧解码验证像素、源索引和时间，禁止从文件名推断 origin。先验证 A → B 的来源闭环，再验证 B → C 的消费、授权和输出映射。时空或来源错误拒绝该联接，记录首个错误及来源索引，在产生接受、修复或发布副作用前结束。C 若被批准用独立路径运行，应明确记录未消费跨域提示。C 输出重新编号或采用编码器 time base 时保留精确转换，逐个展示时间比对 before/after/comparison 与无损 RGB8 父帧。对于相同内容的重复帧，验证的是已冻结时间轴与来源记录；像素观测本身无法判定不可区分帧的潜在交换。[S11D 验证器](../../svm/video_ingestion.py) · [C 媒体核验](../../prototype/video_restoration/media.py) · [集成负例](../program/INTEGRATION_TEST_PLAN.md)

空间校验算例采用左上边界坐标。对 `[10,20,14,23)` 的 4 × 3 原图区域，源索引 `(11,21)` 的中心是 `(11.5,21.5)`，裁剪后为 `(1.5,1.5)`。若后续 Profile 允许顺时针旋转 90°，在 3 × 4 的目标边界空间用 `(u,v) → (3−v,u)` 映射，再按显式倍数缩放。该算例校验方向、源点约定与裁剪边界。首期在元数据或映射中出现这些非恒等操作即拒绝。

## CI_TEST 建议用例

| 用例 | 刺激与通过条件 |
| --- | --- |
| 正常共源与两种时基 | 同一 RGB8 输入在 Gray8/二值分支和 RGB8 分支以来源 occurrence 一一对应，24 ticks/s 和 C 本地 12 ticks/s 可核回相同有理时间。两次独立重建的语义映射与规范像素一致。固定工具跨 Windows/Linux 实测后才能宣称支持。 |
| 同字节的重复帧、同内容的不同字节 | 两个实际展示索引共享帧摘要仍维持两个来源 occurrence。另一份等像素、不同压缩的 PNG 产生不同文件 SHA。相同样点字节若尺寸、通道或颜色解释不同，内容等价判定拒绝。 |
| 同时间异源、帧交换、伪造来源 | 两份媒体在同一有理时间出现；交换两个内容不同的 RGB/Gray 帧并重算它们的局部摘要；交换重复帧的 occurrence 记录、源索引或 tick。独立核对冻结父清单和派生闭环，拒绝全部伪造联接。 |
| 时间不精确、重复/缺失 PTS | 将 2997/100 替成 30000/1001、出现重复或倒序 PTS、用 DTS 或估算值、选择使源时间映射出非整数 tick 的 Timebase。报告实际值与期望，不发布映射。 |
| 丢帧、抽样和缺观测 | 截断文件、删除源帧、以复制前帧补洞均拒绝。合法子采样继续用源索引。源帧在但 A/B 缺证据时保留帧和缺失状态，B 不能生成占位观测。 |
| 颜色、极性及假真值 | RGB/BGR 交换、导入不同 gamma/profile、Gray8 阈值错一档、前景极性颠倒、派生使用 clean 参考或非批准源。拒绝不兼容配置及其子链。色条、临界样点与独立评分用于检查冻结规则。 |
| 空间和授权 | 尺寸不等、未声明旋转、错 crop/scale、像素中心偏半个像素、错 viewBox、超出保留区域、A 掩膜替代 C 授权。未获批映射拒绝消费；C 授权外无损像素保持不变。 |
| 派生与输出 | 父引用缺失、环路、路径越界、文件与像素摘要不一致、不同配置混包、before/after 时间错位或对照半幅交换。报告首个失败阶段与索引，不发布成功状态。 |

用例接入 [INT-01–06](../program/INTEGRATION_TEST_PLAN.md#集成用例与通过条件)。现有 [S11D 计时/重复/伪造测试](../../tests/test_video_ingestion.py)与 [摄取发布加固测试](../../tests/test_video_ingestion_hardening.py)可以复用，不能代替跨域负例运行。

## 责任和策划决策

| 角色 | 责任 |
| --- | --- |
| PROJECT PLANNING | 共同决定源资产、首期 Profile、版本治理、跨域输入与阶段验收；委派共源清单生产者，要求 A/B/C 与 CI_TEST 评审。 |
| A | 实现侧提供和验证 Gray8/二值生成、Mask/Geometry 空间与来源；用 A 的独立 Demo 和 Ground Truth 核验结构质量。 |
| B | 复核来源 occurrence、整数 tick、视角和空间单位，保留可验证的观测端点、缺失和置信；按获批接口交给 C。 |
| C | 确认 RGB8、色彩、帧映射和写入授权，独立验证 C 的修复结果、before/after、导出 PTS 与来源保留。 |
| CI_TEST | 维护冻结夹具、独立校验和评分、正负例矩阵；保留相同候选 SHA 的平台、工具、输入摘要、失败日志和运行证据。 |

策划签收前需逐项决议：

1. 首期批准 RGB8 无损主包还是二值 FFV1 冒烟配置。冻结素材尺寸、时长、帧率、时间基和允许的可追回源。
2. 冻结 sRGB 输入解释、定点 Gray8 公式、阈值/极性及旧 D1 兼容路径。以独立 A/B Ground Truth 确认二值分支是否保留需要的结构。
3. 确认共同 occurrence 键、现有 ID 的旁路映射、源码与配置摘要字段、清单生产方和独立校验方。
4. 确认首期同网格限制及 Scene 映射，裁剪、旋转、缩放和带色容器需要单独评审的升级条件。
5. 冻结 C 的提示授权和弃权边界、源帧缺失拒绝、失败输出及不得发布的条件。
6. 确认负例必测集、受支持平台、复现环境和 P3/P4 签收口径。获批后另立规范与实施任务。[策划决策日志](../program/SVM_DECISION_LOG.md) · [项目质量门禁](../program/SVM_QUALITY_GATES.md)
