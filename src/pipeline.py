"""
pipeline.py — CLI entry point.  find -> edit -> post.

  python -m src.pipeline find
  python -m src.pipeline edit --hook "He did WHAT?" --music music/beat.mp3
  python -m src.pipeline post output/clip1_short.mp4 --title "..." --privacy private
"""
from __future__ import annotations

import argparse
from pathlib import Path

import yaml

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent


def load_config(path: str | None) -> dict:
    cfg_path = Path(path) if path else ROOT / "config.yaml"
    if cfg_path.exists():
        return yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return {}


def cmd_find(args):
    from src.find.trend_radar import find_trends
    cfg = load_config(args.config)
    find_trends(cfg, ROOT / "output")


def cmd_edit(args):
    import json
    from src.edit.editor import edit_folder
    cfg = load_config(args.config)
    music = Path(args.music) if args.music else None
    in_dir = Path(args.input) if args.input else ROOT / "input_clips"
    out_dir = ROOT / "output"

    hook = args.hook
    ai_meta = None
    if args.ai:
        from src.ai.copywriter import generate_copy
        print(f"AI: writing copy for “{args.ai}” …")
        ai_meta = generate_copy(args.ai)
        if not hook:
            hook = ai_meta.get("hook", "")
        print(f"  hook:  {ai_meta.get('hook')}")
        print(f"  title: {ai_meta.get('title')}")

    made = edit_folder(in_dir, out_dir, cfg, hook=hook, music=music)

    # save AI copy beside each rendered Short so `post` can reuse it
    if ai_meta:
        for out in made:
            out.with_suffix(".json").write_text(
                json.dumps(ai_meta, indent=2, ensure_ascii=False), encoding="utf-8"
            )
    print(f"\nMade {len(made)} short(s). Review them in {out_dir} before posting.")


def cmd_post(args):
    import json
    from src.post.youtube_upload import upload_short
    cfg = load_config(args.config)
    pcfg = cfg.get("post", {})

    video = Path(args.video)
    title = args.title
    description = args.description
    tags = args.tags.split(",") if args.tags else None

    # 1) reuse AI copy saved by `edit` (sidecar JSON), if present
    sidecar = video.with_suffix(".json")
    if sidecar.exists():
        meta = json.loads(sidecar.read_text(encoding="utf-8"))
        title = title or meta.get("title")
        description = description or meta.get("description", "")
        tags = tags or meta.get("tags")
        print(f"Using saved AI copy from {sidecar.name}")

    # 2) or generate fresh from --ai
    if args.ai and not title:
        from src.ai.copywriter import generate_copy
        meta = generate_copy(args.ai)
        title = meta.get("title")
        description = description or meta.get("description", "")
        tags = tags or meta.get("tags")

    if not title:
        raise SystemExit(
            "No title. Pass --title, or use --ai \"<moment>\", or post a clip "
            "that has an AI sidecar .json from the edit step."
        )

    upload_short(
        video,
        title=title,
        description=description or "",
        tags=tags if tags is not None else pcfg.get("tags", []),
        category_id=pcfg.get("category_id", "17"),
        privacy=args.privacy or pcfg.get("default_privacy", "private"),
    )


def main():
    p = argparse.ArgumentParser(description="football-shorts-pipeline: find -> edit -> post")
    p.add_argument("--config", help="path to config.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)

    pf = sub.add_parser("find", help="surface viral football moments (topics, not footage)")
    pf.set_defaults(func=cmd_find)

    pe = sub.add_parser("edit", help="turn input_clips/ into vertical Shorts")
    pe.add_argument("--input", help="folder of clips (default: input_clips/)")
    pe.add_argument("--hook", default="", help="hook text overlaid for the first few seconds")
    pe.add_argument("--music", help="background music file")
    pe.add_argument("--ai", metavar="MOMENT",
                    help="describe the moment; AI writes the hook/title/tags (needs ANTHROPIC_API_KEY)")
    pe.set_defaults(func=cmd_edit)

    pp = sub.add_parser("post", help="upload a finished Short to YouTube")
    pp.add_argument("video", help="path to the rendered _short.mp4")
    pp.add_argument("--title", help="video title (optional if --ai or an AI sidecar exists)")
    pp.add_argument("--description", default="")
    pp.add_argument("--tags", help="comma-separated; overrides config")
    pp.add_argument("--ai", metavar="MOMENT",
                    help="describe the moment; AI writes the title/description/tags")
    pp.add_argument("--privacy", choices=["private", "unlisted", "public"])
    pp.set_defaults(func=cmd_post)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
