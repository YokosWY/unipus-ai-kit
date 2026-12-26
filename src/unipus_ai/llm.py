"""OpenAI 兼容 Chat Completions 客户端（仅标准库）。"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from .config import Config


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, config: Config):
        self.base_url = str(config.get("llm.base_url", "https://api.openai.com/v1")).rstrip("/")
        self.model = str(config.get("llm.model", "gpt-4o-mini"))
        self.api_key_env = str(config.get("llm.api_key_env", "LLM_API_KEY"))
        self.api_key = os.environ.get(self.api_key_env, "")
        self.temperature = float(config.get("llm.temperature", 0.7))
        self.max_tokens = int(config.get("llm.max_tokens", 2048))
        self.timeout = float(config.get("llm.timeout_seconds", 120))
        self.max_retries = int(config.get("llm.max_retries", 2))

    def available(self) -> bool:
        return bool(self.api_key)

    def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        if not self.api_key:
            raise LLMError(
                f"未设置 API Key：请设置环境变量 {self.api_key_env}（可写入 .env）"
            )
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
        }
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions", data=data, headers=headers, method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                return body["choices"][0]["message"]["content"].strip()
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="ignore")[:500]
                last_error = LLMError(f"LLM HTTP {exc.code}: {detail}")
                if exc.code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(2 ** attempt)
                    continue
                break
            except Exception as exc:  # noqa: BLE001
                last_error = LLMError(f"LLM 请求失败：{exc}")
                if attempt < self.max_retries:
                    time.sleep(2 ** attempt)
                    continue
        raise last_error or LLMError("LLM 请求失败")

    def complete(self, system: str, user: str, **kwargs: Any) -> str:
        return self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            **kwargs,
        )

    def complete_json(self, system: str, user: str, **kwargs: Any) -> dict:
        """要求模型输出 JSON，容忍 ```json 代码块包裹。"""
        raw = self.complete(system, user, **kwargs)
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError(f"模型未返回合法 JSON：{raw[:400]}") from exc
