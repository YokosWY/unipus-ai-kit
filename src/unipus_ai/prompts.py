"""所有 AI 提示词模板，避免散落在业务代码里。"""
from __future__ import annotations

SYSTEM_TUTOR = (
    "你是一名严谨的英语课程助教，熟悉中国高校英语教材（视听说、演讲教程、综合教程）。"
    "你只根据题目和给出的上下文作答，不编造事实；不确定时给出最可能的答案并说明依据。"
    "输出简洁、可直接填入答题框，不添加多余解释。"
)


def choice_prompt(question: str, options: list[str], context: str = "") -> str:
    opts = "\n".join(f"{chr(65 + i)}. {o}" for i, o in enumerate(options))
    return f"""请完成下面的单项选择题。

题目：
{question}

选项：
{opts}

参考上下文（听力转写/课文，可能不完整）：
{context[:4000]}

要求：
1. 根据上下文判断正确答案；
2. 只返回 JSON：{{"answer": "A", "reason": "一句话依据"}}；
3. answer 必须是单个大写字母，且是有效选项。"""


def short_answer_prompt(question: str, context: str = "", words: int = 60) -> str:
    return f"""请回答下面的英语课程问答题。

题目：
{question}

参考上下文：
{context[:4000]}

要求：
- 用英语作答，约 {words} 词，直接给结论 + 1-2 句支撑；
- 不重复题目，不使用 "As an AI" 之类措辞；
- 只输出答案正文。"""


def oral_script_prompt(task: str, context: str = "", words: int = 40, level: str = "natural") -> str:
    return f"""请为英语口语题写一段可直接朗读的稿子。

题目/场景：
{task}

参考内容：
{context[:3000]}

要求：
- 英语，约 {words} 词，口语自然、停顿合理；
- 发音友好：避免生僻缩写和绕口令式长句；
- 只输出朗读稿正文，不要标题和说明。"""


ESSAY_SYSTEM = (
    "You are an experienced IELTS/TOEFL writing instructor and a careful academic editor. "
    "You write exam-ready English essays that are coherent, grammatical, and appropriately advanced for the requested level."
)


def essay_prompt(
    topic: str,
    requirements: str = "",
    words: int = 150,
    level: str = "advanced",
    extra: str = "",
) -> str:
    if level == "advanced":
        style = (
            "Use sophisticated but correct vocabulary and varied syntax: one inverted conditional, "
            "participial phrases, a rhetorical contrast, and precise academic nouns/verbs. "
            "Every advanced word must fit naturally; do not sacrifice grammar for showiness."
        )
    else:
        style = (
            "Use clear B1-B2 vocabulary and mostly short sentences. Prioritize accuracy and readability."
        )
    return f"""Write an English essay for the following assignment.

Topic:
{topic}

Assignment requirements:
{requirements or "Write a short essay answering the topic."}

Length: about {words} words (within ±5%).

Style: {style}

Structure requirements:
- Title on the first line, then the essay body.
- Three paragraphs: introduction with a clear thesis; body developed point-by-point; conclusion that does not simply repeat the introduction.
- Do not invent statistics, names, or studies.
{extra}

Return exactly in this format:
TITLE: <title>
BODY:
<essay body>"""


def essay_revise_prompt(
    topic: str,
    essay: str,
    score: str,
    feedback: str,
    words: int = 150,
    level: str = "advanced",
) -> str:
    return f"""Revise the following English essay to improve its machine-graded score.

Topic:
{topic}

Current essay:
{essay}

Current machine score:
{score}

Machine feedback / report:
{feedback[:4000]}

Requirements:
- Keep the strengths that likely earned the current score.
- Fix grammar, collocation, and coherence problems mentioned in the feedback.
- Stay within {words} words (±5%) and keep the same topic and position.
- Level: {level}.
- Return exactly:
TITLE: <title>
BODY:
<revised essay body>"""


def asr_answer_prompt(questions: list[str], options: list[str], transcript: str) -> str:
    qs = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))
    opts = "\n".join(f"{chr(65 + i)}. {o}" for i, o in enumerate(options))
    return f"""下面是英语听力题的题目、选项和音频转写（可能有识别错误）。

题目：
{qs}

选项：
{opts}

音频转写：
{transcript[:6000]}

请根据转写内容作答。只返回 JSON：
{{"answers": [{{"question": 1, "choice": "B", "evidence": "转写中的对应句"}}]}}
若某题无法确定，choice 用 "?" 并在 evidence 说明原因。"""


def eval_comment_prompt() -> str:
    return "Self-evaluation: select the highest option for every item."
