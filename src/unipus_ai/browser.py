"""页面级封装：导航、等待、点击、填表、截图、文件上传、TTS 录音注入。"""
from __future__ import annotations

import base64
import json
import time
import wave
from pathlib import Path
from typing import Any

from .cdp import CDP, CDPError, pick


class Page:
    """一个已连接的浏览器页面。"""

    def __init__(self, cdp: CDP, url: str = ""):
        self.cdp = cdp
        self.url = url

    # ---------- 连接 ----------
    @classmethod
    def connect(cls, port: int = 9333, match: str = "", timeout: float = 15.0) -> "Page":
        end = time.time() + timeout
        last: Exception | None = None
        while time.time() < end:
            try:
                target = pick(port, match)
                cdp = CDP(target["webSocketDebuggerUrl"])
                page = cls(cdp, target.get("url", ""))
                page.enable()
                return page
            except Exception as exc:  # noqa: BLE001
                last = exc
                time.sleep(0.8)
        raise CDPError(f"连接页面失败（match={match!r}）：{last}")

    def enable(self) -> None:
        for method in ("Page.enable", "Runtime.enable", "Network.enable", "DOM.enable"):
            try:
                self.cdp.call(method)
            except CDPError:
                pass
        # 后台标签页会节流定时器/播放器，必须开启焦点仿真
        try:
            self.cdp.call("Emulation.setFocusEmulationEnabled", enabled=True)
        except CDPError:
            pass

    def close(self) -> None:
        self.cdp.close()

    # ---------- 导航 ----------
    def goto(self, url: str, wait: float = 2.0) -> None:
        self.cdp.call("Page.navigate", url=url)
        time.sleep(wait)

    def reload(self, wait: float = 2.0) -> None:
        self.cdp.call("Page.reload")
        time.sleep(wait)

    def current_url(self) -> str:
        return self.cdp.js("location.href") or ""

    def body_text(self) -> str:
        return self.cdp.js("document.body ? document.body.innerText : ''") or ""

    def wait_text(self, keyword: str, timeout: float = 30.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if keyword in self.body_text():
                return True
            time.sleep(1)
        return False

    def wait_ready(self, min_chars: int = 4500, timeout: float = 45.0) -> str:
        """等待 SPA 加载完成：正文足够长且不含加载提示。"""
        end = time.time() + timeout
        text = ""
        while time.time() < end:
            text = self.body_text()
            if len(text) >= min_chars and "正在加载数据" not in text:
                return text
            time.sleep(1)
        return text

    # ---------- 查询/点击 ----------
    def query_rect(self, selector: str, index: int = 0, visible_only: bool = True) -> dict | None:
        expr = """(() => {
          const sel = %s, idx = %d, vis = %s;
          let els = [...document.querySelectorAll(sel)];
          if (vis) els = els.filter(e => e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0);
          const el = els[idx];
          if (!el) return null;
          el.scrollIntoView({block:'center', inline:'center'});
          const r = el.getBoundingClientRect();
          return {x: r.x + r.width/2, y: r.y + r.height/2, w: Math.round(r.width), h: Math.round(r.height), tag: el.tagName};
        })()""" % (json.dumps(selector), index, "true" if visible_only else "false")
        return self.cdp.js(expr)

    def click_rect(self, rect: dict) -> None:
        """用真实鼠标事件点击矩形中心。"""
        for event in ("mousePressed", "mouseReleased"):
            self.cdp.call(
                "Input.dispatchMouseEvent",
                type=event,
                x=rect["x"],
                y=rect["y"],
                button="left",
                clickCount=1,
            )
        time.sleep(0.3)

    def click_text(self, text: str, index: int = 0, exact: bool = True) -> str:
        """按文本找最内层可点击元素并真实点击。"""
        expr = """(() => {
          const want = %s, idx = %d, exact = %s;
          const norm = s => (s||'').replace(/\\s+/g, '');
          const target = norm(want);
          let els = [...document.querySelectorAll('button, a, [role=button], div, span, li')]
            .filter(e => {
              const t = norm(e.innerText || e.textContent || '');
              const hit = exact ? t === target : t.includes(target);
              return hit && e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0;
            });
          els.sort((a,b) => {
            const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
            return ra.width*ra.height - rb.width*rb.height;
          });
          const el = els[idx];
          if (!el) return 'not-found(' + els.length + ')';
          el.scrollIntoView({block:'center'});
          const r = el.getBoundingClientRect();
          return JSON.stringify({x: r.x + r.width/2, y: r.y + r.height/2, tag: el.tagName});
        })()""" % (json.dumps(text), index, "true" if exact else "false")
        result = self.cdp.js(expr)
        if isinstance(result, str) and result.startswith("{"):
            self.click_rect(json.loads(result))
            return "clicked"
        return str(result)

    def click_selector(self, selector: str, index: int = 0) -> bool:
        rect = self.query_rect(selector, index)
        if not rect:
            return False
        self.click_rect(rect)
        return True

    def click_record(self, index: int = 0) -> bool:
        return self.click_selector('[class*="record-icon"]', index)

    # ---------- 填表 ----------
    def fill_textarea(self, text: str, index: int = 0) -> str:
        expr = """(() => {
          const idx = %d, val = %s;
          const tas = [...document.querySelectorAll('textarea')]
            .filter(e => e.getBoundingClientRect().width > 0);
          const ta = tas[idx];
          if (!ta) return 'no textarea (' + tas.length + ')';
          const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
          setter.call(ta, val);
          ta.dispatchEvent(new Event('input', {bubbles: true}));
          ta.dispatchEvent(new Event('change', {bubbles: true}));
          return 'filled ' + ta.value.length;
        })()""" % (index, json.dumps(text))
        return str(self.cdp.js(expr))

    def fill_textareas(self, texts: list[str]) -> str:
        expr = """(() => {
          const vals = %s;
          const tas = [...document.querySelectorAll('textarea')]
            .filter(e => e.getBoundingClientRect().width > 30);
          if (tas.length < vals.length) return 'only ' + tas.length + ' textareas';
          const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
          for (let i = 0; i < vals.length; i++) {
            setter.call(tas[i], vals[i]);
            tas[i].dispatchEvent(new Event('input', {bubbles: true}));
            tas[i].dispatchEvent(new Event('change', {bubbles: true}));
          }
          return 'filled ' + vals.length + '/' + tas.length;
        })()""" % json.dumps(texts)
        return str(self.cdp.js(expr))

    def fill_input(self, selector: str, text: str, index: int = 0) -> str:
        """input 用原生 setter + Input.insertText 双保险。"""
        expr = """(() => {
          const sel = %s, idx = %d;
          const els = [...document.querySelectorAll(sel)].filter(e => e.getBoundingClientRect().width > 0);
          const el = els[idx];
          if (!el) return 'not-found';
          el.focus(); el.click();
          return 'focused';
        })()""" % (json.dumps(selector), index)
        state = self.cdp.js(expr)
        if state != "focused":
            return str(state)
        self.cdp.call("Input.insertText", text=text)
        time.sleep(0.3)
        return "ok"

    def dismiss_modal(self) -> str:
        result = self.cdp.js("""(() => {
          const el = [...document.querySelectorAll('button, span, div, a')]
            .find(e => (e.innerText || '').trim() === '我知道了' && e.getBoundingClientRect().width > 0);
          if (!el) return 'no-modal';
          el.click(); return 'dismissed';
        })()""")
        if result == "dismissed":
            time.sleep(0.5)
        return str(result)

    # ---------- 滚动/媒体 ----------
    def scroll_all(self, rounds: int = 12, step: int = 600) -> None:
        for _ in range(rounds):
            self.cdp.js("""(() => {
              const els = [...document.querySelectorAll('*')].filter(e => {
                const s = getComputedStyle(e);
                return (s.overflowY === 'auto' || s.overflowY === 'scroll') && e.scrollHeight > e.clientHeight + 20 && e.getBoundingClientRect().width > 300;
              });
              for (const e of els) e.scrollTop = Math.min(e.scrollHeight, e.scrollTop + %d);
              window.scrollBy(0, 500);
              return els.length;
            })()""" % step)
            time.sleep(0.7)

    def play_audio_to_end(self, timeout: float = 40.0) -> str:
        state = self.cdp.js("""(() => {
          const a = document.querySelector('audio');
          if (!a) return 'no audio';
          a.muted = true;
          try { a.currentTime = Math.max(0, a.duration - 1.0); } catch (e) {}
          const p = a.play(); if (p && p.catch) p.catch(() => {});
          return JSON.stringify({dur: Math.round(a.duration || 0)});
        })()""")
        end = time.time() + timeout
        while time.time() < end:
            time.sleep(1)
            done = self.cdp.js("""(() => { const a = document.querySelector('audio'); return a ? a.ended : true; })()""")
            if done:
                return "audio-ended"
        return f"audio-timeout {state}"

    def play_video_to_end(self, timeout: float = 40.0) -> str:
        state = self.cdp.js("""(() => {
          const v = document.querySelector('video');
          if (!v) return 'no video';
          v.muted = true;
          try { v.currentTime = Math.max(0, v.duration - 1.0); } catch (e) {}
          const p = v.play(); if (p && p.catch) p.catch(() => {});
          return JSON.stringify({dur: Math.round(v.duration || 0)});
        })()""")
        end = time.time() + timeout
        while time.time() < end:
            time.sleep(1)
            done = self.cdp.js("""(() => { const v = document.querySelector('video'); return v ? v.ended : true; })()""")
            if done:
                return "video-ended"
        return f"video-timeout {state}"

    # ---------- 文件上传 ----------
    def upload_file(self, selector: str, file_path: str | Path) -> str:
        """通过 DOM.setFileInputFiles 上传文件（绕过系统文件选择框）。"""
        absolute = str(Path(file_path).resolve())
        doc = self.cdp.call("DOM.getDocument", depth=-1)
        node = self.cdp.call(
            "DOM.querySelector",
            nodeId=doc["root"]["nodeId"],
            selector=selector,
        )
        node_id = node.get("nodeId")
        if not node_id:
            return f"no input: {selector}"
        self.cdp.call("DOM.setFileInputFiles", files=[absolute], nodeId=node_id)
        time.sleep(1.0)
        return f"uploaded {absolute}"

    # ---------- TTS 录音注入 ----------
    def install_tts_stream(self, wav_path: str | Path) -> float:
        """把本地 WAV 伪装成麦克风输入：接管 getUserMedia，返回音频时长（秒）。"""
        path = Path(wav_path)
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        with wave.open(str(path), "rb") as w:
            duration = w.getnframes() / w.getframerate()
        expr = """(async () => {
          const b64 = %s;
          const resp = await fetch('data:audio/wav;base64,' + b64);
          const ab = await resp.arrayBuffer();
          if (!window.__ttsCtx) window.__ttsCtx = new (window.AudioContext || window.webkitAudioContext)();
          window.__ttsBuf = await window.__ttsCtx.decodeAudioData(ab);
          if (!navigator._origGUM) navigator._origGUM = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
          navigator.mediaDevices.getUserMedia = async () => {
            const ctx = window.__ttsCtx;
            if (ctx.state === 'suspended') await ctx.resume();
            const dest = ctx.createMediaStreamDestination();
            const src = ctx.createBufferSource();
            src.buffer = window.__ttsBuf;
            src.connect(dest);
            src.start();
            return dest.stream;
          };
          return 'ready ' + window.__ttsBuf.duration.toFixed(2);
        })()""" % json.dumps(b64)
        result = self.cdp.js(expr)
        if not str(result).startswith("ready"):
            raise CDPError(f"TTS 注入失败：{result}")
        return duration

    # ---------- 截图 ----------
    def screenshot(self, path: str | Path) -> Path:
        return self.cdp.screenshot(path)

    # ---------- 通用 ----------
    def eval_json(self, expression: str) -> Any:
        value = self.cdp.js(expression)
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value

    def dump_task_dom(self) -> dict:
        """抓取听力/选择题页面的题干、选项、音频地址。"""
        expr = """(() => {
          const audios = [...document.querySelectorAll('audio')].map(a => a.currentSrc || a.src).filter(Boolean);
          const questions = [];
          document.querySelectorAll('[class*="question-common-abs-reply"], [class*="question-common-abs-choice"]').forEach(b => {
            const t = (b.innerText || '').replace(/\\s+/g, ' ').trim();
            if (t && !questions.includes(t)) questions.push(t);
          });
          const options = [...document.querySelectorAll('.option')]
            .filter(o => !(o.className || '').toString().includes('wrap'))
            .map(o => (o.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 220));
          return {url: location.href, audios, questions, options,
                  body: (document.body ? document.body.innerText : '').replace(/\\s+/g, ' ').slice(0, 800)};
        })()"""
        return self.eval_json(expr) or {}
