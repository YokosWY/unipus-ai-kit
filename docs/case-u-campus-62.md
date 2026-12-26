# 案例：某英语课程 62/62 必修完成

- 时间：2026-12-17
- 平台：U校园 · 某学期英语课程 · 教程学习
- 结果：**62 / 62 必修全部通过（pass = 1）**
- 说明：真实课程数据（leafmeta、manifest、progress、页面正文）不随公开仓库发布

## 各单元

| 单元 | 通过/必修 |
|---|---|
| Unit 1 | 10/10 |
| Unit 2 | 10/10 |
| Unit 3 | 11/11 |
| Unit 4 | 10/10 |
| Unit 5 | 11/11 |
| Unit 6 | 10/10 |
| **合计** | **62/62** |

## 做了什么

- **口语题**：补全句子 + TTS 录音上传 + 提交，均拿到系统评分。
- **口头表达**：逐题录音并提交。
- **课堂任务**：short_answer / basic-scoop-content / multi textarea 按题面作答并提交。
- **Reading in detail**：切到精读模式并让音频播放到结束触发完成。
- **Language Bank**：滚动到底完成。
- **Public speaking skill**：把视频进度推到结尾播放结束。
- **Watch & check**：单选题作答提交。
- **Self-evaluation**：逐项选最高档后提交。
- **Making Your Voice Heard**：走完各 Step、上传 PDF 演讲稿并提交。

## 关键处理

- 内容页走真实页面流程：CDP 9333，点击/填表/文件上传。
- 中途遇到「操作过于频繁」限频 → 等数分钟后重试通过。
- 标签页被浏览器挂到后台导致 `visibilityState=hidden`、定时器被节流 → 用 `Emulation.setFocusEmulationEnabled` 恢复。
- 自评题的评分 span 需真实鼠标事件；提交后会弹「还有 N 道题没有作答」提示，需要先把未选中的项补齐。
