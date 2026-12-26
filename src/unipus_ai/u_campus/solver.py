"""U校园题型 solver：注册表 + 各题型执行器。

题型取自 leafmeta.json 的 `base` 字段（可能是逗号分隔的多个）：
text-learn / rich-text-read / video-point-read / single-choice / short_answer /
basic-scoop-content / oral-sentence-scoop / oral-personal-state / evaluation /
multiFileUpload
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..config import Config
from ..llm import LLMClient
from ..prompts import (
    choice_prompt,
    oral_script_prompt,
    short_answer_prompt,
    SYSTEM_TUTOR,
)
from ..tts import duration_seconds, synthesize
from .client import UCampusClient
from .course import Leaf, Progress


@dataclass
class SolveContext:
    client: UCampusClient | None
    llm: LLMClient
    config: Config
    progress: Progress
    dry_run: bool = False


@dataclass
class SolveResult:
    leaf: Leaf
    status: str  # done | skipped | manual | failed
    detail: str = ""
    screenshot: str = ""


Handler = Callable[[SolveContext, Leaf, dict], SolveResult]

REGISTRY: dict[str, Handler] = {}

# 复合题型（如 text-learn,...,multiFileUpload）按“最具体动作”优先
TYPE_PRIORITY = [
    "multiFileUpload",
    "oral-sentence-scoop",
    "oral-personal-state",
    "evaluation",
    "single-choice",
    "short_answer",
    "basic-scoop-content",
    "rich-text-read",
    "video-point-read",
    "text-learn",
]


def register(*types: str):
    def decorator(func: Handler) -> Handler:
        for t in types:
            REGISTRY[t] = func
        return func

    return decorator


def _snap(ctx: SolveContext, leaf: Leaf, suffix: str = "") -> str:
    if not ctx.config.get("u_campus.screenshot", True):
        return ""
    try:
        path = ctx.client.screenshot(f"{leaf.unit.replace(' ', '')}_{leaf.id}{suffix}")
        return str(path)
    except Exception:  # noqa: BLE001
        return ""


def _finish(ctx: SolveContext, leaf: Leaf, status: str, detail: str, suffix: str = "") -> SolveResult:
    ctx.progress.mark(leaf, status, detail)
    return SolveResult(leaf=leaf, status=status, detail=detail, screenshot=_snap(ctx, leaf, suffix))


# ---------------- 观看/阅读类 ----------------

@register("text-learn")
def solve_text_learn(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.5)
    ctx.client.page.scroll_all()
    time.sleep(1.5)
    return _finish(ctx, leaf, "done", "scrolled text-learn")


@register("rich-text-read")
def solve_rich_text(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.5)
    rect = ctx.client.page.cdp.js("""(() => {
      const e = [...document.querySelectorAll('[class*="rich-text-read-control"]')]
        .find(x => x.getBoundingClientRect().width > 0);
      if (!e) return null;
      const b = e.getBoundingClientRect();
      return JSON.stringify({x: b.x + b.width/2, y: b.y + b.height/2, cls: (e.className || '').toString()});
    })()""")
    if rect:
        data = json.loads(rect)
        if "control-show" not in data.get("cls", ""):
            ctx.client.page.click_rect(data)
            time.sleep(1.5)
    ctx.client.page.scroll_all()
    if opts.get("with_audio"):
        ctx.client.page.play_audio_to_end()
    time.sleep(1.5)
    return _finish(ctx, leaf, "done", "rich-text-read")


@register("video-point-read")
def solve_video(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.8)
    result = ctx.client.page.play_video_to_end()
    return _finish(ctx, leaf, "done", result)


# ---------------- 自评 ----------------

@register("evaluation")
def solve_evaluation(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.6)
    count = ctx.client.click_eval_option("4")
    time.sleep(0.4)
    submitted = ctx.client.submit()
    time.sleep(2.5)
    detail = f"n={count}; submit={submitted}"
    body = ctx.client.page.body_text()
    if "没有作答" in body:
        detail += "; 提示仍有未作答项"
    return _finish(ctx, leaf, "done" if "没有作答" not in body else "manual", detail)


# ---------------- 选择/问答 ----------------

def _current_questions(ctx: SolveContext) -> tuple[list[str], list[str], str]:
    dom = ctx.client.page.dump_task_dom()
    return dom.get("questions", []), dom.get("options", []), dom.get("body", "")


@register("single-choice")
def solve_single_choice(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.6)
    questions, options, body = _current_questions(ctx)
    if not options:
        return _finish(ctx, leaf, "manual", "未发现选项，需人工检查页面")
    answer = opts.get("answer")
    reason = ""
    if not answer:
        question = opts.get("question") or (questions[0] if questions else body[:800])
        data = ctx.llm.complete_json(
            SYSTEM_TUTOR,
            choice_prompt(question, options, body),
            temperature=0.2,
        )
        answer = str(data.get("answer", "")).strip().upper()[:1]
        reason = str(data.get("reason", ""))
    idx = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".find(answer)
    if idx < 0 or idx >= len(options):
        return _finish(ctx, leaf, "manual", f"LLM 返回无效选项 {answer!r}，options={len(options)}")
    clicked = ctx.client.click_option(idx)
    time.sleep(0.5)
    submitted = ctx.client.submit()
    time.sleep(2.5)
    return _finish(ctx, leaf, "done", f"{answer} {clicked}; {submitted}; {reason}")


@register("short_answer", "basic-scoop-content")
def solve_short_answer(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.6)
    body = ctx.client.page.body_text()
    answer = opts.get("answer")
    if not answer:
        answer = ctx.llm.complete(
            SYSTEM_TUTOR,
            short_answer_prompt(opts.get("question", body[:1500]), body, words=int(opts.get("words", 60))),
            temperature=0.5,
        )
    filled = ctx.client.fill_textarea(answer)
    time.sleep(0.4)
    submitted = ctx.client.submit()
    time.sleep(2.5)
    return _finish(ctx, leaf, "done", f"{filled}; {submitted}")


def solve_basic_then_oral(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    """复合题：先填 basic-scoop-content 的 input，再进入下一题做 oral-personal-state。"""
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.6)
    body = ctx.client.page.body_text()
    answers = opts.get("answers")
    if not answers:
        prompt = (
            "根据下面的课程页面内容，回答页面中的填空/问答题。"
            "返回 JSON：{\"answers\": [\"答案1\", \"答案2\"]}，按页面顺序。\n\n" + body[:3000]
        )
        data = ctx.llm.complete_json(SYSTEM_TUTOR, prompt, temperature=0.5)
        answers = data.get("answers", [])
    filled = "0"
    if answers:
        filled = ctx.client.page.eval_json("""(() => {
          const vals = %s;
          const inputs = [...document.querySelectorAll('input')].filter(e => e.getBoundingClientRect().width > 50 && e.getBoundingClientRect().height > 5);
          if (inputs.length < vals.length) return 'only ' + inputs.length + ' inputs';
          const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          for (let i = 0; i < vals.length; i++) {
            setter.call(inputs[i], vals[i]);
            inputs[i].dispatchEvent(new Event('input', {bubbles: true}));
            inputs[i].dispatchEvent(new Event('change', {bubbles: true}));
          }
          return 'filled ' + vals.length;
        })()""" % json.dumps([str(a) for a in answers]))
    time.sleep(0.4)
    ctx.client.click_text("下一题")
    time.sleep(2.0)
    script = opts.get("script") or ctx.llm.complete(
        SYSTEM_TUTOR,
        oral_script_prompt(opts.get("question", body[-1200:]), body, words=int(opts.get("words", 60))),
        temperature=0.4,
    )
    wav = ctx.config.path("paths.output_dir", "output") / "tts" / f"{leaf.id}_composite.wav"
    synthesize(script, wav, ctx.config)
    result = _record_once(ctx, wav, 0)
    time.sleep(0.5)
    submitted = ctx.client.submit()
    time.sleep(3)
    return _finish(ctx, leaf, "done", f"{filled}; {result}; {submitted}")


@register("multi-textarea")
def solve_multi_textarea(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.6)
    body = ctx.client.page.body_text()
    answers = opts.get("answers")
    if not answers:
        prompt = (
            "根据下面的课程页面内容，回答页面中的全部问答题。"
            "返回 JSON：{\"answers\": [\"第一题答案\", \"第二题答案\"]}，顺序与页面题目一致。\n\n"
            + body[:4000]
        )
        data = ctx.llm.complete_json(SYSTEM_TUTOR, prompt, temperature=0.5)
        answers = data.get("answers", [])
    filled = ctx.client.fill_textareas([str(a) for a in answers])
    time.sleep(0.4)
    submitted = ctx.client.submit()
    time.sleep(2.5)
    return _finish(ctx, leaf, "done", f"{filled}; {submitted}")


# ---------------- 口语 ----------------

def _record_once(ctx: SolveContext, wav_path: Path, index: int = 0) -> str:
    duration = ctx.client.page.install_tts_stream(wav_path)
    time.sleep(0.3)
    if not ctx.client.page.click_record(index):
        return f"record button not found (index={index})"
    time.sleep(duration + 1.0)
    ctx.client.page.click_record(index)
    for _ in range(30):
        time.sleep(1.0)
        body = ctx.client.page.body_text()
        if "准确度" in body or "得分" in body:
            return "scored"
    return "no-score-yet"


@register("oral-sentence-scoop")
def solve_oral_scoop(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.6)
    body = ctx.client.page.body_text()
    count = ctx.client.count_records()
    scripts = opts.get("scripts")
    if not scripts:
        sentences = [s.strip() for s in re.split(r"[\n。.!?]", body) if 8 <= len(s.strip()) <= 160][:count]
        scripts = []
        for i, sentence in enumerate(sentences[:count]):
            scripts.append(
                ctx.llm.complete(
                    SYSTEM_TUTOR,
                    oral_script_prompt(
                        f"朗读第 {i + 1} 句（原句：{sentence}）", body, words=max(8, len(sentence.split()))
                    ),
                    temperature=0.4,
                )
            )
    if not scripts:
        return _finish(ctx, leaf, "manual", "未能生成口语稿")
    out_dir = ctx.config.path("paths.output_dir", "output") / "tts"
    details = []
    for i, script in enumerate(scripts[:count]):
        wav = out_dir / f"{leaf.id}_{i}.wav"
        synthesize(script, wav, ctx.config)
        details.append(f"{i}:{_record_once(ctx, wav, i)}")
    time.sleep(1.5)
    submitted = ctx.client.submit()
    time.sleep(3)
    return _finish(ctx, leaf, "done", "; ".join(details) + f"; {submitted}")


@register("oral-personal-state")
def solve_oral_personal(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.6)
    body = ctx.client.page.body_text()
    script = opts.get("script") or ctx.llm.complete(
        SYSTEM_TUTOR,
        oral_script_prompt(opts.get("question", body[:1200]), body, words=int(opts.get("words", 50))),
        temperature=0.4,
    )
    wav = ctx.config.path("paths.output_dir", "output") / "tts" / f"{leaf.id}.wav"
    synthesize(script, wav, ctx.config)
    result = _record_once(ctx, wav, 0)
    time.sleep(0.5)
    submitted = ctx.client.submit()
    time.sleep(3)
    return _finish(ctx, leaf, "done", f"{result}; {submitted}")


# ---------------- 上传 ----------------

@register("multiFileUpload")
def solve_upload_pdf(ctx: SolveContext, leaf: Leaf, opts: dict) -> SolveResult:
    if ctx.dry_run:
        return SolveResult(leaf, "skipped", "dry-run")
    pdf = opts.get("pdf")
    if not pdf:
        return _finish(ctx, leaf, "manual", "缺少 --pdf 参数（演讲稿 PDF 路径）")
    ctx.client.navigate_leaf(leaf)
    ctx.client.dismiss_modal()
    time.sleep(0.8)
    step_texts = opts.get("step_texts") or []
    if step_texts:
        ctx.client.fill_textareas([str(t) for t in step_texts])
        time.sleep(0.4)
    uploaded = ctx.client.page.upload_file("input[type=file]", pdf)
    time.sleep(1.0)
    submitted = ctx.client.submit()
    time.sleep(3)
    return _finish(ctx, leaf, "done", f"{uploaded}; {submitted}")


# ---------------- 调度 ----------------

def solve_leaf(ctx: SolveContext, leaf: Leaf, opts: dict | None = None) -> SolveResult:
    opts = opts or {}
    if "basic-scoop-content" in leaf.types and "oral-personal-state" in leaf.types and not opts.get("task_type"):
        try:
            return solve_basic_then_oral(ctx, leaf, opts)
        except Exception as exc:  # noqa: BLE001
            ctx.progress.mark(leaf, "failed", str(exc))
            return SolveResult(leaf=leaf, status="failed", detail=str(exc), screenshot=_snap(ctx, leaf, "_fail"))
    forced = opts.get("task_type")
    candidates = [forced] if forced else [t for t in TYPE_PRIORITY if t in leaf.types]
    candidates += [t for t in leaf.types if t not in candidates]
    for task_type in candidates:
        handler = REGISTRY.get(task_type)
        if handler:
            try:
                return handler(ctx, leaf, opts)
            except Exception as exc:  # noqa: BLE001
                ctx.progress.mark(leaf, "failed", str(exc))
                return SolveResult(leaf=leaf, status="failed", detail=str(exc), screenshot=_snap(ctx, leaf, "_fail"))
    return SolveResult(leaf=leaf, status="manual", detail=f"未注册题型：{leaf.types}")


def run_leaves(ctx: SolveContext, leaves: list[Leaf], required_only: bool = True) -> list[SolveResult]:
    results: list[SolveResult] = []
    rate = float(ctx.config.get("u_campus.rate_limit_seconds", 8))
    for leaf in leaves:
        if required_only and ctx.progress.is_done(leaf):
            results.append(SolveResult(leaf=leaf, status="skipped", detail="already done"))
            continue
        result = solve_leaf(ctx, leaf)
        ctx.progress.mark(leaf, result.status, result.detail)
        results.append(result)
        print(f"[{result.status}] {leaf.unit} / {leaf.name} ({leaf.primary_type}) {result.detail}")
        time.sleep(rate)
    return results
