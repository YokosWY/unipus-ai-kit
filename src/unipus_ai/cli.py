"""命令行入口：doctor / uc / iwrite。"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

from .cdp import CDPError, targets
from .config import Config, load_config
from .iwrite.client import IWriteClient
from .iwrite.writer import EssayRequest, write_and_submit
from .llm import LLMClient
from .u_campus.client import UCampusClient
from .u_campus.course import Leaf, Progress, load_leafmeta, load_manifest, merge_leafmeta, save_manifest
from .u_campus.listening import solve_listening
from .u_campus.solver import SolveContext, run_leaves, solve_leaf


def _load(config_path: str | None) -> Config:
    return load_config(config_path)


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    print("== unipus-ai-kit doctor ==")
    print(f"Python: {sys.version.split()[0]}")
    for module in ("websocket", "yaml"):
        try:
            __import__(module)
            print(f"依赖 {module}: OK")
        except ImportError:
            print(f"依赖 {module}: 缺失（pip install -r requirements.txt）")

    port = int(cfg.get("browser.cdp_port", 9333))
    try:
        pages = [t for t in targets(port) if t.get("type") == "page"]
        print(f"CDP {port}: {len(pages)} 个页面")
        for t in pages:
            print(f"  - {t.get('url')}")
    except CDPError as exc:
        print(f"CDP {port}: 失败 - {exc}")

    for name, key in (("U校园", "browser.pages.u_campus"), ("Ucontent", "browser.pages.u_content"), ("iWrite", "browser.pages.iwrite")):
        match = str(cfg.get(key, ""))
        found = any(match in (t.get("url") or "") for t in (targets(port) if _cdp_ok(port) else []))
        print(f"页面 {name} ({match}): {'已打开' if found else '未打开'}")

    llm = LLMClient(cfg)
    print(f"LLM: {'已配置 Key' if llm.available() else '未配置 Key（设置 LLM_API_KEY）'}，模型 {llm.model}，端点 {llm.base_url}")
    print(f"TTS: engine={cfg.get('tts.engine', 'sapi')}，voice={cfg.get('tts.voice')}")
    print(f"ffmpeg: {shutil.which('ffmpeg') or '未安装（听力 ASR 需要）'}")
    print(f"配置文件根目录: {cfg.root}")
    return 0


def _cdp_ok(port: int) -> bool:
    try:
        targets(port)
        return True
    except Exception:  # noqa: BLE001
        return False


def _leaf_by_id(cfg: Config, leaf_id: str) -> Leaf:
    manifest = cfg.path("u_campus.manifest", "data/manifest.tsv")
    if not manifest.exists():
        raise SystemExit(f"找不到清单 {manifest}，请先运行 uc list --leafmeta 生成")
    for leaf in load_manifest(manifest):
        if leaf.id == leaf_id:
            meta_path = cfg.path("u_campus.leafmeta", "data/leafmeta.json")
            if meta_path.exists():
                merge_leafmeta([leaf], load_leafmeta(meta_path))
            return leaf
    raise SystemExit(f"清单中没有 leaf id: {leaf_id}")


def _build_context(cfg: Config, dry_run: bool, prefer: str = "u_content") -> SolveContext:
    client = None if dry_run else UCampusClient.connect(cfg, prefer=prefer)
    progress = Progress(cfg.path("u_campus.progress", "data/progress.json"))
    return SolveContext(client=client, llm=LLMClient(cfg), config=cfg, progress=progress, dry_run=dry_run)


def cmd_uc_list(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    if args.leafmeta:
        leaves = load_leafmeta(args.leafmeta)
    else:
        manifest = Path(args.manifest or cfg.path("u_campus.manifest", "data/manifest.tsv"))
        if not manifest.exists():
            raise SystemExit(f"找不到清单：{manifest}")
        leaves = load_manifest(manifest)
    if args.out:
        save_manifest(leaves, args.out)
        print(f"已写入 {args.out}（{len(leaves)} 条）")
    for leaf in leaves:
        print(f"{leaf.unit}\t{leaf.id}\t{','.join(leaf.types)}\t{leaf.name}")
    print(f"共 {len(leaves)} 条")
    return 0


def cmd_uc_solve(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    leaf = _leaf_by_id(cfg, args.leaf)
    ctx = _build_context(cfg, args.dry_run)
    opts: dict = {"with_audio": args.with_audio}
    if args.answer:
        opts["answer"] = args.answer
    if args.answers:
        opts["answers"] = json.loads(args.answers)
    if args.script:
        opts["script"] = Path(args.script).read_text(encoding="utf-8")
    if args.pdf:
        opts["pdf"] = args.pdf
    if args.task_type:
        opts["task_type"] = args.task_type
    result = solve_leaf(ctx, leaf, opts)
    print(json.dumps(result.__dict__, ensure_ascii=False, indent=2, default=str))
    return 0 if result.status in ("done", "skipped") else 1


def cmd_uc_run(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    manifest = Path(args.manifest or cfg.path("u_campus.manifest", "data/manifest.tsv"))
    leaves = load_manifest(manifest)
    meta_path = cfg.path("u_campus.leafmeta", "data/leafmeta.json")
    if meta_path.exists():
        merge_leafmeta(leaves, load_leafmeta(meta_path))
    if args.unit:
        leaves = [l for l in leaves if l.unit == args.unit]
    if args.limit:
        leaves = leaves[: args.limit]
    if not leaves:
        raise SystemExit("没有匹配的 leaf")
    ctx = _build_context(cfg, args.dry_run)
    results = run_leaves(ctx, leaves, required_only=not args.all)
    done = sum(1 for r in results if r.status == "done")
    print(f"\n完成 {done}/{len(results)}")
    return 0


def cmd_uc_status(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    path = Path(args.progress or cfg.path("u_campus.progress", "data/progress.json"))
    progress = Progress(path)
    rows = progress.summary()
    if args.json:
        print(json.dumps({"path": str(path), "units": rows}, ensure_ascii=False, indent=2))
        return 0
    print(f"进度文件：{path}")
    total_done = total_all = 0
    for row in rows:
        total_done += row["done"]
        total_all += row["total"]
        print(f"{row['unit']}: {row['done']}/{row['total']}")
    print(f"合计：{total_done}/{total_all}")
    return 0


def cmd_uc_dump(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    leaf = _leaf_by_id(cfg, args.leaf)
    client = UCampusClient.connect(cfg)
    client.navigate_leaf(leaf)
    client.dismiss_modal()
    data = client.page.dump_task_dom()
    out_dir = Path(args.outdir or (cfg.path("paths.data_dir", "data") / "dump"))
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{leaf.id}.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"写入 {out}（questions={len(data.get('questions', []))}, options={len(data.get('options', []))}, audios={len(data.get('audios', []))}）")
    return 0


def cmd_uc_listening(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    leaf = _leaf_by_id(cfg, args.leaf)
    client = UCampusClient.connect(cfg, prefer="u_campus")
    result = solve_listening(client, LLMClient(cfg), cfg, leaf, model_size=args.model)
    print(json.dumps(result, ensure_ascii=False, indent=2)[:4000])
    return 0


def cmd_iwrite_task(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    client = IWriteClient.connect(cfg)
    body = client.open_task(args.task_id, args.uid)
    info = client.task_info()
    print(json.dumps({k: v for k, v in info.items() if k != "body"}, ensure_ascii=False, indent=2))
    print("---- 页面正文 ----")
    print(body[:3000])
    return 0


def cmd_iwrite_write(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    client = IWriteClient.connect(cfg)
    llm = LLMClient(cfg)
    request = EssayRequest(
        topic=args.topic or "",
        requirements=args.requirements or "",
        words=args.words,
        level=args.level,
        extra=args.extra or "",
    )
    summary = write_and_submit(
        client,
        llm,
        cfg,
        task_id=args.task_id,
        request=request,
        uid=args.uid,
        attempts=args.attempts,
        target=args.target,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_iwrite_score(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    client = IWriteClient.connect(cfg)
    client.open_task(args.task_id, args.uid)
    text = client.read_report(timeout=10)
    print(json.dumps({"score": client.score(text), "tail": text[-1500:]}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="unipus-ai", description="U校园 × iWrite AI 自动化套件")
    parser.add_argument("--config", help="配置文件路径（默认 config.yaml）")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="环境自检")
    p.set_defaults(func=cmd_doctor)

    uc = sub.add_parser("uc", help="U校园相关命令")
    uc_sub = uc.add_subparsers(dest="uc_command", required=True)

    p = uc_sub.add_parser("list", help="列出/生成课程清单")
    p.add_argument("--manifest")
    p.add_argument("--leafmeta")
    p.add_argument("--out")
    p.set_defaults(func=cmd_uc_list)

    p = uc_sub.add_parser("solve", help="执行单个 leaf")
    p.add_argument("--leaf", required=True)
    p.add_argument("--answer")
    p.add_argument("--answers", help="JSON 数组，多空题答案")
    p.add_argument("--script", help="口语稿文本文件")
    p.add_argument("--pdf", help="multiFileUpload 的 PDF 路径")
    p.add_argument("--type", dest="task_type", help="强制指定题型（覆盖 leaf.types 推断）")
    p.add_argument("--with-audio", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_uc_solve)

    p = uc_sub.add_parser("run", help="批量执行")
    p.add_argument("--unit")
    p.add_argument("--manifest")
    p.add_argument("--required-only", action="store_true", help="（兼容旧参数）默认即跳过已完成")
    p.add_argument("--all", action="store_true", help="包括已完成的 leaf（默认跳过）")
    p.add_argument("--limit", type=int)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_uc_run)

    p = uc_sub.add_parser("status", help="查看进度汇总")
    p.add_argument("--progress")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_uc_status)

    p = uc_sub.add_parser("dump", help="抓取题目/选项/音频地址")
    p.add_argument("--leaf", required=True)
    p.add_argument("--outdir")
    p.set_defaults(func=cmd_uc_dump)

    p = uc_sub.add_parser("listening", help="听力题：ASR + LLM 作答")
    p.add_argument("--leaf", required=True)
    p.add_argument("--model", default="small.en")
    p.set_defaults(func=cmd_uc_listening)

    iw = sub.add_parser("iwrite", help="iWrite 相关命令")
    iw_sub = iw.add_subparsers(dest="iwrite_command", required=True)

    p = iw_sub.add_parser("task", help="读取任务页")
    p.add_argument("--task-id", required=True)
    p.add_argument("--uid")
    p.set_defaults(func=cmd_iwrite_task)

    p = iw_sub.add_parser("write", help="生成并提交作文")
    p.add_argument("--task-id", required=True)
    p.add_argument("--uid")
    p.add_argument("--topic", default="")
    p.add_argument("--requirements", default="")
    p.add_argument("--words", type=int, default=150)
    p.add_argument("--level", choices=["plain", "advanced"], default="advanced")
    p.add_argument("--attempts", type=int, default=3)
    p.add_argument("--target", type=int, default=92)
    p.add_argument("--extra", default="")
    p.set_defaults(func=cmd_iwrite_write)

    p = iw_sub.add_parser("score", help="读取当前分数")
    p.add_argument("--task-id", required=True)
    p.add_argument("--uid")
    p.set_defaults(func=cmd_iwrite_score)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
