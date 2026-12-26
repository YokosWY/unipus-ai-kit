"""不安装包也能运行：python run.py <命令>。"""
from __future__ import annotations

import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from unipus_ai.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
