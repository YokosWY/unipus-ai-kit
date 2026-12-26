"""听力题：音频直链下载 + faster-whisper 转写 + LLM 选项匹配。

依赖（可选）：faster-whisper、numpy、ffmpeg。
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.request
import wave
from pathlib import Path

from ..config import Config
from ..prompts import asr_answer_prompt, SYSTEM_TUTOR
from .client import UCampusClient
from .course import Leaf

DEFAULT_MODEL = "small.en"


def download_audios(urls: list[str], out_dir: str | Path) -> list[Path]:
    """下载音频到本地，文件名取自 URL 的 name 参数。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for i, url in enumerate(urls):
        name = f"audio_{i}.mp3"
        if "name=" in url:
            name = url.split("name=")[-1].split("&")[0].replace("%20", " ")
        path = (out / name)[:180]
        if not path.suffix.lower() in (".mp3", ".wav", ".m4a"):
            path = path.with_suffix(".mp3")
        try:
            urllib.request.urlretrieve(url.split("#")[0], path)
            saved.append(path)
        except Exception as exc:  # noqa: BLE001
            print(f"下载失败 {i}: {exc}")
    return saved


def transcribe(path: str | Path, model_size: str = DEFAULT_MODEL) -> str:
    """转写音频为带时间戳的文本。"""
    from faster_whisper import WhisperModel
    import numpy as np

    src = Path(path)
    wav = src.with_suffix(".16k.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ar", "16000", "-ac", "1", str(wav)],
        check=True,
        capture_output=True,
    )
    with wave.open(str(wav), "rb") as wf:
        data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype("float32") / 32768.0
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(data, language="en", vad_filter=True)
    return "\n".join(
        f"[{seg.start:6.2f}-{seg.end:6.2f}] {seg.text.strip()}" for seg in segments
    )


def solve_listening(
    client: UCampusClient,
    llm,
    config: Config,
    leaf: Leaf,
    model_size: str = DEFAULT_MODEL,
    answer_key: list[str] | None = None,
) -> dict:
    """完整流程：导航 → 抓题面/音频 → 下载 → 转写 → LLM 选项 → 点选 → 提交。"""
    if leaf.route:
        client.navigate_leaf(leaf)
    client.dismiss_modal()
    time.sleep(0.8)

    dom = client.page.dump_task_dom()
    questions = dom.get("questions", [])
    options = dom.get("options", [])
    audios = dom.get("audios", [])
    if not audios:
        return {"status": "manual", "reason": "页面没有音频", "questions": questions}

    out_dir = config.path("paths.data_dir", "data") / "audio" / leaf.id
    files = download_audios(audios, out_dir)
    if not files:
        return {"status": "manual", "reason": "音频下载失败"}

    # 选最大的音频文件（通常是完整音频）
    files.sort(key=lambda p: p.stat().st_size, reverse=True)
    transcript = transcribe(files[0], model_size=model_size)

    if answer_key:
        answers = answer_key
    else:
        data = llm.complete_json(
            SYSTEM_TUTOR,
            asr_answer_prompt(questions, options, transcript),
            temperature=0.2,
        )
        answers = [str(item.get("choice", "?")) for item in data.get("answers", [])]

    clicked = []
    for i, choice in enumerate(answers):
        idx = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".find(choice.upper()[:1])
        if 0 <= idx < len(options):
            clicked.append(client.click_option(idx))
        else:
            clicked.append(f"skip-{choice}")
        time.sleep(0.4)
    submitted = client.submit()
    time.sleep(3)
    return {
        "status": "done",
        "questions": questions,
        "answers": answers,
        "clicked": clicked,
        "submitted": submitted,
        "transcript": transcript,
    }
