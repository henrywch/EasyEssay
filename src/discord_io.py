"""Post rated papers to a Discord channel via a bot token."""
from __future__ import annotations
import os
import requests

DISCORD_API = "https://discord.com/api/v10"


def notify_discord(papers: list[dict], cfg: dict) -> None:
    if not papers:
        return
    token = os.environ[cfg["bot_token_env"]]
    channel_id = os.environ[cfg["channel_id_env"]]
    mention = cfg.get("mention", "")
    headers = {
        "Authorization": f"Bot {token}",
        "Content-Type": "application/json",
        "User-Agent": "EasyEssay (https://example.com, 0.1)",
    }
    url = f"{DISCORD_API}/channels/{channel_id}/messages"

    content = f"{mention} **Today's papers ({len(papers)})**".strip()
    embeds = []
    for p in papers:
        desc = p.get("summary", "")[:400]
        if p.get("notion_url"):
            desc += f"\n\n[Full notes →]({p['notion_url']})"
        embeds.append({
            "title": p["title"][:240],
            "url": p["url"],
            "description": desc,
            "fields": [
                {"name": "Score", "value": f"{p['score']}/10", "inline": True},
                {"name": "Source", "value": p["source"], "inline": True},
                {"name": "Tags", "value": ", ".join(p.get("tags", [])) or "—", "inline": True},
            ],
        })

    # Discord allows up to 10 embeds per message
    for i in range(0, len(embeds), 10):
        chunk = embeds[i:i + 10]
        payload = {"content": content if i == 0 else "", "embeds": chunk}
        r = requests.post(url, headers=headers, json=payload, timeout=30)
        r.raise_for_status()
