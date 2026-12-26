"""配置加载：config.yaml + .env，全部可用环境变量覆盖。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    """极简 .env 读取：KEY=VALUE，忽略注释与空行，不覆盖已有环境变量。"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class Config:
    """点号访问的配置包装，例如 cfg.get("browser.cdp_port", 9333)。"""

    def __init__(self, data: dict[str, Any], root: Path | None = None):
        self.data = data or {}
        self.root = root or PROJECT_ROOT

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def path(self, dotted: str, default: str = "") -> Path:
        value = self.get(dotted, default)
        p = Path(os.path.expandvars(str(value)))
        return p if p.is_absolute() else (self.root / p)

    def require(self, dotted: str) -> Any:
        value = self.get(dotted)
        if value in (None, ""):
            raise SystemExit(f"缺少配置项：{dotted}（请在 config.yaml 中填写）")
        return value

    def as_dict(self) -> dict[str, Any]:
        return self.data


def load_config(path: str | Path | None = None) -> Config:
    """加载配置：优先指定路径，其次 config.yaml，最后 config.example.yaml。"""
    root = PROJECT_ROOT
    _load_dotenv(root / ".env")

    candidate = Path(path) if path else root / "config.yaml"
    if not candidate.exists():
        candidate = root / "config.example.yaml"
    if not candidate.exists():
        raise SystemExit(f"找不到配置文件：{candidate}")

    data = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}

    # 环境变量覆盖常用项
    overrides = {
        "LLM_BASE_URL": ("llm.base_url", str),
        "LLM_MODEL": ("llm.model", str),
        "CDP_PORT": ("browser.cdp_port", int),
    }
    for env_key, (dotted, cast) in overrides.items():
        if os.environ.get(env_key):
            node = data
            parts = dotted.split(".")
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = cast(os.environ[env_key])

    return Config(data, root=root)
