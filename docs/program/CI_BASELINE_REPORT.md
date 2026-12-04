# CI_TEST-001 · SVM 测试基线调查

调查日期 2026-12-02。基线为 `main` 的 `deef4dc571388b1233506ec8e9e1db4c4f54f25d`，调查开始时工作区干净。本文记录仓库配置与测试证据，策划线验收待签收。

## 现有 CI 工作流

| 项目 | 仓库基线 |
| --- | --- |
| 工作流 | `.github/workflows/ci.yml` 是唯一工作流，名称 `CI`，在 push、pull request 触发，`contents: read`。 |
| 矩阵 | 单一 `quality` job，Ubuntu/Windows × Python 3.11/3.12 共四格，`fail-fast: false`。Checkout v4，Setup Python v5，启用 pip 缓存。 |
| 安装 | 升级 pip 后执行 `python -m pip install -e ".[dev,geometry,svg,trace,analysis]"`。项目声明 Python ≥3.11。基础依赖为 jsonschema 和 svgpathtools，附加依赖包含 Shapely、Pillow、potracer、固定版本 OpenCV headless 4.14.0.94，以及 Ruff、Pyright。 |
| 静态检查 | `python -m ruff format --check .`、`python -m ruff check .`、`python -m pyright`。Pyright 检查 `svm`，Ruff 和 Pyright 配置面向 Python 3.11。 |
| 自动测试 | `python -m unittest discover -s tests -v`，随后另跑 `research.studio-motion-reconstruction.test_armor_validation`。 |
| CLI smoke（14 步） | validate 共 6 个（001、004、006、012/H、013/I、015/J），渲染共 5 个（007 及 008–011，D–G）。另执行 OpenCV analyze 与两次 promote（I、J），提升均为预览。渲染 smoke 检查命令是否成功，冻结 SVG 一致性由相关 unittest 断言。 |
| 工作流覆盖缺口 | 仓库工作流没有 C 专项、A→B→C job、resvg 或独立 FFmpeg/ffprobe 安装步骤、生成物上传步骤。B 通过全量 unittest 执行。OpenCV 轮子内的解码能力与命令行媒体工具是不同依赖。 |
| 仓库外状态 | GitHub 远端矩阵最近结果、必需检查和分支保护状态为未知。本调查依据工作流声明，不以配置推定通过。 |

来源：[CI 配置](../../.github/workflows/ci.yml) · [项目依赖与工具配置](../../pyproject.toml) · [工程质量门禁](SVM_QUALITY_GATES.md)

## 现有单元和集成测试

静态盘点 `tests/` 下 64 个 `test_*.py` 模块、504 个 `test_*` 方法。这里的计数单位是定义的方法，子用例沿用各测试自己的统计。单元级主要检查参数、路径、拓扑、插值、时钟、相机约定、权限及错误处理。集成级覆盖 Adapter → Proposal → Revision、渲染和 CLI 往返、显式身份/绑定 → Track，以及 AVI → 观测 → 可编辑工程。若同模块包含两级断言，矩阵标为混合。

研究目录另有 4 个测试模块、18 个方法。Armor 验证 7 个方法由 CI 显式运行，另有重建 5 个、片段作者化 5 个、离线 Viewer 1 个为独立入口。还需区分 `tests/test_armor_hardening.py` 的 9 个方法，它们已经计入 504 并由全量发现。研究入口中包含替身和受控素材测试；真实 Armor MP4 的标注随仓库保存，重放所需原片由本地持有。

| 检查目录 | 可追溯资产及用途 |
| --- | --- |
| `examples/` | 001/003 支撑 Golden A/B。004–015 的示例、资源和冻结 SVG 支撑结构、证据与渲染回归。020/021 保存 POP 原始令牌、真实输出采集、掩膜及结构证据。017–027 支撑编辑、动画与集成渲染。028–037 提供受控运动、相机、重复帧、稀疏观测及像素恢复真值。038 提供 AVI；039 提供受控 AVI 到可编辑工程编排配置。 |
| `research/` | NPA 是契约调查，真实推理输出缺少可执行 fixture。Studio motion reconstruction 有合成生成/评分、重锚、作者化、Viewer 与 Armor 标注。研究证据有自己的适用范围及权限。 |
| `prototype/` | `motion-timeline`、`anchored-regeneration` 为浏览器原型，目录内未见自动浏览器验收入口。 `video_restoration` 提供 C 合成、修复、评分及 B→C `selfcheck`；R1-002 归档含 MP4、报告、清单、预览及历史日志。 |

C 原型 README 中“尚无专题文档”的描述属于历史记录。调查 SHA 已包含 `docs/c-video-repair/` 的草案。R1-002 的历史受控结果为修复 `partial`、媒体 `verified`。C 正式 G1/G3 的签收仍待正式验收证据。

来源：[分类与复用矩阵](ABC_TEST_COVERAGE_MATRIX.md) · [Phase 1 示例](../../examples/039-controlled-video-editable-svm/README.md) · [研究入口](../../research/studio-motion-reconstruction/README.md) · [NPA 调查](../../research/npa/README.md) · [C 原型](../../prototype/video_restoration/README.md) · [C 历史自检](../../prototype/video_restoration/evidence/r1-002/logs/selfcheck.log) · [C 验收草案](../c-video-repair/acceptance-criteria-v0.1.md)

## 本地验证与验收状态

本地以 Windows Python 3.12.4 在临时虚拟环境安装仓库声明的依赖。包索引连接失败后重试成功。执行结果如下。

| 检查 | 本地结果 |
| --- | --- |
| 全量 unittest | 504 项通过，耗时 508.587 秒，包含 Golden A/B。 |
| Armor 研究测试 | CI 单列的 7 项通过。 |
| 额外研究测试 | 合成重建、片段作者化、离线 Viewer 共 11 项通过。 |
| CLI smoke | 14 条均返回 0，渲染产物写入临时目录。 |
| 静态检查 | Ruff format（274 个文件）与 lint 通过。Pyright 在激活临时环境后通过，0 错误、0 警告。 |
| 交付核对 | AST 计数核对 64 个常规及 4 个研究测试模块。常规模块与矩阵逐一对应，交付的本地链接通过存在性检查。 |
| 未运行 | 远端四格、真实 Armor 原片、本地 C 原型媒体自检、正式 C 与 A→B→C 验收。独立 resvg、ffmpeg、ffprobe 未在本地 PATH 中发现。 |

P0 提交本文与矩阵供策划核查。P1 待冻结首个互通 profile、独立真值、数据和工具。P2–P4 的实施及运行按另两份计划评审。现有 CI 配置、Core、Schema 与测试断言保持原样。

来源：[独立 Ground Truth 计划](GROUND_TRUTH_TEST_PLAN.md) · [跨域测试计划](INTEGRATION_TEST_PLAN.md) · [工作线职责](SVM_WORKSTREAMS.md)
