"""iWrite 页面操作：任务读取、填写、保存、提交、评分读取。"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from ..browser import Page
from ..config import Config


class IWriteClient:
    def __init__(self, page: Page, config: Config):
        self.page = page
        self.config = config

    @classmethod
    def connect(cls, config: Config) -> "IWriteClient":
        port = int(config.get("browser.cdp_port", 9333))
        match = str(config.get("browser.pages.iwrite", "iwrite.unipus.cn"))
        return cls(Page.connect(port, match), config)

    def open_task(self, task_id: str, uid: str | None = None) -> str:
        uid = uid or str(self.config.require("iwrite.uid"))
        template = str(
            self.config.get(
                "iwrite.task_url_template",
                "https://iwrite.unipus.cn/student/daily/write?taskId={task_id}&uid={uid}",
            )
        )
        url = template.format(task_id=task_id, uid=uid)
        self.page.goto(url, wait=8)
        for _ in range(30):
            text = self.page.body_text()
            if len(text) > 300:
                return text
            time.sleep(1)
        return self.page.body_text()

    def task_info(self) -> dict:
        """从页面正文提取题目、字数要求、截止时间等。"""
        body = self.page.body_text()
        words = re.search(r"(\d{2,4})\s*(?:words?|词)", body, re.IGNORECASE)
        deadline = re.search(r"截止[^\n]{0,40}", body)
        return {
            "url": self.page.current_url(),
            "word_requirement": int(words.group(1)) if words else None,
            "deadline": deadline.group(0) if deadline else "",
            "body": body,
        }

    def _focus_title(self) -> str:
        return str(
            self.page.cdp.js("""(() => {
              const t = [...document.querySelectorAll('input')]
                .find(i => (i.placeholder || '').includes('标题'));
              if (!t) return 'not-found';
              t.focus(); t.click(); return 'focused';
            })()""")
        )

    def _focus_body(self) -> str:
        return str(
            self.page.cdp.js("""(() => {
              const b = [...document.querySelectorAll('textarea')]
                .find(x => (x.placeholder || '').includes('撰写'));
              if (!b) return 'not-found';
              b.focus(); b.click(); return 'focused';
            })()""")
        )

    def fill(self, title: str, body: str) -> dict:
        """填写标题与正文；优先 Input.insertText，失败时回退原生 setter。"""
        state: dict = {}
        state["title_focus"] = self._focus_title()
        if state["title_focus"] == "focused":
            self.page.cdp.call("Input.insertText", text=title)
        time.sleep(0.3)
        state["body_focus"] = self._focus_body()
        if state["body_focus"] == "focused":
            self.page.cdp.call("Input.insertText", text=body)
        time.sleep(0.6)
        # 回退：若 value 为空则用 setter
        state["values"] = self.page.eval_json("""(() => {
          const t = [...document.querySelectorAll('input')].find(i => (i.placeholder || '').includes('标题'));
          const b = [...document.querySelectorAll('textarea')].find(x => (x.placeholder || '').includes('撰写'));
          if (t && !t.value) {
            const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            setter.call(t, %s);
            t.dispatchEvent(new Event('input', {bubbles: true}));
          }
          if (b && !b.value) {
            const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
            setter.call(b, %s);
            b.dispatchEvent(new Event('input', {bubbles: true}));
          }
          return {t: (t ? t.value.length : -1), b: (b ? b.value.length : -1)};
        })()""" % (json.dumps(title), json.dumps(body)))
        return state

    def save(self) -> str:
        result = self.page.cdp.js("""(() => {
          const b = [...document.querySelectorAll('button')].find(x => /保存/.test(x.innerText || ''));
          if (!b) return 'not-found';
          b.click(); return 'clicked';
        })()""")
        time.sleep(4)
        return str(result)

    def submit(self) -> dict:
        """提交并处理确认弹窗，等待「提交成功」。"""
        first = self.page.cdp.js("""(() => {
          const b = [...document.querySelectorAll('button')]
            .find(x => (x.getAttribute('aria-label') || '') === '提交' || /submitBtn/.test((x.className || '').toString()));
          if (!b) return 'not-found';
          b.click(); return 'clicked';
        })()""")
        time.sleep(2)
        modal_text = self.page.body_text()[-300:]
        buttons = self.page.cdp.js(
            """JSON.stringify([...document.querySelectorAll('.ant-modal button, .ant-modal-confirm button, [role=dialog] button')]
                 .map(b => (b.innerText || '').trim()))"""
        )
        confirm = self.page.cdp.js("""(() => {
          const btns = [...document.querySelectorAll('.ant-modal button, .ant-modal-confirm button, [role=dialog] button, button')];
          const ok = btns.find(b => /^(确定|确认|提交|OK)$/.test((b.innerText || '').trim()));
          if (ok) { ok.click(); return 'ok:' + ok.innerText.trim(); }
          return 'no-confirm';
        })()""")
        success = False
        for _ in range(20):
            time.sleep(2)
            if "提交成功" in self.page.body_text():
                success = True
                break
        return {
            "submit_click": first,
            "modal_tail": modal_text,
            "modal_buttons": buttons,
            "confirm": confirm,
            "success": success,
        }

    def read_report(self, timeout: float = 30.0) -> str:
        """读取当前页面正文（提交后通常就是评分报告）。"""
        end = time.time() + timeout
        text = ""
        while time.time() < end:
            text = self.page.body_text()
            if any(k in text for k in ("机评", "得分", "评语", "分")):
                return text
            time.sleep(2)
        return text

    def score(self, text: str | None = None) -> int | None:
        """从报告文本中提取机评分。"""
        text = text if text is not None else self.read_report()
        patterns = [
            r"机评[^0-9]{0,10}(\d{2,3})",
            r"得分[：:\s]*(\d{2,3})",
            r"总分[：:\s]*(\d{2,3})",
            r"(\d{2,3})\s*分",
        ]
        for pattern in patterns:
            m = re.search(pattern, text)
            if m:
                return int(m.group(1))
        return None

    def screenshot(self, name: str) -> Path:
        out_dir = self.config.path("paths.output_dir", "output") / "screens"
        return self.page.screenshot(out_dir / f"{name}.png")
