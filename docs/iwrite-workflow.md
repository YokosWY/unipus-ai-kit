# iWrite 工作流

## 0 前置

1. 打开 `https://iwrite.unipus.cn/` 并登录。
2. 从任务 URL 复制 `uid`（例如 `YOUR_UID`）到 `config.yaml` 的 `iwrite.uid`。
3. 任务 URL 形如：
   `https://iwrite.unipus.cn/student/daily/write?taskId=TASK_ID&uid=YOUR_UID`

## 1 读取任务

```bash
python run.py iwrite task --task-id TASK_ID
```

输出：题目正文、字数要求、截止时间、当前页面文本。

## 2 生成并提交

```bash
python run.py iwrite write --task-id TASK_ID --topic "Continuing to Study or Going to Work" --words 150 --level advanced --attempts 3 --target 92
```

流程：

1. `open_task()` 导航到写作页；
2. `generate_essay()` 调 LLM，输出 `TITLE/BODY`；
3. `fill()`：标题 input + 正文 textarea，`Input.insertText`，空值时回退原生 setter；
4. `save()` + `submit()`：点提交 → ant-modal 点「确定」→ 轮询「提交成功」；
5. `read_report()` 读取机评报告，`score()` 正则提取分数；
6. 未达 target 且还有轮次 → `revise_essay()` 依据评语改写 → 再提交。

## 3 只读分数

```bash
python run.py iwrite score --task-id TASK_ID
```

## 4 写作策略

### 平实版（`--level plain`）

- B1–B2 词表，短句为主；
- 三段式：引出话题 → 两个理由 → 结论；
- 目标 85 分档，稳定但天花板低。

### 高阶版（`--level advanced`）

实测可到 93（系统天花板约 94）。关键要素：

| 维度 | 做法 |
|---|---|
| 高阶名词 | dichotomy / sojourn / trajectory / pecuniary burden / remuneration / autonomy / acumen / crucible / deliberation |
| 高阶形容词 | consequential / exorbitant / gratifying / ensconced / indispensable / intrinsic / meticulous / pragmatic |
| 高级动词 | plunge into / confer / entail / grapple with / impart / accelerate / warrant |
| 复杂句型 | 虚拟倒装 `Were one to weigh…`；分词后置定语 `ensconced in…` / `thrust into…`；双重否定 `hardly negligible`；关系从句 `that no lecture theatre could impart` |
| 修辞 | 隐喻 ivory tower / the crucible of the marketplace |
| 结构 | Point-by-Point：P1 引出两难 + 三维度 → P2 段内逐点对比 → P3 不站队 + 判断标准 |

### 字数控制

- 题目要求 ±5% 内；
- 超字数时优先压缩重复的 `whereas`、冗长从句；
- 少用具体数字/研究，避免编造。

## 5 迭代原则

1. **不要每轮都换主题**：同一题目下做语言升级，评分更可比。
2. **保留版本**：`output/iwrite/<task_id>/vN.md` 记录每版正文和分数。
3. **分数不升反降**：回滚到上一版，只改评语明确指出的问题。
4. **接近天花板**（93+）：收益递减，建议停止。

## 6 实测记录（2026-12-17）

| 版本 | 风格 | 字数 | 机评 |
|---|---|---|---|
| V1 | 平实版（B1–B2） | 145 | 86 |
| V2 | 高阶词汇/复杂句型版 | 154 | **93** |

详情见仓库外 `u-campus/iwrite-TASK_ID.md`。
