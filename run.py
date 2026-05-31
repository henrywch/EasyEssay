"""Daily paper recommendation pipeline. Entry point for cron / /schedule."""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

from src.fetch import fetch_all
from src.rate import rate_papers
from src.notion_io import publish_to_notion, fetch_seen_ids
from src.discord_io import notify_discord


def boost(papers: list[dict], keywords: list[str]) -> list[dict]:
    kws = [k.lower() for k in keywords]
    for p in papers:
        text = (p["title"] + " " + p["abstract"]).lower()
        p["score"] = min(10, p["score"] + sum(1 for k in kws if k in text))
    return papers


def load_seen(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return set(json.loads(path.read_text()))


def save_seen(path: Path, ids: set[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(ids)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yml")
    ap.add_argument("--dry-run", action="store_true", help="skip Notion + Discord, print JSON")
    ap.add_argument("--no-rate", action="store_true", help="skip Claude rating (for fetch-only test)")
    ap.add_argument("--cloud", action="store_true",
                    help="cloud/scheduled mode: skip local seen-file read/write; dedup from Notion only")
    args = ap.parse_args()

    load_dotenv()
    cfg = yaml.safe_load(Path(args.config).read_text())

    required_env = ["NOTION_TOKEN", "NOTION_DB_ID", "DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID"]
    missing = [v for v in required_env if not os.environ.get(v)]
    if missing:
        print(f"[abort] missing environment variable(s): {', '.join(missing)}", file=sys.stderr)
        return 1

    seen_path = Path(cfg["state"]["seen_file"])
    local_seen: set[str] = set() if args.cloud else load_seen(seen_path)

    print("[sync] reading seen-ids from Notion...", file=sys.stderr)
    notion_seen = fetch_seen_ids(cfg["notion"])
    seen = local_seen | notion_seen
    print(f"[sync] local={len(local_seen)} notion={len(notion_seen)} union={len(seen)}",
          file=sys.stderr)

    print(f"[fetch] sources={len(cfg['sources'])}", file=sys.stderr)
    papers = fetch_all(cfg["sources"])
    papers = [p for p in papers if p["id"] not in seen]
    print(f"[fetch] {len(papers)} new candidates", file=sys.stderr)

    if not papers:
        print("[done] nothing new", file=sys.stderr)
        return 0

    if args.no_rate:
        print(json.dumps(papers, indent=2, ensure_ascii=False))
        return 0

    print("[rate] calling Claude Code...", file=sys.stderr)
    rated = rate_papers(papers, cfg["llm"])
    rated = boost(rated, cfg["filters"]["keywords_boost"])
    rated.sort(key=lambda p: p["score"], reverse=True)

    keep = [p for p in rated if p["score"] >= cfg["filters"]["min_score"]]
    keep = keep[: cfg["filters"]["max_publish_per_day"]]
    print(f"[rate] {len(keep)} pass threshold (>= {cfg['filters']['min_score']})", file=sys.stderr)

    if args.dry_run:
        print(json.dumps(keep, indent=2, ensure_ascii=False))
        return 0

    if keep:
        print("[notion] publishing...", file=sys.stderr)
        keep = publish_to_notion(keep, cfg["notion"])
        print("[discord] notifying...", file=sys.stderr)
        notify_discord(keep, cfg["discord"])

    # Only persist *published* ids. Low-scored papers stay eligible so a later run
    # (e.g. with an updated rubric) can re-rate them. This keeps the local cache in
    # lockstep with Notion, which is the system of record.
    if not args.cloud:
        save_seen(seen_path, local_seen | {p["id"] for p in keep})
    print(f"[done] published {len(keep)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
