# A · 视觉结构重建

SVM-DOC-002 · 策划验收草案。A 记录同一张图或同一帧的空间结构，交付单图 SVG / Primitive 和视频逐帧 Mask / Layer Candidates。实现范围逐项见[能力矩阵](CAPABILITY_BASELINE_MATRIX.md#a-视觉结构重建)。

## 图片路径

```text
Raster → Artifact → Trace / Analysis → Mask → Geometry → SVG / Primitive
       → Layer Candidates → Editable Scene
```

上图描述数据阶段。现有 Bitmap Trace 在适配器内二值化不透明 PNG，并直接提出 `CreatePath → PathToPolygon`；该路径没有独立的 Mask 交换产物。Structured Trace 把断开的填充成分分配给独立 Entity，内嵌孔洞随所属成分保留。重追踪在预览中比较 IoU、质心、填充面积和轮廓，显式接受后保留匹配 Entity / Operation 的身份。OpenCV 支路从灰度 PNG 独立产出 Mask 和连通域 JSON，之后可显式提升为中性的 Region。受控光栅观测再对显式选中且满足形状条件的成分生成有序轮廓地标。依据[Trace](../../spec/13-bitmap-trace-adapter.md)、[结构分解](../../spec/14-structured-trace-components.md)、[重追踪](../../spec/15-entity-reconciliation.md)、[OpenCV](../../spec/16-opencv-artifact-analysis.md)、[提升](../../spec/17-component-promotion.md)及[光栅观测](../../spec/56-controlled-raster-observations.md)。

| 对象 | 解释与约束 |
| --- | --- |
| Mask | 建议首期交换采用同帧尺寸的 8 位不透明灰度 PNG，0 表示角色之外，255 表示角色覆盖。OpenCV 的二值 Mask 为 0 背景 / 255 前景。POP 的 full/topmost 行程 JSON、LayerD 的 RGBA 均有自己的版本和覆盖语义，转换需声明规则，保留原工件。 |
| 像素坐标 | 左上原点、x 向右、y 向下、像素索引从 0 开始、整数半开边界 `[x0,y0,x1,y1)`。OpenCV 受控观测采用整数样本位置，POP 覆盖采样采用 `(x+0.5,y+0.5)`。 |
| Scene 坐标 | 使用 Document 空间及已记录的变换、单位和 SVG viewBox。与像素网格的映射须写明采样原点、缩放、裁剪和方向。现有受控光栅 profile 不加半像素偏移、不做 DPI 或 y 翻转。 |
| SVG Path / Primitive | `CreatePath.d` 是路径定义，填充区域通过显式带 tolerance 和 fill_rule 的 `PathToPolygon` 生成。Primitive 是带类型、参数、局部空间和姿态的图元，如矩形/椭圆。地标必须来自对应几何与版本。 |
| Object / Region | Object 是该帧的对象假设，Region 是可定位的像素/几何区域，可是连通成分或显式提升的中性 Entity。均保存帧范围与证据来源。 |
| Foreground / Background | 阈值前景表示像素满足分割策略，背景可仅是同域的掩膜补集。语义标签来自另行标注或有证据的候选，未判定时留空并注明原因。 |
| Layer Candidate | 给出候选覆盖、来源、可选几何/深度次序假设、支持状态。LayerPeeler 外部快照可经 SVG 归一化为可渲染层，LayerD 顺序及分类保留在证据中，POP topmost 覆盖和 Group 候选来自指定场景。 |
| Editable Scene | 从显式接受的构造、样式、绑定和 Render Stack 形成。独立 Region 可作为证据引用但当前不参与渲染。SVG 渲染是场景的可读派生输出，原生 `.svm.json` 保留编辑语义。 |

依据 [SVG 导入](../../spec/10-svg-import-adapter.md)、[PathToPolygon](../../spec/12-path-to-planar-geometry.md)、[LayerPeeler](../../spec/19-layerpeeler-output-adapter.md)、[LayerD](../../spec/20-layerd-output-adapter.md)、[POP 覆盖](../../spec/27-pop-structure-reconciliation.md)及[Group 候选](../../spec/28-conservative-group-candidates.md)。

## 视频帧路径

```text
Video → Frame → Frame Artifact → Mask → Layer Candidates
```

现有 [S11D](../../spec/59-deterministic-video-frame-ingestion.md)摄取严格 AVI/FFV1，输出 0/255 灰度内容和 occurrence 映射。这里的二值帧保留源极性。后续 [受控光栅 Adapter](../../svm/adapters/raster_geometry_observations.py)选择成分、生成分析/Mask 工件与 Primitive observations；[D1](../../spec/60-phase1-d1-freeze.md)依赖显式角色、组件和绑定。统一的逐帧 Layer Candidate 产物仍是接口缺口。向 B 交接时逐条携带 occurrence、原始帧索引、tick/Timebase、Mask 及几何引用、局部 Object ID 和变换。一次没有声明对象的观测不携带跨帧持久身份。样本见 [038 视频摄取](../../examples/038-controlled-video-ingestion/README.md)与 [039 可编辑恢复](../../examples/039-controlled-video-editable-svm/README.md)。

## 来源及独立验收

以源媒体/帧 Artifact 摘要、算法与语义版本、参数/阈值、掩膜角色、变换、候选 ID 和可选 Proposal/base Revision 串起来源。首期 Demo 草案采用 Golden E/F 验证单图可编辑路径和孔洞，再用受控短片验证双帧重复像素、逐帧 Mask 与可审查层候选。Ground Truth 冻结像素、对象区域、图层顺序及可编辑目标，由 CI_TEST 验证缺证据与错误输入。见[门禁](SVM_QUALITY_GATES.md)。
