# 从短片提取可编辑图层

本机研究预览。选择短片，检查第一帧的路径及随后几帧的运动候选，按需在独立 Studio 会话里继续编辑。原片只读。分析阶段没有自动接受操作。分类固定为 `experimental-only-not-svm-evidence`。

从[团队导航](../../docs/README.md)进入后，按需要选择入口。下面的步骤用于 1–24 帧的独立片段与 Studio 接受流程。

| 研究入口 | 主要实现与复核点 |
| --- | --- |
| [短片分层](app.py) | [媒体读取](media.py) → [候选分析](pipeline.py) → [预览与接受](bridge.py)。核对图层、时间戳和候选摘要。 |
| [全片矢量工作台](REEL.md) | [逐帧构建](reel_build.py)、[跨帧关联](reel_links.py)、[编辑渲染](reel_render.py)。核对命中帧、空档和导出。 |
| [自动结构检查](INSPECT.md) | [疑点检测](auto_anomaly.py)、[短时复核](inspect_video.py)。检查修补前后差异和拒识位置。 |
| [跨帧跟随与长时记忆](TRACKS.md) | [部件观测](part_follow.py)、[结构参考](structure_memory.py)、[持续异常检查](memory_scan.py)。检查早晚参考和疑似遮挡。 |

[共享几何与人物运动研究进度](SEMANTIC_MOTION_PROGRESS.md)记录了两份样片的本地验证结果和待解决问题。本次记录不含原型代码或素材。

通用流程不依赖私有样片。手工引导的[插画稳定实验](INK.md)与[上衣换色预设](REEL.md#样片上衣换色)仅供持有对应素材与独立审核记录的协作者复现。不要把原片、预设、权重或生成的工程加入 Git。

## 运行

在[仓库根目录](../../README.md)双击 [start-auto-layers.cmd](../../start-auto-layers.cmd)，或运行下面的命令。服务只监听 `127.0.0.1`，`--port 0` 自动选空闲端口。默认示例来自 [Demo 002](../../demo/002-style-rhythm/demo.mp4)。

```powershell
python -B research/auto-layers/app.py --open --port 0
```

- 依赖 Python 3.11+、NumPy、OpenCV、仓库的 Studio 依赖、PATH 上的 FFmpeg 和 FFprobe。新虚拟环境可用 `python -m pip install -e ".[geometry,analysis]"` 安装 Python 部分。
- 可选的 [U²-NetP](https://github.com/xuebinqin/U-2-Net) 提供显著前景概率，运行在 CPU 上。上游源码标注 Apache-2.0。权重来自 [rembg 的 ONNX 发行文件](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx)，[上游校验记录](https://github.com/danielgatis/rembg/blob/main/rembg/sessions/u2netp.py)对应 MD5 `8e83ca70e441ab06c318d82300c84806`。这里不分发权重，源码许可证不代替权重授权核查。
- 如要使用前景模型，先运行 `python -m pip install onnxruntime`，再运行 `python -B research/auto-layers/foreground.py`。显式下载到 `build/auto-layers/u2netp.onnx`，约 4.57 MB。加载前核对 SHA-256 `309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8`。应用本身不下载模型、不上传视频。缺少运行时或权重时使用局部图像算法，哈希错误时拒绝推理。
- 本机验证环境为 Python 3.12.6、OpenCV 4.14.0、NumPy 2.5.2、ONNX Runtime 1.32.0 和 FFmpeg / FFprobe `N-117730-g13129f1af4-20241109`。

## 试用

1. 点击「导入视频」或把文件拖到页面。定位镜头，点「使用播放位置」，选取 1–24 帧，再点「自动拆分」。可不加载模型。切换片段前先保存需要的修改。
2. 在「对照」下播放或逐帧检查。切到「单层」确认哪些像素属于同一个候选。选右侧图层后在矢量画面拖动，调色、更换顺序、开关可见性或修改联动投影。投影参数在这里编辑，进入 Studio 后表现为偏移路径。透明度按路径应用。
3. 「静态 SVG」导出首帧的 Core 渲染。「运动 SVG」按测得的 PTS 循环播放可见图层的候选姿态，使用 SVG SMIL。单层查看、播放位置和缩放不会改变导出范围。「分析记录」保存原始候选和当前编辑参数。
4. 「预览工程」默认构建静态候选。若有可靠运动，可先勾选「带运动导入」。确认弹窗显示 Core 渲染的第一帧与候选摘要。只有「接受并生成独立工程」才会通过 `ProposalAcceptor` 建立独立 Revision。接受后下载 `.svm.json` 和依据，或点「打开 Studio」。保存的 Document 不含原片、历史版本图或工作台状态。请在关闭本机进程前下载文件。
5. 每个服务只保留最近 8 份分析和最多 6 个 Studio 会话。超过会话数仍可下载工程。预览票据只能成功使用一次，再次预览会替换上一张票据。

## 处理范围与限制

- [解码](media.py)读取本地非空 MP4、MOV、WebM / Matroska 或 AVI，受容器和编码白名单约束。上限 512 MiB，源边长 ≤ 4096，源面积 ≤ 4096 × 2160。保留宽高比缩放到长边 ≤ 1280 且面积 ≤ 1280 × 720 的工作画布，短边至少 64。拒绝旋转或镜像元数据、非递增 PTS、远端输入和超预算输出。探测上限 10 秒，解码上限 30 秒。仅处理画面，不处理音轨和歌词。
- [分析](pipeline.py)在大幅画面突变时提前停止。首张解码帧定义画幅内的候选轮廓。高对比[字形与投影](lettering.py)依靠空间关系和可见像素，不做 OCR、字体识别或被遮挡文字转写。[前景](foreground.py)可能把相邻人物合并，也可能漏掉道具、头发和小字。缺少语义支持时只返回[色区路径](vectors.py)。
- 具有平涂区域和深色描边的画面会尝试[分离墨线](linework.py)。算法辨别实色与过渡色，先铺底色，再画墨线，并单独检查浅色区域内的灰色细线。[三次贝塞尔拟合](curves.py)沿闭合边界平滑，保留转角和孔洞。墨线依然是可填色路径，未恢复原画笔刷、中心线、字体或文字内容。
- [单行字标](wordmark.py)先检查反差、对齐、色彩和短时间支持，把可归属的分离装饰与主字形合并。字形孔洞保留，边缘在窄带内用灰度估算覆盖率。纯色字标底图记为 `wordmark-plate-v1`。深底亮字若在多个距离上都能测到衰减，会额外生成[光晕和稀疏亮点](halo.py)，记为 `measured-halo-v1`。光晕是独立近似图层，移动字形时要单独调整。复杂排版、遮挡或快速变化仍可能拒识。
- [自适应配色](shades.py)只在普通色区拟合误差较大、背景有足够路径预算时启用，记为 `adaptive-palette-v1`。使用最多 36 个平涂颜色，优先保留亮度反差大的小区域。渐变可见色带和小物件并色仍可能出现。密集纹理或轮廓超限时回退。
- 分析记录的 `paintMethods` 标明实际路径生成方式。`ink-cubic-v1` 表示墨线与填色分开拟合。纹理密集、缺少深色线条或超过路径预算时，可回退到 `palette-v1` 色区拟合。画面中的不同候选可以走不同方法。漩涡的程序化点纹独立生成。
- [同心环](backdrop.py)和[近中心漩涡](vortex.py)拟合可见结构并延伸到被遮挡区域。漩涡还须解释可见外圈的底色、多个内环亮暗关系和间隙，避免把普通斜向构图误画为漩涡。点纹由固定种子 1337 重建。普通底图使用局部插值。底图隐藏部分及颗粒均属于估计。图层拆分、颜色量化、边缘简化有损。
- 运动先试前后向光流的平移一致性，再试带留出角点检查的[相似变换](subject_motion.py)。若两者均无结果，允许再检查[平面运动](planar_motion.py)。该候选在每帧检验内部四个区域及边缘带的轮廓和灰度，记录为 `planar-edges-v1`。这只能解释图层整体的平移、旋转和缩放。屏幕内部动画、手指遮挡等变化不会随之重建。漩涡从极坐标相位估计旋转。弱证据保留静态图层。没有自动跨镜头身份、肢体绑定、完整相机分解或持续追踪。
- 平面运动可能让首帧外的区域进入画面。[跨帧补边](overscan.py)仅使用后续至少两帧支持的连续区域，并检查与裁切边相邻的颜色和可用路径预算。只追加已有填色对应的画幅外轮廓，使用方法 `observed-overscan-v1`，按边记录 `outsideReferencePixels`。坐标可能为负值或超过画布，首帧按画幅裁剪。这不处理从未显露的区域或被另一个对象遮挡的内部结构。
- 播放时，右上角会标明当前显示的是静态首帧还是运动候选。单层模式下可逐层核对。片段中检测到突变时只使用突变前的帧，`source.frameCount` 为解码数，`used` 为实际分析帧数。逐段对照只评价各窗口的首帧，不能推断中间每帧质量或不同窗口之间的身份一致性。
- [桥接](bridge.py)将证据字节存入独立 ArtifactStore，通过注册的 Change、Proposal 和权限检查预览或接受。每种填色会成为可独立编辑的路径实体。动态模式共享原始路径，在已有 Transform 上按毫秒 PTS 用离散填色轨切换姿态，末帧按最后一个间隔延长。不会建立已验证的身份或 Group 运动轨。静态和动画工程均受 512 KiB 上限约束。过大时可缩短片段或显式改用静态模式。

## 对照轮廓质量

[compare_edges.py](compare_edges.py) 仅用于离线评价，需额外安装 PyMuPDF（`python -m pip install pymupdf`）。导入、预览与渲染无需它。生成两份相同输入、相同起点与参数的 CLI 结果后运行以下命令。省略 `--roi` 可测整幅。

```powershell
python -B research/auto-layers/compare_edges.py --before build/old --after build/new --roi 10 10 200 120
```

工具核对文件摘要、原片摘要、参考帧 PNG、PTS 和尺寸后，按原工作分辨率对照两次 SVG 渲染。边缘 F1 允许 1.5 像素误差，细线要求两侧匹配且宽度变化不超过 1 像素。平直区域方向离散度降低时也要检查覆盖率和细线保留，避免误把模糊当作改善。指标使用灰度边缘，可能漏掉亮度接近的色彩边界。原片没有几何真值，这些数值无法证明物体身份、遮挡补全或全片质量。

## 命令行复现

先从仓库根目录运行内置示例。专项测试还覆盖全片工作台，需要额外安装 PyMuPDF，并使用带 libx264 的 FFmpeg 和 FFprobe。它们独立于仓库根目录的 `tests/` 测试集。请核对测试摘要中的跳过项。

```powershell
python -B research/auto-layers/app.py --video demo/001-group-motion/demo.mp4 --start 0.1 --count 12 --cv-only --output build/layers-preview
python -B -m unittest discover -s research/auto-layers -v
```

`--output` 要求新目录。所有文件生成后再发布。`reference.png` 是解码参考帧，`candidate.json` 包含场景和机器耗时，`evidence.json` 绑定候选、算法、时间戳和编辑，`preview.svg` 由 Core 从预览文档渲染，`motion.svg` 仅在有可见运动时提供。`report.json` 列出摘要和各文件哈希。比较重放结果时使用 `digest` 及各稳定文件哈希，机器耗时会改变 `candidate.json`。

如需动画工程，预览阶段就加入 `--motion`。检查预览后，使用相同素材与参数，换一个新目录，并额外传入 `--accept <report.json 中的完整 digest>` 才生成 `project.svm.json`。摘要不匹配时拒绝。可重复传入 `--example PATH SECONDS COUNT LABEL` 为本机工作台添加示例，分析器不依赖文件名或预设时间点。
