# data 目录说明

公开仓库不包含真实课程数据。运行时由你在本机生成：

| 文件/目录 | 说明 |
|---|---|
| `leafmeta.json` | 从课程页抓取的叶子节点元数据（unit/path/name/base/route） |
| `manifest.tsv` | 运行时清单：Unit / ID / Types / Name，供 `uc list` / `uc run` 读取 |
| `progress.json` | 进度记录：每个 leaf 的 `state.pass`、最近状态、详情 |
| `pages/` | 课程页面正文抓取（仅本地保存，不要提交） |
| `audio/` | 听力题音频（运行 `uc listening` 时生成） |

`.gitignore` 已忽略这些运行时文件。示例结构见 `examples/manifest.example.tsv`。
