"""原生 Chrome DevTools Protocol 客户端（websocket，无 Selenium）。

基于项目中已验证的 tmp/cdp.py 提炼：
- targets()/pick() 枚举页面
- CDP.call() 同步请求-响应
- CDP.js() 求值并返回 Python 值
"""
from __future__ import annotations

import base64
import json
import time
import urllib.request
from pathlib import Path
from typing import Any

import websocket


class CDPError(RuntimeError):
    pass


def targets(port: int = 9333) -> list[dict]:
    """列出 CDP 端口上的所有目标。"""
    url = f"http://127.0.0.1:{port}/json/list"
    try:
        with urllib.request.urlopen(url, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise CDPError(
            f"无法连接 CDP 端口 {port}：{exc}\n"
            f"请先运行 scripts/start_edge_debug.ps1 并确认 Edge 已开启远程调试。"
        ) from exc


def pick(port: int = 9333, match: str = "") -> dict:
    """按 URL 子串选择页面目标。"""
    pages = [t for t in targets(port) if t.get("type") == "page"]
    if not match:
        if not pages:
            raise CDPError("没有可用的页面目标")
        return pages[0]
    for t in pages:
        if match in (t.get("url") or ""):
            return t
    urls = "\n".join(f"  - {t.get('url')}" for t in pages)
    raise CDPError(f"没有匹配 {match!r} 的页面。当前页面：\n{urls}")


class CDP:
    """一条 websocket 连接上的同步 CDP 会话。"""

    def __init__(self, ws_url: str, timeout: float = 90.0):
        self.ws = websocket.create_connection(
            ws_url, timeout=timeout, suppress_origin=True
        )
        self._id = 0

    def call(self, method: str, **params: Any) -> dict:
        self._id += 1
        msg_id = self._id
        self.ws.send(json.dumps({"id": msg_id, "method": method, "params": params}))
        while True:
            raw = self.ws.recv()
            msg = json.loads(raw)
            if msg.get("id") != msg_id:
                continue
            if "error" in msg:
                raise CDPError(f"{method}: {msg['error']}")
            return msg.get("result", {})

    def js(self, expression: str) -> Any:
        """执行 JS 表达式，返回 JSON 化后的值。"""
        result = self.call(
            "Runtime.evaluate",
            expression=expression,
            returnByValue=True,
            awaitPromise=True,
        )
        obj = result.get("result", {})
        if obj.get("subtype") == "error":
            raise CDPError(f"JS error: {obj.get('description')}")
        return obj.get("value")

    def screenshot(self, path: str | Path) -> Path:
        data = self.call("Page.captureScreenshot", format="png")
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(data["data"]))
        return out

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass

    def __enter__(self) -> "CDP":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def wait_for_page(port: int, match: str, timeout: float = 30.0) -> dict:
    """等待某个页面出现（例如刚打开的 iWrite 任务页）。"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            return pick(port, match)
        except CDPError:
            time.sleep(1)
    raise CDPError(f"等待页面 {match!r} 超时（{timeout}s）")
