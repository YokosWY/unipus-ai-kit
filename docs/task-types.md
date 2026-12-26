# 题型参考（U校园）

本文件记录每个题型在页面上的识别特征与执行动作，便于平台改版后快速修复。

## text-learn（Language Bank 等）

- 特征：正文 + 「Language Bank」标题，无题目控件。
- 动作：滚动所有 `overflow-y:auto/scroll` 容器，直到 `scrollTop >= scrollHeight`。
- 完成判定：页面出现「已完成」或进度 JSON `pass=1`。

## rich-text-read（Reading in detail）

- 特征：`[class*="rich-text-read-control"]` 控件。
- 动作：
  1. 若控件 class 不含 `control-show`，真实鼠标点击进入精读；
  2. 滚动；
  3. 若页面有 `<audio>`，静音并播放到 `ended`。

## video-point-read（Public speaking skill）

- 特征：`<video>`。
- 动作：`v.muted=true; v.currentTime=v.duration-1; v.play()`，轮询 `v.ended`。

## single-choice（Watch & check）

- 特征：`.option` 元素（排除 class 含 `wrap` 的容器），通常 4 个。
- 动作：
  1. `dump_task_dom()` 抓 question/options；
  2. LLM 返回 `{"answer":"A"}`；
  3. 点击对应 `.option`；
  4. 点「提 交」。

## short_answer / basic-scoop-content

- 特征：一个或多个 `<textarea>`。
- 动作：
  1. 抓 `document.body.innerText`；
  2. LLM 生成答案（可指定词数）；
  3. 原生 setter 填入；
  4. 点「提 交」。

## oral-sentence-scoop（口语跟读）

- 特征：多个 `[class*="record-icon"]` 按钮。
- 动作：
  1. 按句子生成朗读稿 → SAPI 合成 WAV；
  2. `install_tts_stream(wav)` 接管 `getUserMedia`；
  3. 点第 i 个录音按钮 → 等 `duration+1s` → 再点一次停止；
  4. 等「准确度/得分」出现；
  5. 全部句子录完点「提 交」。

## oral-personal-state（口头表达）

- 特征：单个 `[class*="record-icon"]`。
- 动作：同 oral-sentence-scoop，单段。

## evaluation（Self-evaluation）

- 特征：多个 `span[class*="option_item"]`，文本为 1–5。
- 动作：对每个 item 点击文本为「4」的 span（真实鼠标），再点「提 交」。
- 坑：如果提交提示「还有 N 道题没有作答」，说明还有 item 未选中，需要补点。

## multiFileUpload（Making Your Voice Heard）

- 特征：多个 Step + `input[type=file]`。
- 动作：
  1. 如有 textarea 先填 Step 文本；
  2. `DOM.setFileInputFiles` 上传 PDF 演讲稿；
  3. 点「提 交」。

## 听力题（uai 作业）

- 特征：`<audio>` + `.option` + 题干容器 `[class*="question-common-abs-reply"]`。
- 动作：
  1. `dump_task_dom()`；
  2. 下载最大的音频（通常完整版）；
  3. `ffmpeg` 转 16k mono → faster-whisper `small.en` 转写；
  4. LLM 按转写匹配选项；
  5. 逐题点击 → 提交。

## 复合题型

`leafmeta.base` 常见多个类型用逗号连接：

- `text-learn,text-learn,...,multiFileUpload`（Making Your Voice Heard）：按最具体动作优先，实际执行 `multiFileUpload`。
- `basic-scoop-content,oral-personal-state`（Task 2）：执行「先填 input → 下一题 → 录音」的复合流程。
- 其他组合可用 `uc solve --type <题型>` 强制指定。

## 选择器维护提示

- 平台常用 class 前缀：`question-common-abs-`、`rich-text-read-control`、`option_item`、`record-icon`。
- 改版后先用 `uc dump` 看页面结构，再改 `solver.py` 中对应的选择器。
- 所有交互优先真实鼠标事件；如果发现点击无效，先在页面控制台验证事件绑定。
