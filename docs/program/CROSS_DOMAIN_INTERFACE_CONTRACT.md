# A / B / C 跨领域接口契约

SVM-DOC-002 · P1 评审草案。下列 MUST 表示首期交换接口的建议要求，字段为逻辑字段，未分配正式 Schema、媒体类型或公共 API。既有协议按各自版本处理。Core Document 仍遵循 [格式规范](../../spec/02-document-format-v0.1.md)及[正式仓库 Schema](../../schema/svm-document-v0.1.schema.json)。

## 记录与所有权

交换包 MUST 声明契约/profile 版本、生产者版本、配置摘要、媒体/帧定位、引用工件的媒体类型与摘要。下列 ID 为逻辑引用。路径是定位信息。分辨含真实值的记录、可疑候选、不可用、输入失败；消费者不得用空值、上一帧或零运动自动补成有效观测。草案首期建议各现有格式经显式映射纳入统一清单，保留源字段与源工件。

| # | 记录 | 所有者 | 最小字段与约束 |
| --- | --- | --- | --- |
| 1 | Media Asset | 原媒体登记由摄取方；派生视频由 C | `asset_id`、字节工件引用、SHA-256、媒体类型、适用 stream/profile、原始或派生角色、派生时的父引用。 |
| 2 | Video Frame | 摄取方 | `occurrence_id`、资产与 stream、frame index、timestamp、可选整数 tick、帧 Artifact ID、宽高、采样/像素和色彩 profile。相同像素的不同 occurrence 分开。 |
| 3 | Frame Index | 摄取方 | 解码结果的原始展示顺序，0 起始。抽样保留原索引。导出如需新序号，另记源索引映射。 |
| 4 | Timestamp | 摄取方 | 以约分的有理秒表达展示时刻，分母正。容器原始 PTS 与其有理 time base 在可用时单独保留；处理时间不参与。 |
| 5 | Timebase | 摄取方声明，B/C 校验 | 正整数 `ticks_per_second`、映射的时间原点及整数 `tick`。首期零起点输入用 `tick = timestamp × ticks_per_second`；不能整除则拒绝映射。容器时间基和 SVM 采样 Timebase 各自记录。 |
| 6 | Coordinate Transform | A/摄取方产出，B/C 消费 | `from_space`、`to_space`、单位、方向、帧/适用区间及带版本的有限系数/规则。记录采样原点、裁剪、视窗、取整；需要逆变换时须可逆。 |
| 7 | Object Observation | A | `observation_id`、occurrence 引用、单帧 Object Identity、有效观测属性或原因、Mask/Geometry 候选引用、算法与输入证据。 |
| 8 | Object Identity | A | `occurrence_id + producer_namespace + local_object_id`。标识该 occurrence 中的对象假设，与 SVM Entity ID 的关联需要显式记录。 |
| 9 | Temporal Identity | B | `temporal_identity_id`、有序实际观测绑定、关联证据与生成/确认来源。相同 Object ID、Mask 摘要或几何不能据此自动合并。 |
| 10 | Mask | A 产结构掩膜，C 产/签修复掩膜 | `mask_artifact_id`、occurrence、宽高、坐标空间、编码、值域与角色、策略及来源。建议基线 gray8 0/255；软 alpha、行程 JSON 另声明 profile。 |
| 11 | Layer Candidate | A | `candidate_id`、occurrence、覆盖 Mask/Geometry 或区域引用、候选角色、可选次序与坐标含义、支持状态及依据。次序仅用于指定候选上下文，显式接受才能改 Render Stack。 |
| 12 | Geometry | A 产观测几何，Core 管理已接受定义 | 类型与版本、坐标空间/放置、路径/参数/轮廓或 Artifact ID、填充规则、精度、来源。填充区域与轴对齐边界各自标明。 |
| 13 | Motion Track | B | Temporal Identity、属性/单位、精确时基、观测覆盖、轨迹或 Keyframe、插值/基准及来源、置信度、相机补偿标记。候选与正式 Track 各有身份；正式作者化需目标绑定与 Revision。 |
| 14 | Keyframe Candidate | B | 候选 ID、Temporal Identity、目标属性、已观察端点、值/区间语义、Timebase、置信度、证据链。按 spec/62 时须遵循完整链和缺口规则，提升后取得实际 Keyframe ID。 |
| 15 | Occlusion Evidence | B | 身份或待关联对象、occurrence/范围、缺失/遮挡分类与原因、候选遮挡者（有则引用）、端点、状态与来源。缺失原因未知时标 `UNKNOWN`。 |
| 16 | Tracking Failure Interval | B | 身份或跟踪任务、计划时基、首/末失败 tick（含端点）、逐项失败 occurrences/原因、可用相邻观测与证据。末尾开放性和无观测端点按 profile 声明。 |
| 17 | Repair Region | C | 修复任务和 occurrence、授权 ROI、缺陷/拖影/光度角色、Mask/变换引用、允许操作、授权来源；提示与授权记录分别引用。 |
| 18 | Restoration Result | C | 源帧与独立结果帧工件引用、同一时间映射、修复区域、参数版本、逐区状态/原因和可选评分引用。无供体可报告未处理并保留源值。 |
| 19 | Render Artifact | 生成方；C 负责视频输出 | 工件 ID、摘要、媒体类型、尺寸/色彩/时间、来源配置。若来自 SVM，记录 Document / Revision、采样范围、逐帧 FINAL 当前验证、光栅化版本与命令。 |
| 20 | Export Manifest | C | 源和派生工件、帧索引/PTS 映射、色彩与编码 profile、工具版本与参数、每份输出摘要、修复状态及独立媒体校验状态。对照半幅对应同源时刻。 |

字段映射依据 [Artifact 与系统边界](../../spec/05-system-boundaries.md)、[视频 occurrence](../../spec/59-deterministic-video-frame-ingestion.md)、[受控几何观测](../../spec/56-controlled-raster-observations.md)、[重复观测](../../spec/53-repeated-frame-observation-occurrences.md)、[跨帧身份](../../spec/36-temporal-identity-promotion.md)、[候选](../../spec/62-keyframe-candidate-inference.md)及 [C 清单契约](../c-video-repair/pipeline-contract-v0.1.md#6-清单与可复核身份)。

## 联接、失败与写入规则

1. **A → B** 按 `asset + stream + occurrence` 取帧，再核验时间和坐标。以 Observation ID 连接证据。相同 Blob ID 只说明像素内容相同。A 的 Object Identity 不可直接替代 B 的 Temporal Identity。将 POP、光栅、SVG observation 转到共享视图时保留精确生产策略。既有 S11D manifest 使用 `frame_index`、有理 `source_timestamp`、`tick` 及独立 video occurrence；与 Raster occurrence 的连接由映射证据建立。
2. **B → C** B 发布可信区间、失败区间、坐标参考与支持程度。C 可在独立获准的 ROI 内把运动用于对齐/供体筛选。运动估计不可直接成为 Restoration Result。证据缺失、相机与对象运动混用、时钟不对应时应弃权或走有明确定义的独立 C 路径。
3. **A → C** 单帧 Mask 可供候选对齐。必须显式指定极性、采样约定、尺寸和遮罩角色。内容 Mask 不能变成授权 ROI。共同来源如需灰度和 RGB8 双表示，保留已验证的派生关系和同 occurrence 对应；不假设像素域或哈希相等。
4. **C → 输出** 发布独立的 before、after、comparison 和 Export Manifest，原媒体保持不可变。校验源摘要、同步、完整解码和授权状态。媒体校验与修复完整性分别报告，部分修复状态必须可被消费者识别。
5. **版本和权限** 未知必要版本、无效哈希、损坏帧、错序、无法精确映射的时间、无明确转换的坐标空间均拒绝相应交接。声明的缺失按 profile 保留为缺失。变更已接受 Document 须经匹配 base Revision 的 Proposal 和已注册 Change 原子接受；运行时插值和编辑器状态不进入观测交换。

## 首期联接示例

一段零起点 12 fps 的受控来源中，展示索引 0 与 1 可以解码出相同字节。按 24 ticks/s 采样，源时间分别为 `[0, 1]` 与 `[1, 12]`，tick 为 0 与 2。两条 Frame occurrence 分别引用同一帧 Blob。A 在各帧使用相同的局部 ID `object:01`，所得两个单帧身份仍不同。B 可以将两个实际 Observation 绑定至一个经验证的 Temporal Identity，也可因歧义而保留未绑定状态。C 按 occurrence 找到同源 RGB8 帧，在独立授权的 Repair Region 内使用有效提示，输出独立结果帧 ID。上述索引与时间为示例，生产记录使用真实摘要和精确映射。

首期整数索引、tick、尺寸和掩膜边界均按记录原样传输。时间比值用两个整数 `[numerator, denominator]`。坐标和运动数值必须有限，并携带单位和目标含义。相同 profile 同时允许工件字节摘要与规范像素摘要时显式标注各自的计算对象。文件路径、名称和缓存位置不能用于替代摘要或 occurrence。

## 接口缺口

| 缺口 | 已有可复用证据 | 需要评审的决定 |
| --- | --- | --- |
| 共用媒体 profile | S11D 严格二值 FFV1；C 原型 RGB8 PNG 输入和 H.264 MP4 输出 | P3 采用并列派生表示，或立项实现共同摄取；冻结颜色、计时、摘要及转换规则 |
| 逐帧结构候选 | OpenCV Region、POP coverage、LayerD/LayerPeeler 快照各自有语义 | 冻结 Layer Candidate、局部 ID、角色、Mask 外部格式及几何映射 |
| 跨帧交付 | R0/R1、S0/S4、spec/55/61 和研究 Viewer | 冻结 Track Candidate / Failure Interval / Occlusion Evidence 记录与端点语义，选定可接受的证据来源 |
| 运动到修复 | B 已有表观与补偿运动；C 同坐标供体原型 | 确认 B 提示在 C 的允许出场条件、遮挡与失配退化、授权分离 |
| 输出与验收 | R1-002 运行清单、媒体及评分证据，C 专题草案 | 冻结 C 结果/导出状态、产物清单、平台与颜色验证及 CI 范围 |

策划决策索引见[决策日志](SVM_DECISION_LOG.md)。
