# DOC-02 · 图片矢量化

SVM-DOC-001 · 专题草案。此处记录 Golden D–G 支持范围，模型、算法和公共接口以对应规范为准。

```text
Raster → PNG ReferenceArtifact → Bitmap Trace → Proposal
       → 显式接受至 Revision → CreatePath → PathToPolygon
       → FINAL Geometry (polygon_set) → Evaluated Scene → SVG
```

Asset 字节按 SHA-256 寻址。Trace 在 Adapter 内解析 PNG 并生成一份 Proposal，预览保持基底不变。接受以原子 Change 写入引用、Entity、Operation 和输出绑定。Entity 的可渲染几何绑定 `PathToPolygon.geometry`。以 `CreatePath.d` 保存 Bézier 路径；平面化在能力后端按记录参数执行。[spec/13-bitmap-trace-adapter.md](../../spec/13-bitmap-trace-adapter.md) · [spec/12-path-to-planar-geometry.md](../../spec/12-path-to-planar-geometry.md) · [svm/adapters/bitmap_trace.py](../../svm/adapters/bitmap_trace.py) · [svm/backends/shapely_geometry.py](../../svm/backends/shapely_geometry.py)

## 输入和拓扑

- 媒体类型及实际格式均为 PNG，最多 32 MiB 和 16 megapixels，先校验大小、头部与尺寸。带 alpha 或透明声明（如 tRNS）的输入被拒绝。支持不透明 PNG 经 Pillow `L` 灰度转换及可选反相；记录阈值、Potrace 曲线选项、预处理版本与路径参数。像素坐标保持原尺度。[spec/13-bitmap-trace-adapter.md](../../spec/13-bitmap-trace-adapter.md)
- `CreatePath` 使用规范化路径数值；真实 Bézier bounds 由规范路径和导数极值计算。显式 `PathToPolygon` 以 Document 单位的正有限 `tolerance` 和 `evenodd/nonzero` 填充规则平面化。支持域为可闭合的规定路径语法，开放子路径和弧不在初始范围；退化输入按规范拒绝。自交的填充解释与重追踪匹配器的拓扑限制各自有规则。[spec/12-path-to-planar-geometry.md](../../spec/12-path-to-planar-geometry.md) · [spec/15-entity-reconciliation.md](../../spec/15-entity-reconciliation.md) · [svm/path_bounds.py](../../svm/path_bounds.py)
- 一个顶层 contour tree 产生一个 compound-shape Entity 和独立 Operation 链。孔洞和孔内填充岛均保留在该树内，多棵根树分别创建 Entity。排序按 bounds 和 canonical path 决定初始 Render Stack 和后缀，单组件保留 Golden E 的无后缀 ID。OpenCV 的像素连通域是另一个概念。[spec/14-structured-trace-components.md](../../spec/14-structured-trace-components.md) · [tests/test_structured_trace_components.py](../../tests/test_structured_trace_components.py)
- 重追踪要求显式且连续的 Render Stack 范围，Operation 不可被外部依赖或共享，限闭合、严格嵌套或分离的简单环。v0.3 采用 bounds IoU、填充感知质心和面积、归一化轮廓相似度的确定性匹配。预览列出 unchanged、changed、added、removed。匹配的 Entity、Operation ID 和 Style 保留，新增对象分配新 ID，全量替换在显式接受后提交。[spec/15-entity-reconciliation.md](../../spec/15-entity-reconciliation.md) · [tests/test_entity_reconciliation.py](../../tests/test_entity_reconciliation.py)

## 可验证输出及 Primitive 缺口

PNG→SVG 的证据覆盖确定性 `polygon_set`、孔洞、多组件、容差失效和可复现 SVG。编辑和重算以可接受的 Document 为来源；SVG 是导出投影。[spec/08-svg-renderer.md](../../spec/08-svg-renderer.md) · [tests/test_path_to_polygon_contract.py](../../tests/test_path_to_polygon_contract.py) · [tests/test_bitmap_trace_adapter.py](../../tests/test_bitmap_trace_adapter.py) · [examples/imported/009-bitmap-trace.svm.json](../../examples/imported/009-bitmap-trace.svm.json) · [examples/rendered/010-structured-trace.svg](../../examples/rendered/010-structured-trace.svg)

POP Adapter 消费固定的 Operation-Prefix 和续写 token，版本化解码为矩形/椭圆图元；模型执行在 SVM 外。当前 Bitmap Trace 产出 Path/Polygon，通用 Raster-to-Primitive 识别没有受支持入口。受控光栅地标来自显式选择的轮廓观测，可供运动证据使用，亦未提供任意位图的图元识别。[spec/26-pop-output-adapter.md](../../spec/26-pop-output-adapter.md) · [spec/42-pop-geometry-observations.md](../../spec/42-pop-geometry-observations.md) · [spec/56-controlled-raster-observations.md](../../spec/56-controlled-raster-observations.md) · [tests/test_pop_real_runner_evidence.py](../../tests/test_pop_real_runner_evidence.py)

## 许可边界

`trace` 可选依赖隔离第三方 `potracer`（GPL-2.0-or-later）。Core 不导入该引擎。已接受 Document 保留普通 Operation，可由支持的后端继续求值，无需追踪引擎。[spec/13-bitmap-trace-adapter.md#capability-and-license-boundary](../../spec/13-bitmap-trace-adapter.md#capability-and-license-boundary) · [pyproject.toml](../../pyproject.toml)
