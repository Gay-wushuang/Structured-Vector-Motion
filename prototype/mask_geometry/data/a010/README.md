# A-010 人工标注数据说明

## 1. 数据来源

| 项目 | 内容 |
| --- | --- |
| 文件 | `annotations.json` |
| 图像尺寸 | 480 × 360 像素 |
| 来源类型 | `naturalistic-synthetic` |
| 来源说明 | 仓库和离线环境没有可用授权真实照片；本夹具用确定性程序生成带纹理的自然仿真实景，作为真实照片到位前的替换件 |
| 生成种子 | `20261203` |
| 阈值/极性 | `gray < 128`，`dark` |
| 标注方式 | 人工手写多边形、孔洞、图层与可见性；不是算法自动导出 |

本数据**不是真实照片**。它只用于验证 Mask→Geometry 在复杂自然图像结构上的行为；任何“真实照片”结论必须等待授权照片集和同 schema 的人工标注。

## 2. 标注 schema

```json
{
  "schema": "svm-a010-manual-annotations-0.1",
  "image": {"width": 480, "height": 360, "source_kind": "naturalistic-synthetic"},
  "objects": [
    {
      "id": "leaf-left",
      "layer": 3,
      "visibility": "occluded",
      "nested": false,
      "polygon": [[x, y], "..."],
      "holes": [[[x, y], "..."]],
      "draw_offset": [0, 0],
      "base_gray": 66,
      "note": "..."
    }
  ],
  "adhesion_groups": [["leaf-left", "leaf-right"]],
  "crop_windows": [{"id": "right-cut", "box": [0, 0, 450, 360]}],
  "frame_occurrences": [{"occurrence_id": "a010:occ:0", "tick": 0, "frame_index": 0}]
}
```

字段含义：

| 字段 | 含义 | 是否参与几何 |
| --- | --- | --- |
| `polygon` | 完整对象外轮廓（人工标注） | 仅作为测量真值；不用于补全可见几何 |
| `holes` | 完整对象孔洞 | 仅作为测量真值 |
| `layer` | 图层顺序；数字越大越靠前 | 否；不进入结果 |
| `visibility` | `full` / `occluded` / `cropped` | 仅用于分层统计 |
| `nested` | 是否位于另一个对象的孔洞内 | 仅用于分类 |
| `draw_offset` | 夹具生成时相对标注轮廓的偏移，用来模拟人工标注漂移 | 仅用于生成图像；不是产品规则 |
| `base_gray` | 夹具中该对象的灰度均值 | 仅用于生成图像 |
| `adhesion_groups` | 可见像素相互粘连的对象组 | 仅用于分类 |
| `crop_windows` | 裁剪窗口；坐标半开 `[x0,y0,x1,y1]` | 用于生成裁剪输入 |
| `frame_occurrences` | 同一源图的帧定位记录 | 仅作为测试夹具声明 |

## 3. 对象清单

| ID | 图层 | 可见性 | 角色 |
| --- | ---: | --- | --- |
| `leaf-alone` | 3 | full | 孤立、无孔、完整可见；用于正例几何 |
| `leaf-left` | 3 | occluded | 两个孔；被 `leaf-right` 部分遮挡；与右侧对象粘连 |
| `leaf-right` | 3 | full | 与 `leaf-left` 重叠，形成单一连通成分 |
| `leaf-top` | 2 | occluded | 位于 `leaf-left` 后方，可见比例约 78% |
| `leaf-cropped` | 2 | cropped | 完整轮廓越过右图边，可见比例约 55% |
| `island-a` | 4 | full | 位于 `leaf-left` 孔洞中的嵌套岛 |

## 4. 三个层级的区分

- **可见像素支持域**：二值 Mask 中实际为 255 的像素。这是原型唯一消费的几何输入。
- **完整对象轮廓**：`polygon`/`holes` 的人工标注；包含被遮挡或画幅外的部分。它只用于测量，不用于补全。
- **对象身份**：`id` 是标注侧身份，不进入几何结果；原型不生成 Object ID。
- **图层归属**：`layer` 是标注侧信息；二值 Mask 不包含图层，原型不推断前后关系。

## 5. 如何加入真实照片

1. 把授权照片放在本目录（例如 `source.png`），保持 8-bit 灰度或先按明确配置转换。
2. 在 `annotations.json` 的 `image` 中加入 `"source_kind": "real-photo"` 与 `"source_file": "source.png"`。
3. 在同一像素坐标系手工标注 `polygon`/`holes`/`visibility`/`layer`。
4. 若需要“最后一笔可见掩膜”真值，另提供逐对象可见 Mask；仅靠二值前景无法区分遮挡者与被遮挡者。
5. 当前 `experiments_a010.py` 的离线入口仍渲染 synthetic 场景；真实照片加载器是下一步工作，不在本任务中实现。

## 6. 限制

- 不自动补全遮挡区域。
- 不用 Geometry Digest 推断对象身份。
- 不把 `layer` 写入几何结果。
- 不创建 Entity、Document、Render Stack 或 B/C 接口变更。
- `draw_offset` 只模拟标注漂移，不代表真实人工标注误差分布。
