"""语音合成：Windows SAPI（默认）或 edge-tts。"""
from __future__ import annotations

import subprocess
import tempfile
import wave
from pathlib import Path

from .config import Config


def duration_seconds(wav_path: str | Path) -> float:
    with wave.open(str(wav_path), "rb") as w:
        return w.getnframes() / w.getframerate()


def synthesize_sapi(text: str, out_path: str | Path, voice: str, rate: int = 0) -> Path:
    """使用 Windows System.Speech 合成 WAV（无需联网）。"""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        text_file = tmp_dir / "text.txt"
        text_file.write_text(text, encoding="utf-8")
        script = tmp_dir / "tts.ps1"
        script.write_text(
            "\n".join(
                [
                    "param([string]$TextPath, [string]$Out, [string]$Voice, [int]$Rate)",
                    "Add-Type -AssemblyName System.Speech",
                    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
                    "try { $s.SelectVoice($Voice) } catch {}",
                    "$s.Rate = $Rate",
                    "$s.SetOutputToWaveFile($Out)",
                    "$text = Get-Content -Raw -Encoding UTF8 $TextPath",
                    "$s.Speak($text)",
                    "$s.Dispose()",
                ]
            ),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-TextPath",
                str(text_file),
                "-Out",
                str(out),
                "-Voice",
                voice,
                "-Rate",
                str(rate),
            ],
            check=True,
            capture_output=True,
        )
    return out


def synthesize_edge(text: str, out_path: str | Path, voice: str) -> Path:
    """使用 edge-tts 合成（需要 pip install edge-tts 与 ffmpeg 转 wav）。"""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    mp3 = out.with_suffix(".mp3")
    subprocess.run(
        ["edge-tts", "--voice", voice, "--text", text, "--write-media", str(mp3)],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(out)],
        check=True,
        capture_output=True,
    )
    return out


def synthesize(text: str, out_path: str | Path, config: Config) -> Path:
    engine = str(config.get("tts.engine", "sapi")).lower()
    if engine == "edge":
        return synthesize_edge(text, out_path, str(config.get("tts.edge_voice", "en-US-AriaNeural")))
    return synthesize_sapi(
        text,
        out_path,
        voice=str(config.get("tts.voice", "Microsoft Zira Desktop")),
        rate=int(config.get("tts.rate", 0)),
    )
