"""U校园页面操作封装。"""
from __future__ import annotations

import time
from pathlib import Path

from ..browser import Page
from ..config import Config
from .course import Leaf


class UCampusClient:
    def __init__(self, page: Page, config: Config):
        self.page = page
        self.config = config

    @classmethod
    def connect(cls, config: Config, prefer: str = "u_content") -> "UCampusClient":
        port = int(config.get("browser.cdp_port", 9333))
        pages = {
            "u_content": str(config.get("browser.pages.u_content", "ucontent.unipus.cn")),
            "u_campus": str(config.get("browser.pages.u_campus", "uai.unipus.cn")),
        }
        order = [prefer] + [name for name in pages if name != prefer]
        last: Exception | None = None
        for name in order:
            match = pages[name]
            try:
                page = Page.connect(port, match, timeout=5)
                return cls(page, config)
            except Exception as exc:  # noqa: BLE001
                last = exc
        raise RuntimeError(f"找不到 U校园 页面：{last}")

    # ---------- 导航 ----------
    def navigate_leaf(self, leaf: Leaf, course_key: str | None = None) -> str:
        if not leaf.route:
            raise ValueError(f"leaf {leaf.id} 缺少 route，无法导航")
        course = course_key or str(self.config.get("u_campus.course_key", ""))
        current = self.page.current_url()
        base = current.split("#")[0]
        url = f"{base}#/{course}/courseware/{'/'.join(leaf.route)}"
        self.page.goto(url, wait=1.0)
        self.page.reload(wait=0.5)
        text = self.page.wait_ready(min_chars=4500, timeout=45)
        return text

    def dismiss_modal(self) -> str:
        return self.page.dismiss_modal()

    def submit(self) -> str:
        return self.page.click_text("提 交")

    def screenshot(self, name: str) -> Path:
        out_dir = self.config.path("u_campus.screenshot_dir", "output/screens")
        return self.page.screenshot(out_dir / f"{name}.png")

    # ---------- 常见交互 ----------
    def click_text(self, text: str, index: int = 0, exact: bool = True) -> str:
        return self.page.click_text(text, index=index, exact=exact)

    def fill_textarea(self, text: str, index: int = 0) -> str:
        return self.page.fill_textarea(text, index=index)

    def fill_textareas(self, texts: list[str]) -> str:
        return self.page.fill_textareas(texts)

    def count_records(self) -> int:
        return int(
            self.page.cdp.js(
                """(() => [...document.querySelectorAll('[class*="record-icon"]')]
                     .filter(e => e.getBoundingClientRect().width > 0).length)()"""
            )
            or 0
        )

    def count_options(self) -> int:
        return int(
            self.page.cdp.js(
                """(() => [...document.querySelectorAll('.option')]
                     .filter(o => !(o.className||'').toString().includes('wrap')).length)()"""
            )
            or 0
        )

    def click_option(self, index: int) -> str:
        rect = self.page.cdp.js(
            """(() => {
              const opts = [...document.querySelectorAll('.option')]
                .filter(o => !(o.className || '').toString().includes('wrap'));
              const el = opts[%d];
              if (!el) return null;
              el.scrollIntoView({block:'center'});
              const r = el.getBoundingClientRect();
              return JSON.stringify({x: r.x + r.width/2, y: r.y + r.height/2});
            })()""" % index
        )
        if not rect:
            return "option-not-found"
        import json

        self.page.click_rect(json.loads(rect))
        return f"clicked-option-{index}"

    def click_eval_option(self, option_text: str = "4") -> int:
        """自评题：逐个点选指定文本的选项（真实鼠标事件）。"""
        count = int(
            self.page.cdp.js(
                """(() => [...document.querySelectorAll('span[class*="option_item"]')]
                     .filter(e => (e.innerText || '').trim() === %s && e.getBoundingClientRect().width > 0).length)()"""
                % __import__("json").dumps(option_text)
            )
            or 0
        )
        for i in range(count):
            rect = self.page.cdp.js(
                """(() => {
                  const es = [...document.querySelectorAll('span[class*="option_item"]')]
                    .filter(e => (e.innerText || '').trim() === %s && e.getBoundingClientRect().width > 0);
                  const e = es[%d];
                  if (!e) return null;
                  e.scrollIntoView({block:'center'});
                  const b = e.getBoundingClientRect();
                  return JSON.stringify({x: b.x + b.width/2, y: b.y + b.height/2});
                })()""" % (__import__("json").dumps(option_text), i)
            )
            if rect:
                import json

                self.page.click_rect(json.loads(rect))
                time.sleep(0.2)
        return count
