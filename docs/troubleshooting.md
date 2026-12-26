# 排障手册

## 1 连不上 CDP

**症状**：`无法连接 CDP 端口 9333`。

处理：

1. 确认 Edge 由 `scripts/start_edge_debug.ps1` 启动（带 `--remote-debugging-port=9333`）。
2. 浏览器访问 `http://127.0.0.1:9333/json/list` 应返回 JSON。
3. 若已有 Edge 在跑但没开调试端口，先全部退出再启动脚本（同一 profile 不能双开）。

## 2 找不到页面

**症状**：`没有匹配 'ucontent.unipus.cn' 的页面`。

处理：

- 在调试 Edge 里打开对应平台页面；
- `python run.py doctor` 看当前所有 tab 的 URL；
- 注意 U校园有 `uai.unipus.cn`（作业）与 `ucontent.unipus.cn`（课程内容）两个域，按题目所在页面选择。

## 3 点击没反应

- 平台监听的是真实鼠标事件，`element.click()` 不触发。
- 本项目统一用 `Input.dispatchMouseEvent`；若仍无效，用 `uc dump` 检查元素是否在可视区域、是否被弹窗遮挡。
- 自评题：确认点击的是 `span[class*="option_item"]` 且文本完全等于目标值。

## 4 表单填了但页面没变化

- React 受控组件必须用原生 setter：
  `Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(el, text)`
- 再派发 `input` 与 `change` 事件。
- 如果还是空，改用 `Input.insertText`（先 focus + click）。

## 5 标签页后台不播放

`visibilityState=hidden` 会节流定时器。连接时已调用：

```python
Emulation.setFocusEmulationEnabled(enabled=True)
```

若仍不动，把该 tab 切到前台再跑。

## 6 「操作过于频繁」

- 平台风控。等待 2–5 分钟再试。
- 调大 `u_campus.rate_limit_seconds`（默认 8 秒），不要并发提交。
- 批量任务失败后不要立即重跑整批，先单题验证。

## 7 口语录音没有分数

- 检查 `install_tts_stream` 返回是否为 `ready`；
- 录音按钮要点两次（开始/停止），第二次在 `duration+1s` 后；
- 确认页面有 `准确度` 或 `得分` 文本再提交；
- 若 TTS 是中文语音读英文，换 `Microsoft Zira Desktop`（SAPI）或 edge-tts 的英文 voice。

## 8 iWrite 提交无反应

- 提交按钮选择器：`aria-label="提交"` 或 class 含 `submitBtn`；
- 点击后出现 `.ant-modal`，需要再点「确定/确认/OK」；
- 轮询「提交成功」最多 40 秒；
- 若页面提示「请先保存」，先点「保存」再提交。

## 9 iWrite 分数读不到

- `read_report()` 等待「机评/得分/评语/分」关键词；
- 报告可能在弹窗/新 tab，先截图 `output/screens/` 确认；
- 正则覆盖 `机评 XX`、`得分：XX`、`总分 XX`、`XX 分`；可在 `client.score()` 里加新模式。

## 10 LLM 报错

- `未设置 API Key`：在 `.env` 写 `LLM_API_KEY=...`；
- HTTP 429：降低并发/换模型；
- JSON 解析失败：`complete_json` 已容忍代码块，若仍失败，检查提示词是否被模型改写。

## 11 依赖缺失

| 功能 | 依赖 |
|---|---|
| 核心 | `websocket-client`, `PyYAML` |
| 登录解密 | `cryptography`, `selenium` |
| edge-tts | `edge-tts`, `ffmpeg` |
| 听力 ASR | `faster-whisper`, `numpy`, `ffmpeg` |

## 12 平台改版

1. `python run.py uc dump --leaf <id>` 抓当前 DOM；
2. 对照 `docs/task-types.md` 更新选择器；
3. 先 `--dry-run` 再单题跑，最后批量。
