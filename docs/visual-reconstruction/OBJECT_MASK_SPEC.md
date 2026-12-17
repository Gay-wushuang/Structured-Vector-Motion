# DOC-03 · 对象 Mask

SVM-DOC-001 · 专题草案。记录受控灰度分析、证据提升及结构关系的边界。

```text
Gray8 PNG ReferenceArtifact → threshold/polarity → Binary Mask Artifact
                             → 8-connected components → analysis JSON / Structural Candidates
                             → 显式接受工件 → 选择候选 → Proposal → Region Entity + Relations
```

| 记录 | 当前语义 |
| --- | --- |
| Binary Mask | 输入限不透明的 8 位 PNG 灰阶原始样本，最多 32 MiB、16 megapixels。固定 8 连通，阈值范围 0–255。dark 用 `sample <= threshold`，light 用 `sample >= threshold`。输出 255 前景、0 背景。PNG 为 filter-0、stored DEFLATE，同尺寸同像素得同 Blob ID。 |
| Connected Component | 以 8 连通查前景且排除背景标签 0。记录像素面积、整数半开 bounds、规范化质心和 bbox-relative 像素集 SHA-256。候选按 bounds、面积、质心与 digest 确定性排序，ID 局限于本次分析。 |
| Structural Candidate | 可预览的证据条目，属于 `svm-component-analysis-0.2`。分析接受以 `AppendReferencesChange` 原子附加源、Mask 和分析工件。 |
| Region Entity | 选中的已接受候选由 Promotion Adapter 验证并原子生成稳定中性 Region，携带 analysis ID、candidate ID、digest 和 bounds；没有渲染绑定、Style 或构造 Operation。提升仅消费已接受分析 JSON。 |
| Semantic Object | Region 可作为独立的可寻址对象。它的通用 `region` 标签只说明来源类型。灰度阈值和连通统计不产生语义类别或通用语义分割。 |
| Mask Geometry | Mask 的有效几何是像素支持域。AABB、质心和 digest 描述该域；digest 用于验证，AABB 与 digest 无法代替该域的像素覆盖或矢量轮廓。需要 Geometry 时采用另行验证的显式转换；例如受控光栅地标只对指定成分生成观测。 |

规范与实现见 [spec/16-opencv-artifact-analysis.md](../../spec/16-opencv-artifact-analysis.md) · [spec/17-component-promotion.md](../../spec/17-component-promotion.md) · [spec/56-controlled-raster-observations.md](../../spec/56-controlled-raster-observations.md) · [svm/adapters/opencv_analysis.py](../../svm/adapters/opencv_analysis.py) · [svm/adapters/component_promotion.py](../../svm/adapters/component_promotion.py)。

## 追溯与关系

源 PNG、Mask、canonical analysis JSON 分别留存 Artifact 引用和摘要；阈值、极性、编解码/算法版本记录于描述符和分析证据。Mask 像素身份独立于来源。同一 Blob 可与不同分析来源关联。Region 的 `derived-from` 精确引用提升所用 Artifact、候选 ID 和 digest；`bounds-contains` 仅对同一分析中不同且已验证的半开 AABB 记录直接包含。它支持查询框范围，语义父子、遮挡、Render Stack 和构造各有独立含义。[spec/18-structural-relations.md](../../spec/18-structural-relations.md) · [svm/structural_relations.py](../../svm/structural_relations.py)

Golden H 验证精确阈值、连通统计及稳定工件，Golden I 验证提升和来源，Golden J 验证正交关系与收敛。[tests/test_opencv_analysis_adapter.py](../../tests/test_opencv_analysis_adapter.py) · [tests/test_component_promotion_adapter.py](../../tests/test_component_promotion_adapter.py) · [tests/test_structural_relations.py](../../tests/test_structural_relations.py) · [examples/derived/012-opencv-analysis/component-analysis.json](../../examples/derived/012-opencv-analysis/component-analysis.json) · [examples/imported/015-structural-relations.svm.json](../../examples/imported/015-structural-relations.svm.json)
