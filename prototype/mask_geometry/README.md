# A-IMPLEMENTATION-008 · Mask → Geometry Reference Prototype

状态：隔离的 Reference Prototype。不是 SVM Core，不是公共 API，不是正式 Adapter，也未冻结任何接口。

基线：`0ac8b65eff684a494211ae2d0c7e0d19d87ff9aa`

本原型只回答一个问题：**一个显式选中的、无孔洞的单一二值 Mask 连通成分，能否确定性地转换成具有明确几何含义的 Polygon Set？** 它不创建 Entity、Operation、Proposal、Revision、Render Stack、Track 或 Temporal Identity，也不读写 Document。

---

## 1. 边界与复用

```text
binary Mask Artifact (0/255 PNG)
+ explicit component seed (optional)
+ caller-declared source metadata
        |
        v
prototype/mask_geometry
        |
        v
canonical polygon_set  (single polygon, no holes, pixel-square edges)
```

- 只新增 `prototype/mask_geometry/` 下的文件。
- 复用现有 [canonicalize_polygon_set](../../svm/backends/polygon_set.py) 作为 canonical Polygon Set 语义；不修改该实现。
- 不修改 `schema/`、`svm/`、`tests/`、B/C 接口。
- 使用 OpenCV（`analysis` optional dependency）解码 PNG 与做连通域标记；不新增依赖。
- 测试独立于主测试套件，不在 `tests/` 中注册。

---

## 2. 第一阶段：支持范围

| 条件 | 行为 |
| --- | --- |
| 输入 PNG | 8-bit、opaque、grayscale（color type 0）、非交错、无 `tRNS`；≤32 MiB、≤16 MP |
| 样本值 | 严格只允许 0 和 255；255 为前景 |
| 连通成分 | 8-connectivity 选择；选区必须同时是单一 4-connected 支持域 |
| 选择 | 无 seed 时要求整张 Mask 只有一个连通成分；有 seed 时必须落在前景像素上 |
| 孔洞 | 选中成分必须只有一个边界环，不允许孔洞 |
| 嵌套 | 若另一成分的 bbox 严格包含选区且该成分有孔，拒绝为 nested |
| 退化 | 选中成分至少 4 像素 |
| 边界 | 选区不得触图边（避免疑似裁剪） |
| 坐标 | 像素左上原点、x 右、y 下；每个前景像素是单位方格 `[x,x+1] × [y,y+1]` |
| 输出 | 一个 canonical `polygon_set`；单 polygon、无 holes；area == 选中像素数；bounds == 半开像素 bounds |

关键语义：**AABB 与 component digest 都不是 Geometry**。AABB 只作为 `selection.bounds` 记录；component digest 只作为来源/选择校验。几何由像素支持域的边界构造。

---

## 3. 第二阶段：负面情况

所有失败均抛出 `MaskGeometryError`，带有稳定 `code`。

| 负面情况 | 错误码 | Fixture / 测试 |
| --- | --- | --- |
| 空 Mask | `EMPTY_MASK` | `empty_mask` |
| 全前景 Mask | `FULL_FOREGROUND_MASK` | `full_foreground` |
| 多个连通成分且无显式 seed | `MULTIPLE_COMPONENTS` | `two_components_no_seed` |
| 孔洞 | `HOLE_NOT_SUPPORTED` | `hole_ring`、`nested_island_outer` |
| 嵌套岛 | `NESTED_COMPONENT` | `nested_island_inner` |
| 8 连通但非 4 连通（对角接触） | `NON_MANIFOLD_SUPPORT` | `diagonal_touch` |
| 退化（少于 4 像素） | `DEGENERATE_COMPONENT` | `single_pixel` |
| 触边/疑似裁剪 | `BORDER_TOUCHING_COMPONENT` | `border_touching` |
| 非法尺寸（0 或超 16 MP） | `INVALID_DIMENSIONS` / `MASK_TOO_LARGE` | 测试内构造 IHDR |
| 非法 PNG 格式（RGB/RGBA/16-bit/交错/透明） | `UNSUPPORTED_PNG_FORMAT` | RGB/RGBA/tRNS 测试 |
| 非二值样本 | `NON_BINARY_MASK` | 测试内构造 0/128/255 |
| 非法极性声明 | `INVALID_POLARITY` | `polarity="automatic"` |
| 非法 Mask 约定（0 前景） | `UNSUPPORTED_MASK_CONVENTION` | `binary-0-foreground@0.1` |
| 非法阈值 | `INVALID_THRESHOLD` | `threshold=256` |
| 非 PNG 媒体类型 | `UNSUPPORTED_MEDIA_TYPE` | `image/png+mask` |
| 来源 Artifact 不匹配 | `MASK_ARTIFACT_ID_MISMATCH` | 错误 artifact ID |
| 声明尺寸不匹配 | `DIMENSION_MISMATCH` | `expected_dimensions` |
| 声明 component digest 不匹配 | `COMPONENT_DIGEST_MISMATCH` | 全零 digest |
| 声明 Mask 像素摘要不匹配 | `MASK_PIXEL_DIGEST_MISMATCH` | 全零 digest |
| 无法判定是否被其他成分包围 | `ENCLOSING_COMPONENT_UNDECIDABLE` | 防御性路径 |
| 边界非流形 | `NON_MANIFOLD_BOUNDARY` | 防御性路径 |
| seed 越界/在背景上 | `SEED_OUT_OF_BOUNDS` / `SEED_NOT_FOREGROUND` | `seed_out_of_bounds`、`seed_on_background` |

保守选择（不是正式产品语义）：

- 1–3 像素成分拒绝；全前景拒绝；触边拒绝；嵌套拒绝；对角接触拒绝。
- 未决定的情况一律 fail closed，不生成替代几何或占位轮廓。

---

## 4. 第三阶段：来源追溯

结果记录以下内容：

| 分组 | 字段 |
| --- | --- |
| 实验 Profile | `profile_identity = svm-mask-geometry-prototype@0.1` |
| 算法 | `algorithm_identity = svm-mask-support-polygon@0.1-prototype` |
| 源 Mask Artifact | `artifact_id`、`content_hash`、`media_type`、`width`、`height`、`pixel_digest`、`mask_convention`、`foreground_pixels`、`component_count` |
| 帧来源 | `source_artifact_id`、`occurrence_id`、`tick`、`frame_index`（caller-declared） |
| 源分析 | `threshold`、`polarity`、`analysis_artifact_id`（caller-declared） |
| 选择 | `mode`、`component_seed`、`pixel_area`、半开 `bounds`、`component_digest` |
| 坐标约定 | `raster-pixel`、upper-left、x-right-y-down、`pixel-square-edges@0.1`、无 transform |
| 几何 | canonical `polygon_set` |
| 校验 | `polygon_count`、`hole_count`、`vertex_count`、`pixel_area`、`polygon_area`、`area_matches`、`bounds_match_pixel_bounds` |
| 摘要 | `geometry_digest`、`result_digest` |

身份规则：

1. `mask_artifact_id` 必须等于 `artifact:<sha256(mask_bytes)>`；不匹配立即拒绝。
2. `mask_pixel_digest` 只由宽、高和行优先 0/255 像素决定，与 PNG 编码无关。
3. `component_digest` 复用 spec/16 的 bbox-relative 像素集摘要语义（`svm-component-pixel-set-v0.1`），用于选择校验，不作为几何。
4. `geometry_digest` 覆盖 Profile、算法、坐标约定、Mask 像素摘要、component digest、像素面积和几何；因此同一像素集合的不同 PNG 编码得到相同 geometry digest。
5. `result_digest` 覆盖除 `digests` 外的完整结果，包含实际 Mask Artifact ID；因此不同 PNG 字节会得到不同 result digest。
6. `frame_source`、`threshold`、`polarity`、`analysis_artifact_id` 是调用方声明，原型不解析源图或分析 JSON；正式 Adapter 必须在接受边界重新解析和重算。
7. 不生成 Object ID、Temporal Identity 或任何跨帧身份。

`polarity` 仅记录源灰度分析方向（`dark`: `gray <= threshold`；`light`: `gray >= threshold`），不改变 Mask 的 0/255 字节解释。Mask 约定固定为 `binary-255-foreground@0.1`：255 是前景，0 是背景。

示例（`l_shape` fixture，本机运行；几何/像素摘要是编码无关的，result digest 依赖实际 PNG 字节）：

```json
{
  "selection": {
    "mode": "single-component",
    "component_seed": null,
    "pixel_area": 9,
    "bounds": [1, 1, 4, 5],
    "component_digest": "sha256:cfaa9ac88e4199e34b6f5d8343076589f4e06a14b7902c5e238bf4bdb8faa241",
    "component_count": 1
  },
  "checks": {
    "polygon_count": 1,
    "hole_count": 0,
    "vertex_count": 6,
    "pixel_area": 9,
    "polygon_area": 9.0,
    "area_matches": true,
    "bounds_match_pixel_bounds": true
  },
  "digests": {
    "geometry_digest": "sha256:3054c719d0fdfb65e5b61fe4939ef7979a02d8b453d9309e37cef8414cc3c7b5"
  }
}
```

---

## 5. 几何正确性对比

`verify_geometry_against_mask(request, result)` 独立重解 Mask、重选成分，并检查：

- polygon area == 选中像素数；
- polygon bounds == 半开像素 bounds；
- 每个选中像素中心 `(x+0.5, y+0.5)` 在 polygon 内；
- bbox 扩展窗口内每个背景像素中心在 polygon 外；
- 结果中的 Mask 像素摘要、component digest、selection 面积没有漂移。

测试另外用 Shapely（若安装）构造 `Polygon(exterior)`，验证 `is_valid`、面积和每个像素中心的 `covers` 结果。`l_shape` fixture 证明：

```text
pixel area        = 9
AABB area         = 12
polygon area      = 9
vertex count      = 6
```

因此输出不是 AABB，而是像素支持域的真实正交边界。

确定性证据：

- 同一 Mask 字节、同一配置运行两次：`result_digest` 与完整结果完全一致。
- 同一像素矩阵用 OpenCV 和 Pillow 两种 PNG 编码：`mask_pixel_digest`、geometry、`geometry_digest` 一致；`mask_artifact_id` 与 `result_digest` 不同（输入字节不同）。
- 两个位置不同但形状相同的 2x2 成分具有相同 `component_digest`，但 bounds、geometry 和 `geometry_digest` 不同；这直接证明 digest 不是几何身份。
- `component_digest` 与现有 `OpenCVAnalysisOptions(foreground="light")` 分析路径在相同 Mask 上逐字段一致（bounds、pixel area、digest）。
- `single_rect`、`l_shape`、`minimal_2x2_block` 的 canonical exterior ring 以 golden 方式固定，防止共享 canonicalizer 变化时静默漂移。
- 测试共计 28 项，全部通过。

---

## 6. 运行

从仓库根目录：

```powershell
.venv\Scripts\python.exe -m unittest discover -s prototype/mask_geometry/tests -p test_mask_geometry.py -v
```

依赖：

- 必需：`analysis` optional dependency（`opencv-python-headless`、NumPy）。
- 可选：Pillow 用于编码独立性与灰度 tRNS 测试；缺失时相应测试 skip。Shapely 用于第三方几何对比测试；缺失时 skip。

文件：

```text
prototype/mask_geometry/
├── README.md
├── mask_geometry.py          # 原型实现
├── fixtures.py               # 正负例 ASCII fixture + PNG 编码
└── tests/
    └── test_mask_geometry.py # 独立测试
```

## 后续实验

- A-009 全帧拓扑预览、粘连、裁剪与帧来源重验：[A-009.md](A-009.md)
- A-010 自然仿真实景、人工标注、多对象粘连、深嵌套、裁剪、候选重排、大图资源与多帧定位：[A-010.md](A-010.md)、[data/a010/README.md](data/a010/README.md)
- A-011 原生轮廓 vs Python 集合、512–4096 性能、真实照片接入规范：[A-011.md](A-011.md)、[data/a011/REAL_PHOTO_INTAKE.md](data/a011/REAL_PHOTO_INTAKE.md)
- A-012 非二值/退化/高噪声回归、峰值 RSS、真实照片 Manifest 校验与 internal-only 策略：[A-012.md](A-012.md)、[data/a012/INTERNAL_ONLY_POLICY.md](data/a012/INTERNAL_ONLY_POLICY.md)
- A-013 Manifest validator 路径安全加固与 internal-only 内联标注拒绝：[A-013.md](A-013.md)
- A-013.1 外部数据准入 fail-closed、VERIFIED/UNVERIFIED/BLOCKED、TOCTOU、跨平台路径与 REVIEW-003 复审补丁：[A-013.1.md](A-013.1.md)
- A-014 Mask→Geometry 几何完整性、生产者选择/回退与跨分辨率性能：[A-014.md](A-014.md)

---

## 7. 已知限制

1. **单一成分。** 多成分 Mask 必须提供显式 seed；没有 seed 直接拒绝。没有自动选择最大/最近成分。
2. **无孔洞、无嵌套岛。** 选中成分有孔即拒绝；被其他有孔成分包围的内岛也拒绝。
3. **触边拒绝。** 任何选中像素位于 `x=0`、`x=W-1`、`y=0` 或 `y=H-1` 都视为可能裁剪；全前景单独拒绝。
4. **最小面积 4 像素。** 1–3 像素成分拒绝；这是原型保守策略，不是正式产品阈值。
5. **8 连通选择、4 连通支持域。** 对角仅接触的成分在选择阶段是 8 连通，但支持域不是 4 连通，因此拒绝。
6. **像素边界约定固定。** 输出使用 `pixel-square-edges@0.1`；不提供 `pixel-center` 变体，也不做半像素偏移。
7. **没有 Document 坐标映射。** 不读取 canvas/viewBox，不生成 transform，不做 DPI 或 y 翻转。像素坐标直接作为几何坐标。
8. **没有简化。** 只通过共享 canonicalizer 去除共线/重复顶点；复杂轮廓可能产生很多顶点。
9. **没有对象级 Mask。** 输入是帧级 Mask + 显式选择；不产出对象 Mask Artifact。
10. **来源声明未验证。** `frame_source`、`threshold`、`polarity`、`analysis_artifact_id` 只是记录；原型不打开源 PNG 或 analysis JSON。
11. **没有 Artifact/Proposal/Revision 集成。** 不写 Artifact Store，不生成 Change，不创建 Revision。
12. **只支持 0/255。** 抗锯齿、软 alpha、中间灰度、渐变全部拒绝。
13. **OpenCV 解码。** 没有第二套 PNG 解码器；缺少 `analysis` extra 时明确失败。
14. **验证函数是测试规模。** `verify_geometry_against_mask` 对 bbox 内每个像素做点在多边形内测试；大图不适合直接全量调用。
15. **嵌套检查有额外成本。** 对 bbox 严格包含选区的其他成分会运行一次边界提取；病态多成分 Mask 可能变慢。
16. **`result_digest` 的自排除定义。** 它覆盖除 `digests` 字段外的完整结果；`geometry_digest` 才是编码无关摘要。

---

## 8. 是否具备进入正式 Adapter 设计的条件

**结论：可以作为正式 Adapter 设计的参考实现，但尚不具备冻结接口的条件。**

已经证明：

- 像素支持域 → canonical `polygon_set` 的确定性构造；
- 面积、半开 bounds、像素中心成员关系的独立校验；
- 空/全前景/多成分/孔洞/嵌套/退化/触边/非二值/来源不匹配的 fail-closed 边界；
- Profile、源 Mask、帧来源、阈值、极性、坐标约定、算法版本的记录格式；
- 编码无关的 pixel/geometry digest 与包含 Artifact ID 的 result digest。

尚需策划或规范决定：

1. 像素采样约定最终选 `pixel-edge` 还是 `pixel-center`，是否允许并存（DOC-003A D-A3）。
2. 孔洞/嵌套岛/断开轮廓是否进入正式支持范围（D-A4）。
3. 触边/裁剪成分是拒绝、标记 `clipped` 还是降级（D-A5）。
4. 多成分选择语义：显式 seed、analysis candidate ID，还是要求单成分（D-A1/A9）。
5. 对象级 Mask 是否纳入首期（D-A9）。
6. 像素 → Document 坐标映射记录位置（D-A6）。
7. 正式 Adapter 是否采用"证据 Artifact 先行、显式提升后进入 Document"的两阶段边界（D-A1）。
8. Artifact-bound Change、接受时重算、Render Stack 进入条件与主测试套件集成。

在这些决定之前，本原型不应被复制为正式 Operation、Schema 字段或公共 API。建议把它作为 DOC-003A 决策的参考实现，而不是接口冻结依据。

---

## 9. 严格禁止项核对

| 禁止项 | 本原型 |
| --- | --- |
| 修改 Document Schema | 未修改 |
| 新增 Core Operation | 未新增 |
| 修改公共 API | 未修改 |
| 自动创建 Entity | 未创建 |
| 自动提升 Layer Candidate | 未涉及 |
| 自动修改 Render Stack | 未涉及 |
| 将局部 Object ID 当成 Temporal Identity | 不生成 Object ID 或 Temporal Identity |
| 修改 B/C 接口 | 未修改 |

A-009 的扩展实验、复现命令、技术矩阵及待决语义见 [Mask Geometry 扩展验证](A-009.md)。
