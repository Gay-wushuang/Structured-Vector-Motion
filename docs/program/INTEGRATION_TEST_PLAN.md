# CI_TEST-001 · A→B→C 跨领域测试计划

P1 草案待评审。P3 验证同一来源在 A 结构重建、B 时序运动和 C 视频修复之间的联接。P4 在同一候选 SHA 上汇总三域独立结果与本计划的完整运行。

## 已有可重放链路

| 链路 | 直接复用入口 | 底线 |
| --- | --- | --- |
| A→B | `tests/test_pop_geometry_observations.py`、`test_observed_scale_tracks.py`、`test_multi_object_raster_recovery.py` | 检查结构来源到观测、身份、补偿和 Track。 |
| 真实容器→B | `tests/test_video_ingestion.py`、`test_video_recovery.py`、`test_phase1_demo.py`，使用 038/039 | 保持 AVI→精确时钟→12 Track→隔离编辑及原断言，提供引用、哈希、拒绝和时钟样板。 |
| B 采样→C | `python -m prototype.video_restoration.motion selfcheck --run build/ci-test-001-bc --resvg resvg --ffmpeg ffmpeg --ffprobe ffprobe` | 记录现有 96 帧、12 fps、固定相机样例的 FINAL 当前→RGB8→修复→MP4 证据。使用全新输出目录；记录 resvg 0.44.0 与 FFmpeg/ffprobe 等版本。 |

上述回归分别保留自己的输入和阈值。R1-002 已验证从已批准 Document 渲染到 C，B 的观测轨迹加权、对齐或供体筛选仍需正式接口和用例。来源：[Phase 1](../../examples/039-controlled-video-editable-svm/README.md) · [R1-002](../../prototype/video_restoration/README.md) · [接口草案](CROSS_DOMAIN_INTERFACE_CONTRACT.md)

## 首个端到端夹具

建议由独立夹具生成受控 8 秒、12 fps 固定相机片段，含两不对称对象、一段重复像素、一段遮挡和显式授权区域。时间基建议 24 ticks/s，对应展示索引 `i`、源时间 `i/12`、tick `2i`。固定几何和已知解析轨迹给出独立结构及运动真值，封存 clean RGB 参考及评分区域。先验收固定机位的移动物体，移动相机修复另行立项后加入测试。

1. 同一来源登记不可变资产和 occurrence 清单。冻结 A/B 可用的二值结构表示与 C 可用 RGB8 派生表示的来源、转换版本、摘要、帧序、像素坐标及色彩规范。评审时确认二值 AVI 和 RGB8 流如何从同一素材确定性派生；两份副本通过明确的来源记录和 occurrence 对应关系联接。受控退化规则和种子冻结，独立隐藏 clean 帧及标注；生产者不得以真值替代 A/B 的实际输出。
2. A 逐 occurrence 生成观察/Mask/Layer/Geometry。B 只接受验证过的联接记录，输出可信运动、明确失败区间，并按获批绑定和 Proposal 规则选择性作者化。记录观测覆盖与采样/插值的区别。
3. C 从同一来源清单找 RGB8 输入，以独立签发的 Repair Region 掩膜授权。结构 Mask 和运动提示仅在对应 occurrence、坐标以及获批 ROI 内参与对齐/供体选择。出现未知或不可信证据时，通过已批准的 fallback 或弃权处理并记录原因。对提示做开/关对照；正例用报告验证实际消费的证据、像素/供体决策和 ROI，不能只比较是否收到提示。
4. 验证源字节、Document 与 Revision 摘要保持一致。独立评分比较无损 before/after，核对媒体包中的源/派生记录、PTS、对照半幅及解码。另跑一条 B 侧已接受 Document 的 FINAL 渲染到 C 的回归。如果正式 C 演示要求四项组合，补获批漂移样例并按 C 的独立验收门槛评分。

## 集成用例与通过条件

| ID | 输入或故障 | 通过条件 |
| --- | --- | --- |
| INT-01 A 正常交接 | 冻结来源、可见图层、带洞结构及已知像素坐标 | 所有工件通过摘要、媒体类型、版本、尺寸与时空校验；A 的掩膜/图层匹配独立标注，B 的每个实际观测回查精确 occurrence 和 A 记录。 |
| INT-02 B 正常交接 | 两对象不同轨迹，处理中含重复帧和遮挡 | 同 Blob 的 distinct occurrence 不合并，重复局部 Object ID 不自动合并身份；B 对匹配及数值独立评分，缺口零伪造观测。若作者化，显式绑定与单目标编辑正确，无额外 Revision 副作用。 |
| INT-03 C 正常交接 | 有效提示和独立授权 ROI，附提示关闭对照 | C 报告引用、消费时刻和经授权的对齐/供体选择；合法操作只影响允许像素。导出 before/after/comparison、清单与独立评分，执行 C-GT-01–04。 |
| INT-04 坏联接 | 错资产/工件哈希、未支持版本、坏媒体/坐标、错序、非整数 tick、尺寸/极性不符、缺 Mask | 消费前明确拒绝相应联接，无静默取整、复制帧或用文件名顶替摘要；没有错误提升或发布。 |
| INT-05 权限与弃权 | 伪造选择、过期绑定、无修复授权、提示越 ROI、未知运动、诱饵或相机/对象变换混用 | 不合法 Change 原子拒绝；C 对不可信提示明确拒绝或使用批准的独立路径，授权外逐像素不变。 |
| INT-06 导出与重放 | 错 PTS、交换半幅、坏编码、解码短帧和发布中断；两次正常运行 | 独立解码发现所有故障，留存首个失败；旧结果不冒充当前成功。正常运行记录各阶段确定性，同平台比较规范像素和语义摘要，跨平台按获批 profile 校验媒体。 |
| INT-07 FINAL 来源 | 当前 FINAL 场景，以及 PREVIEW/过期/失败场景反例 | 只有当前 FINAL 输入形成 SVM 渲染来源，逐帧来源可追到 Document/Revision、工具版本与采样；正式输出拒绝无效结果。 |

## 执行与签收

- **P1 策划决策**。冻结共同来源及颜色派生、交换状态语义、坐标/时钟、C 提示消费和权限、失败策略、真值和阈值；缺这些决策时，完整链路记 `BLOCKED`。A/B/C 负责人分别确认交付及消费约定。
- **P2/P3 CI_TEST**。先执行现有四格门禁与可复用回归。后续建议将轻量契约正反例纳入 PR，将固定工具的三域及完整媒体验收作为专项运行，保留 Windows/Linux 同候选证据。专项必须报告通过、失败及未运行项。
- **P4 REVIEW 与策划**。保存输入及派生媒体摘要、C 原始/修复/对照视频、A/B/C 报告、独立评分、失败和发布日志。三域、完整链路及 Golden A/B、Proposal 回归齐全后进入签收。既有阶段运行结果按原范围呈现。

来源：[独立 Ground Truth 计划](GROUND_TRUTH_TEST_PLAN.md) · [跨域接口草案](CROSS_DOMAIN_INTERFACE_CONTRACT.md) · [质量门禁](SVM_QUALITY_GATES.md) · [C 集成边界](../c-video-repair/integration-boundary.md)
