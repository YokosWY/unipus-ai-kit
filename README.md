# unipus-ai-kit · U校园 × iWrite AI 自动化套件

把「U校园课程学习」与「iWrite 英语写作」两条链路的浏览器自动化、AI 生成、评分迭代整理成一个可复用项目。

> 可视化总览：[docs/overview.html](docs/overview.html)（含分节批注功能）

> 本项目的所有操作都在**本机浏览器页面**内完成：CDP 连接一个已登录的 Edge 实例，点击/填表/录音/上传均走真实页面事件，不调用平台服务端接口、不修改任何服务端数据。账号密码不进入代码与配置文件。

## 能力概览

| 平台 | 能力 | 状态 |
|---|---|---|
| U校园 ucontent | 课程树/必修清单抓取（manifest） | ✅ 实测 |
| U校园 ucontent | `text-learn` 滚动完成、`rich-text-read` 精读+音频、`video-point-read` 视频进度 | ✅ 实测 |
| U校园 ucontent | `single-choice` 单选（LLM 作答）、`short_answer` 简答、多 textarea | ✅ 实测 |
| U校园 ucontent | `oral-sentence-scoop` / `oral-personal-state` 口语（TTS 注入录音） | ✅ 实测 |
| U校园 ucontent | `evaluation` 自评（全选 4）、`multiFileUpload` PDF 演讲稿上传 | ✅ 实测 |
| U校园 uai | 听力题：音频直链下载 + faster-whisper 转写 + LLM 选项匹配 | ✅ 实测 |
| iWrite | 任务读取、标题/正文填写、保存、提交、弹窗确认 | ✅ 实测 |
| iWrite | AI 作文生成（平实/高阶两档）、机评读取、按反馈迭代刷分 | ✅ 实测（86 → 93） |
| 通用 | `doctor` 环境自检、逐步截图、dry-run、进度 JSON | ✅ |

## 架构

```
┌───────────────────────────── CLI (unipus_ai.cli) ─────────────────────────────┐
│  doctor │ uc list/solve/run/dump │ iwrite task/write/score                     │
└───────┬──────────────────────────────────────────────────────────┬────────────┘
        │                                                          │
┌───────▼──────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────▼─────────┐
│ u_campus.solver  │   │ iwrite.writer│   │ llm (OpenAI  │   │ tts (SAPI/     │
│ 题型注册表/执行器 │   │ 生成-评分-迭代│   │ 兼容 API)    │   │ edge-tts)      │
└───────┬──────────┘   └──────┬───────┘   └──────────────┘   └──────┬─────────┘
        │                     │                                     │
┌───────▼─────────────────────▼─────────────────────────────────────▼─────────┐
│ browser.Page：CDP 页面封装（导航/等待/点击/填表/截图/getUserMedia 注入）      │
├─────────────────────────────────────────────────────────────────────────────┤
│ cdp.CDP：原生 Chrome DevTools Protocol 客户端（websocket，无 Selenium）      │
└─────────────────────────────────────────────────────────────────────────────┘
                                   │
                      Edge --remote-debugging-port=9333
```

## 快速开始

### 1. 环境

- Windows 10/11，Python 3.10+
- Microsoft Edge（登录过 Unipus SSO）
- 依赖：

```bash
pip install -r requirements.txt
```

### 2. 启动可调试 Edge

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start_edge_debug.ps1
```

首次启动后在该窗口登录：

- U校园：`https://uai.unipus.cn/`
- iWrite：`https://iwrite.unipus.cn/`

登录态保存在专用 profile `D:\AI\edge-cdp\User Data`，后续无需重复登录。

### 3. 配置

```bash
copy config.example.yaml config.yaml
copy .env.example .env
# 编辑 .env 填 LLM_API_KEY（任何 OpenAI 兼容端点均可）
```

`config.yaml` 关键项：

```yaml
browser:
  cdp_port: 9333
llm:
  base_url: https://api.openai.com/v1
  model: gpt-4o-mini
u_campus:
  course_key: course-v2:YOUR_COURSE_KEY
  manifest: data/manifest.tsv
iwrite:
  uid: "YOUR_UID"
```

### 4. 自检

```bash
python run.py doctor
python -m unittest discover -s tests
```

输出 CDP 端口、页面目标、LLM 连通性、TTS 可用性，并跑 6 个纯逻辑单元测试。

## 两条主流程

### A. U校园：清单 → 逐题解决 → 进度核对

```bash
# 1) 由 leafmeta.json 生成必修清单（unit / id / 题型 / 名称）
python run.py uc list --leafmeta data/leafmeta.json --out data/manifest.tsv

# 2) 看清单
python run.py uc list --manifest data/manifest.tsv

# 3) 单题执行（按题型自动分派）
python run.py uc solve --leaf leaf-001

# 4) 按单元批量执行（只跑未完成且必修的）
python run.py uc run --unit "Unit X" --required-only

# 5) 导出进度报告
python run.py uc status --progress data/progress.json
```

题型与执行策略：

| 题型（`base` 字段） | 动作 |
|---|---|
| `text-learn` | 滚动到底触发完成 |
| `rich-text-read` | 进入精读模式 + 滚动；带音频时播放到结束 |
| `video-point-read` | 视频静音、跳到末尾、播放到 `ended` |
| `single-choice` | 抓题干/选项 → LLM 选择 → 真实鼠标点选 → 提交 |
| `short_answer` / `basic-scoop-content` | 抓题面 → LLM 生成 → 原生 setter 填 textarea → 提交 |
| `oral-sentence-scoop` | 逐句 LLM 写稿 → TTS 合成 → 接管 `getUserMedia` 注入 → 录音 → 提交 |
| `oral-personal-state` | 单段口语同上 |
| `evaluation` | 逐项点「4」→ 提交（真实鼠标事件） |
| `multiFileUpload` | 填 Step 文本 → `DOM.setFileInputFiles` 上传 PDF → 提交 |

### B. iWrite：题目 → AI 作文 → 提交 → 看分 → 迭代

```bash
# 1) 读取任务页（题目要求、字数、截止时间）
python run.py iwrite task --task-id TASK_ID

# 2) 生成并提交，自动按机评分迭代（默认最多 3 轮，目标 92）
python run.py iwrite write ^
  --task-id TASK_ID --uid YOUR_UID ^
  --topic "Continuing to Study or Going to Work" ^
  --words 150 --level advanced --attempts 3 --target 92

# 3) 只读当前分数与评语
python run.py iwrite score --task-id TASK_ID
```

迭代逻辑：

```
题目 → LLM 生成 V1（Point-by-Point 结构）→ 提交 → 读机评
     → score < target ? LLM 依据评语改写（保留高分表达，修语法/结构）→ V2 → ...
     → 达到 target 或轮次用尽，保留每次版本到 output/iwrite/<task>/vN.md
```

写作策略（内置提示词）：

- **平实版**：B1–B2 词表、短句为主，稳定 85 分档。
- **高阶版**：学术名词/高级动词/虚拟倒装/分词后置定语，实测 93 分（系统天花板约 94）。
- 硬约束：字数符合作业要求 ±5%、题目关键词全覆盖、三段式 Point-by-Point、不编造具体数据。

## 目录结构

```
unipus-ai-kit/
├── README.md
├── requirements.txt / pyproject.toml
├── config.example.yaml / .env.example
├── src/unipus_ai/
│   ├── cdp.py            # 原生 CDP 客户端
│   ├── browser.py        # 页面级封装（导航/点击/填表/截图/文件上传）
│   ├── config.py         # YAML + 环境变量配置
│   ├── llm.py            # OpenAI 兼容 Chat Completions 客户端
│   ├── prompts.py        # 所有 AI 提示词模板
│   ├── tts.py            # SAPI / edge-tts 语音合成
│   ├── u_campus/
│   │   ├── client.py     # U校园页面操作
│   │   ├── course.py     # manifest / leafmeta / 进度模型
│   │   ├── solver.py     # 题型注册表与执行器
│   │   └── listening.py  # 听力：音频下载 + ASR + LLM 选项匹配
│   ├── iwrite/
│   │   ├── client.py     # iWrite 页面操作与评分读取
│   │   └── writer.py     # 作文生成-提交-迭代
│   └── cli.py
├── scripts/
│   ├── start_edge_debug.ps1
│   ├── login_unipus.py   # 可选：从 Edge 配置解密并填登录表单（仅本机）
│   └── build_manifest.py
├── docs/
│   ├── architecture.md
│   ├── u-campus-workflow.md
│   ├── iwrite-workflow.md
│   ├── task-types.md
│   ├── troubleshooting.md
│   ├── security.md
│   ├── case-u-campus-62.md
│   ├── case-iwrite-93.md
│   └── overview.html      # 可视化总览（含分节批注）
├── tests/
│   └── test_core.py       # 纯逻辑单元测试
└── examples/
    ├── manifest.example.tsv
    └── essay-advanced-example.md
```

## 关键实现细节（踩过的坑）

1. **必须真实鼠标事件**：自评题、录音按钮、精读模式切换用 `Input.dispatchMouseEvent`，`element.click()` 不触发平台监听。
2. **textarea 用原生 setter**：React 受控组件直接改 `value` 不生效，必须 `Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(...)` 再派发 `input/change`。
3. **标签页后台会节流**：`visibilityState=hidden` 时倒计时/播放器不动，连接后先 `Emulation.setFocusEmulationEnabled(true)`。
4. **口语录音**：`navigator.mediaDevices.getUserMedia` 替换为 `AudioContext.createMediaStreamDestination()`，把 TTS 音频当麦克风输入；录音按钮点两次（开始/停止）。
5. **限频**：「操作过于频繁」时按 `u_campus.rate_limit_seconds` 退避，不要连续点击提交。
6. **iWrite 提交弹窗**：提交后出现 ant-modal 确认框，必须再点「确定」；随后轮询页面出现「提交成功」。

## 验证

```bash
python -m unittest discover -s tests      # 6 个纯逻辑测试：OK
python run.py uc status --progress data/progress.json   # 合计 62/62
python run.py uc solve --leaf leaf-001 --dry-run # 不触网 dry-run
```

## 实测记录

- U校园某英语演讲课程：**62/62 必修全部 pass=1**（2026-12-17，见 `docs/case-u-campus-62.md`）。
- iWrite B1U6 Writing 5：V1 平实版 **86** → V2 高阶版 **93**（2026-12-17，见 `docs/case-iwrite-93.md`）。

## 边界

- 仅操作本机浏览器中的**当前登录账号**；账号、密码、Cookie 不写入项目文件。
- 不修改平台服务端、不绕过付费/权限控制；所有提交动作等价于用户在页面上手动操作。
- 平台改版会导致选择器失效，需按 `docs/troubleshooting.md` 重新采样选择器。

## License

仅限个人学习与研究使用。使用者自行承担平台服务条款相关责任。
