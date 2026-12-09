# A-012 internal-only 数据与公开仓库策略

状态：A 域实验策略，未冻结。

## 1. 规则

| 授权 | 存储 | 公开 GitHub 仓库 | 说明 |
| --- | --- | --- | --- |
| `allowed` | `repo` | 允许 | 图像、派生 Mask、标注可入库；保留许可证与 SHA |
| `allowed` | `external` | 允许 | 仅提交 manifest/占位；记录外部根与 SHA |
| `internal-only` | `repo` | **禁止** | 不得提交图像/派生 Mask/可见 Mask/完整轮廓 |
| `internal-only` | `external` | 允许 | 公开仓库只能含 `external://` 引用，不得含可还原字节 |
| `denied` | 任意 | **禁止** | 不得使用或提交 |

## 2. 执行

- `manifest_validation.py --repo-visibility public` 对 `internal-only` + 仓库路径返回 `INTERNAL_ONLY_PUBLIC_REPO`。
- A-013：即使图像/Mask 全部是 `external://`，公开仓库 manifest 也不得内联 `complete_polygon`、`holes`、`layer`，否则返回 `INTERNAL_ONLY_INLINE_ANNOTATION`。0.1 没有外部标注引用，因此 internal-only 公开仓库是 fail-closed；0.2 提案见 [A-013.md](../A-013.md)。
- A-013：`external://` 路径 resolve 后必须仍在 `--external-root` 内；`../`、绝对路径、盘符/UNC 和符号链接/junction 逃逸均拒绝。
- `external://` 路径不解析为仓库文件；提供 `--external-root` 时才做字节校验。未提供外部根时返回 `EXTERNAL_ROOT_NOT_PROVIDED` warning；提供了但文件缺失时返回 `EXTERNAL_FILE_MISSING` error。
- `data/a012/external/` 的 `.gitignore` 阻止误提交；外部数据由内部存储/对象存储管理。
- 公开仓库可包含 schema、通用示例、负向测试夹具；这些夹具必须 `test_fixture: true` 且 `source_kind: "test-fixture"`，不得声称真实照片。
- 真实照片的 `visible_mask`、`complete_polygon`、`layer` 也可能泄露内容；internal-only 时它们与图像一起外部存储。

## 3. 提交前检查

```powershell
.venv\Scripts\python.exe prototype\mask_geometry\manifest_validation.py <manifest.json> `
  --mode admission --repo-visibility public
```

- 退出码 0 才表示 manifest 可进入对应模式。
- `internal-only` 数据不得通过降低 `repo-visibility` 或删除授权字段绕过；变更授权必须有新的书面证据。
- 本策略不创建正式 Schema；字段名需与 A-011 接入规范一致。
