"""iWrite 作文：AI 生成 → 提交 → 读分 → 按反馈迭代。"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..config import Config
from ..llm import LLMClient
from ..prompts import ESSAY_SYSTEM, essay_prompt, essay_revise_prompt
from .client import IWriteClient


@dataclass
class EssayRequest:
    topic: str
    requirements: str = ""
    words: int = 150
    level: str = "advanced"
    extra: str = ""


@dataclass
class Essay:
    title: str
    body: str
    version: int = 1
    score: int | None = None
    feedback: str = ""
    meta: dict = field(default_factory=dict)

    @property
    def word_count(self) -> int:
        return len(re.findall(r"[A-Za-z']+", self.body))

    def to_markdown(self) -> str:
        score = "待评" if self.score is None else str(self.score)
        return (
            f"# {self.title}\n\n"
            f"- 版本：V{self.version}\n- 词数：{self.word_count}\n- 机评：{score}\n\n"
            f"## 正文\n\n{self.body}\n\n## 评语/报告\n\n{self.feedback or '（无）'}\n"
        )


def _parse_essay(raw: str) -> tuple[str, str]:
    """解析 TITLE:/BODY: 格式；兼容模型只返回正文的情况。"""
    title = ""
    body = raw.strip()
    m = re.search(r"TITLE\s*[:：]\s*(.+)", raw, re.IGNORECASE)
    if m:
        title = m.group(1).strip().strip('"').strip("'")
    m = re.search(r"BODY\s*[:：]\s*([\s\S]+)", raw, re.IGNORECASE)
    if m:
        body = m.group(1).strip()
    else:
        # 第一行当作标题（如果看起来像标题）
        lines = [l.strip() for l in raw.strip().splitlines() if l.strip()]
        if lines and len(lines[0].split()) <= 12 and not lines[0].endswith("."):
            title = lines[0]
            body = "\n".join(lines[1:]).strip()
    return title or "Essay", body


def generate_essay(llm: LLMClient, request: EssayRequest) -> Essay:
    raw = llm.complete(
        ESSAY_SYSTEM,
        essay_prompt(
            request.topic,
            request.requirements,
            request.words,
            request.level,
            request.extra,
        ),
        temperature=0.7,
    )
    title, body = _parse_essay(raw)
    return Essay(title=title, body=body, version=1)


def revise_essay(
    llm: LLMClient,
    request: EssayRequest,
    essay: Essay,
    feedback: str,
) -> Essay:
    raw = llm.complete(
        ESSAY_SYSTEM,
        essay_revise_prompt(
            request.topic,
            essay.body,
            str(essay.score) if essay.score is not None else "unknown",
            feedback,
            request.words,
            request.level,
        ),
        temperature=0.6,
    )
    title, body = _parse_essay(raw)
    return Essay(title=title or essay.title, body=body, version=essay.version + 1)


def _version_dir(config: Config, task_id: str) -> Path:
    out = config.path("iwrite.output_dir", "output/iwrite") / str(task_id)
    out.mkdir(parents=True, exist_ok=True)
    return out


def write_and_submit(
    client: IWriteClient,
    llm: LLMClient,
    config: Config,
    task_id: str,
    request: EssayRequest,
    uid: str | None = None,
    attempts: int | None = None,
    target: int | None = None,
) -> dict:
    """完整闭环，返回每次版本与最终得分。"""
    attempts = attempts or int(config.get("iwrite.max_attempts", 3))
    target = target if target is not None else int(config.get("iwrite.target_score", 92))
    out_dir = _version_dir(config, task_id)

    client.open_task(task_id, uid)
    info = client.task_info()
    if not request.topic:
        request.topic = info.get("body", "")[:300]
    if not request.words and info.get("word_requirement"):
        request.words = int(info["word_requirement"])

    history: list[dict] = []
    essay: Essay | None = None
    for attempt in range(1, attempts + 1):
        if attempt == 1:
            essay = generate_essay(llm, request)
        else:
            assert essay is not None
            essay = revise_essay(llm, request, essay, essay.feedback)

        fill_state = client.fill(essay.title, essay.body)
        save_state = client.save()
        submit_state = client.submit()
        time.sleep(3)
        report = client.read_report()
        score = client.score(report)
        essay.score = score
        essay.feedback = report[-2000:]
        essay.meta = {
            "fill": fill_state,
            "save": save_state,
            "submit": submit_state,
            "task_info": {k: v for k, v in info.items() if k != "body"},
        }
        (out_dir / f"v{attempt}.md").write_text(essay.to_markdown(), encoding="utf-8")
        history.append(
            {
                "version": attempt,
                "words": essay.word_count,
                "score": score,
                "submitted": submit_state.get("success"),
            }
        )
        print(f"V{attempt}: {essay.word_count} words, score={score}, submitted={submit_state.get('success')}")

        if score is not None and score >= target:
            break
        if not submit_state.get("success"):
            # 提交失败时不继续迭代，避免在未提交稿上反复修改
            break

    summary = {
        "task_id": task_id,
        "topic": request.topic,
        "history": history,
        "final_score": history[-1]["score"] if history else None,
        "output_dir": str(out_dir),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
