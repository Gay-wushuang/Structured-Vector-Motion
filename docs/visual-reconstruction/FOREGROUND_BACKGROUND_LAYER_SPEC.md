# DOC-04 · 前景、背景和图层

SVM-DOC-001 · 专题草案。前后景的语义由生产者 profile 或标注明确给出。阈值前景是二值判定，LayerD 的背景/提取顺序来自上游结果，POP 的覆盖关系定义在已接受的 Render Stack 上。可交换的 A 层候选仍待单独冻结。参见[跨域契约](../program/CROSS_DOMAIN_INTERFACE_CONTRACT.md)。

| 数据与来源 | 记录内容 | 接受后含义 |
| --- | --- | --- |
| LayerPeeler SVG | 内容寻址源、清单、逐层 SVG、上游提交、模型/权重摘要、seed、run identity、连续 back-to-front 顺序。SVG 通过固定版本归一化和严格输入限制。 | 生成普通 Entity、Operation、Style 和 Render Stack；同一层的多形状共享版本化 `source_layer`，保持回溯，不需语义父子。 |
| LayerD RGBA | 内容寻址源、独立运行/清单/消费者版本、RGBA8 非交错 filter-0 PNG、alpha bounds 和非透明像素计数、分析分类与 Extraction Order。当前 profile 固定关闭 OCR、使用 entropy labeler。 | 产生中性非渲染 Region；RGBA 仍属 Artifact。提取顺序以 `svm-order:layerd-extraction@0.1` 记录，文本/图片等类别保留在分析和 Proposal 注释。 |
| POP 覆盖 | 给定冻结 Golden P 场景和 256×256 画布，按像素中心计算矩形/椭圆 `full_mask` 和 `topmost_mask`。行程为 `[y,x_start,x_end_exclusive]`。 | 仅附加可追溯覆盖工件和正常/X-Ray SVG。每个被覆盖样本归因给指定 Render Stack 上覆盖它的最顶层图元；原半透明合成仍可能显示下层颜色。 |
| Structural Relations | `derived-from`、同分析的直接 `bounds-contains`；POP 覆盖使用独立工件和策略。 | 分别用于来源、框关系或几何覆盖的查询，语义 hierarchy、组成员、构造/呈现均由独立定义给出。 |
| Group Candidate | 对冻结 POP 证据和既有图元做成对推断。成员集合拥有稳定 candidate ID，证据和策略产生 inference ID；记录支持、冲突与 `SUPPORTED / UNCERTAIN / REJECTED`。 | 接受推断只附加证据。显式选择且重新验证未过期的 `SUPPORTED` 候选后，单独接受为无标签 GroupDefinition。成员、Render Stack 和样式保留，Group Transform 有独立语义。 |

LayerPeeler 与 LayerD 都在 SVM 外运行。消费方校验工件、运行身份和版本后通过已注册 Change 原子接受。[spec/19-layerpeeler-output-adapter.md](../../spec/19-layerpeeler-output-adapter.md) · [svm/adapters/layerpeeler_output.py](../../svm/adapters/layerpeeler_output.py) · [spec/20-layerd-output-adapter.md](../../spec/20-layerd-output-adapter.md) · [svm/adapters/layerd_output.py](../../svm/adapters/layerd_output.py)

POP 几何覆盖有明确的像素守恒关系：full count 等于 topmost count 加上已归因的覆盖像素。它回答当前 Draw Order 下哪个图元在该像素的几何最上层，无法单凭这一点给出实际可见贡献、真实遮挡者、深度或语义分组。[spec/27-pop-structure-reconciliation.md](../../spec/27-pop-structure-reconciliation.md) · [spec/28-conservative-group-candidates.md](../../spec/28-conservative-group-candidates.md) · [spec/29-explicit-group-promotion.md](../../spec/29-explicit-group-promotion.md) · [spec/30-group-transform.md](../../spec/30-group-transform.md)

验证入口及样例：[tests/test_layerpeeler_output_adapter.py](../../tests/test_layerpeeler_output_adapter.py) · [tests/test_layerd_output_adapter.py](../../tests/test_layerd_output_adapter.py) · [tests/test_pop_structure_adapter.py](../../tests/test_pop_structure_adapter.py) · [tests/test_pop_group_candidates.py](../../tests/test_pop_group_candidates.py) · [tests/test_pop_group_promotion.py](../../tests/test_pop_group_promotion.py) · [examples/derived/021-pop-structure/coverage-masks.json](../../examples/derived/021-pop-structure/coverage-masks.json)。
