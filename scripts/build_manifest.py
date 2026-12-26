"""从 leafmeta.json 生成 manifest.tsv（只保留有必修标识或全部）。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from unipus_ai.u_campus.course import load_leafmeta, save_manifest  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--leafmeta", required=True)
    ap.add_argument("--out", default="data/manifest.tsv")
    ap.add_argument("--all", action="store_true", help="包含 pass=1 的条目")
    args = ap.parse_args()

    leaves = load_leafmeta(args.leafmeta)
    save_manifest(leaves, args.out)
    print(f"写入 {args.out}：{len(leaves)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
