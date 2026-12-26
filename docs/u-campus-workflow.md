# U校园 工作流

## 0 前置

1. `scripts/start_edge_debug.ps1` 启动专用 Edge（CDP 9333）。
2. 在该窗口登录 `https://uai.unipus.cn/`，进入课程 `某学期英语课程`。
3. 打开任意课程内容页，确认地址形如：
   `https://ucontent.unipus.cn/...?...#/course-v2:xxxx/courseware/<route>`
4. 从 URL 的 `#/` 后第一段复制 `course_key` 到 `config.yaml` 的 `u_campus.course_key`。

## 1 生成必修清单

课程树来源二选一：

### A. 已有 leafmeta.json（推荐）

`leafmeta.json` 是从课程页抓下来的叶子节点完整元数据，包含：

```json
{
  "id": "leaf-001",
  "unit": "Unit 1",
  "path": ["Making People's Life Better", "...", "Language Bank"],
  "name": "Language Bank",
  "base": "text-learn",
  "pass": 0,
  "route": ["node-001", "node-002", "node-003", "leaf-001"]
}
```

生成：

```bash
python run.py uc list --leafmeta data/leafmeta.json --out data/manifest.tsv
```

### B. 手工维护

按 `examples/manifest.example.tsv` 的列格式：`Unit / ID / Types / Name`。

## 2 单题执行

```bash
python run.py uc solve --leaf leaf-001
```

执行器按 `leaf.types[0]` 分派：

| base | 行为 |
|---|---|
| `text-learn` | 滚动所有可滚动容器 12 轮 |
| `rich-text-read` | 点击 `[class*="rich-text-read-control"]` 进入精读，再滚动 |
| `video-point-read` | `video.muted=true; currentTime=duration-1; play()` 等待 `ended` |
| `single-choice` | 抓题干/选项 → LLM → 点击 → 提交 |
| `short_answer` | 抓题面 → LLM 生成答案 → 填 textarea → 提交 |
| `basic-scoop-content` | 同上（可能含多个空） |
| `oral-sentence-scoop` | 逐句 TTS → 注入麦克风 → 录音 → 提交 |
| `oral-personal-state` | 单段 TTS 同上 |
| `evaluation` | 每个 `span.option_item` 里文本为「4」的项逐个真实点击，再提交 |
| `multiFileUpload` | 填 Step 文本 → `DOM.setFileInputFiles` 上传 PDF → 提交 |

## 3 按单元批量执行

```bash
python run.py uc run --unit "Unit X" --required-only
```

会跳过 `data/progress.json` 中已 pass 的 leaf；每个 leaf 之间默认间隔 8 秒（`u_campus.rate_limit_seconds`），避免「操作过于频繁」。

## 4 听力题（uai 作业）

若 leaf 属于 uai 作业页（不是 ucontent 课程页），先打开作业页，再：

```bash
python run.py uc dump --leaf <id>          # 抓题目/选项/音频地址
python run.py uc listening --leaf <id>     # 下载音频 → faster-whisper → LLM 选项
```

`uc listening` 需要 `faster-whisper` 与 `ffmpeg`。

## 5 进度核对

```bash
python run.py uc status --progress data/progress.json
```

或直接读 `data/progress.json`（历史实测快照）：62/62 必修全部 `pass=1`。

## 6 提交后的验证

- 页面出现「提交成功」/「已完成」；
- 进度 JSON 中该 leaf 的 `state.pass == 1`；
- 截图保存在 `output/screens/`。

## 7 实测经验（2026-12-10 / 12-17）

1. **限频**：连续提交会触发「操作过于频繁」，等数分钟再跑，不要重试风暴。
2. **后台节流**：Edge 标签页挂到后台后 `visibilityState=hidden`，播放器/定时器被节流 → 连接时先 `Emulation.setFocusEmulationEnabled(true)`。
3. **自评题**：必须真实鼠标事件；`element.click()` 不会触发评分 span 的状态更新。
4. **提交提示**：「还有 N 道题没有作答」说明还有未选项，需要补齐再提交。
5. **口语评分**：TTS 音频通过 `AudioContext.createMediaStreamDestination()` 注入，录音按钮点两次（开始/停止），等「准确度/得分」出现再提交。
