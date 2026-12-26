# 架构说明

## 1 总览

`unipus-ai-kit` 分为五层，自下而上：

| 层 | 模块 | 职责 |
|---|---|---|
| 传输层 | `cdp.py` | 原生 Chrome DevTools Protocol（WebSocket），枚举页面、执行 JS、截图、输入事件 |
| 页面层 | `browser.py` | `Page` 封装：导航/等待/文本点击/原生 setter 填表/文件上传/TTS 录音注入 |
| 平台层 | `u_campus/`、`iwrite/` | 两个平台的页面流程与业务语义 |
| 智能层 | `llm.py`、`prompts.py`、`tts.py` | AI 答题/写稿/作文、语音合成、ASR |
| 入口层 | `cli.py`、`run.py` | 命令行编排与人类可读输出 |

## 2 为什么用 CDP 而不是 Selenium

- U校园内容页是 React SPA，大量交互挂在原生事件上；Selenium 的 `element.click()` 经常被前端框架吞掉。
- CDP 可以精确派发 `Input.dispatchMouseEvent`（真实鼠标事件），并直接执行页面内 JS。
- 不依赖驱动版本，不受 Edge 自动更新影响。
- 需要 Selenium 的只有可选脚本 `scripts/login_unipus.py`（利用其已经成熟的表单填充），核心流程不依赖。

## 3 页面模型

```
Page.connect(port, match)
  ├─ cdp.targets() → 选 URL 含 match 的 tab
  ├─ CDP(ws_url)
  ├─ Page.enable / Runtime.enable / Network.enable / DOM.enable
  └─ Emulation.setFocusEmulationEnabled(true)   ← 关键：防止后台标签页节流
```

`Page` 的核心方法：

| 方法 | 说明 |
|---|---|
| `goto/reload/current_url` | 导航 |
| `wait_ready(min_chars)` | 等待 SPA 正文加载完成（排除「正在加载数据」） |
| `click_text(text)` | 找最内层可见元素 → 计算中心点 → 真实鼠标按下/抬起 |
| `fill_textarea(s)` | 原生 `HTMLTextAreaElement.prototype.value` setter + `input/change` 事件 |
| `fill_input(selector)` | `focus + click + Input.insertText` |
| `upload_file(selector, path)` | `DOM.setFileInputFiles` |
| `install_tts_stream(wav)` | 接管 `navigator.mediaDevices.getUserMedia`，把 WAV 作为麦克风流 |
| `play_audio_to_end` / `play_video_to_end` | 静音、跳末尾、播放到 `ended` |
| `dump_task_dom()` | 抓题干/选项/音频 URL |

## 4 U校园 solver 架构

`u_campus/solver.py` 使用注册表：

```python
@register("text-learn")
def solve_text_learn(ctx, leaf, opts): ...

REGISTRY = {"text-learn": ..., "short_answer": ..., ...}
```

`leaf.types` 来自 `leafmeta.json` 的 `base` 字段，可能是逗号分隔的多个类型；`solve_leaf()` 按顺序取第一个已注册的 handler。

每个 handler 的输入：

- `ctx.client`：`UCampusClient`（页面 + 导航 + 提交）
- `ctx.llm`：`LLMClient`（选择题/问答题生成）
- `ctx.config`：配置
- `ctx.progress`：进度 JSON
- `opts`：命令行传入的答案、脚本、PDF 等

每个 handler 的输出：`SolveResult(status=done/skipped/manual/failed, detail, screenshot)`。

## 5 iWrite 架构

```
IWriteClient.open_task(task_id, uid)
  → task_info()          读取题目/字数/截止
  → writer.generate_essay()
  → client.fill(title, body) → save() → submit()
  → client.read_report() → client.score()
  → score < target ? writer.revise_essay() → 下一轮
```

版本文件写入 `output/iwrite/<task_id>/vN.md`，包含正文、词数、机评分、评语全文，便于对比。

## 6 数据流

```
data/leafmeta.json ──> data/manifest.tsv ──> uc run
                                                │
data/progress.json <── SolveResult <────────────┘
output/screens/*.png    每题截图
output/iwrite/<task>/vN.md  每次作文版本
data/audio/<leaf>/      听力音频
output/tts/<leaf>_N.wav 口语 TTS
```

## 7 扩展点

- 新题型：在 `solver.py` 里加一个 `@register("new-type")` 函数即可。
- 新平台：复制 `u_campus/client.py` 的页面封装模式。
- 新 LLM：`llm.py` 兼容任何 OpenAI Chat Completions 端点（DeepSeek、Moonshot、Ollama 均可）。
- 新 TTS：`tts.py` 已内置 SAPI 与 edge-tts，可加 Azure/OpenAI TTS。
