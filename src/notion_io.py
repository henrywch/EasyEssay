"""Read & write paper records in a Notion database."""
from __future__ import annotations
import os
import time
import requests

NOTION_PAGES = "https://api.notion.com/v1/pages"
NOTION_QUERY = "https://api.notion.com/v1/databases/{db_id}/query"
NOTION_VERSION = "2022-06-28"


def _headers(cfg: dict) -> dict:
    return {
        "Authorization": f"Bearer {os.environ[cfg['token_env']]}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def _request_with_retry(method: str, url: str, *, attempts: int = 4, **kw) -> requests.Response:
    last: Exception | None = None
    for i in range(attempts):
        try:
            r = requests.request(method, url, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            if i < attempts - 1:
                time.sleep(2 ** i)  # 1, 2, 4, 8 s
    raise last  # type: ignore[misc]


def _url_to_id(url: str) -> str | None:
    """Reverse of how fetch.py builds paper ids. Used to derive seen-ids from Notion URLs."""
    if not url:
        return None
    if "arxiv.org/abs/" in url:
        return "arxiv:" + url.split("/abs/")[-1].split("?")[0].rstrip("/")
    if "huggingface.co/papers/" in url:
        return "hf:" + url.split("/papers/")[-1].split("?")[0].rstrip("/")
    return None


def fetch_seen_ids(cfg: dict) -> set[str]:
    """Return the set of paper-ids already present in the Notion DB (derived from URL column)."""
    db_id = os.environ[cfg["database_id_env"]]
    headers = _headers(cfg)
    url_prop = cfg["url_prop"]
    query_url = NOTION_QUERY.format(db_id=db_id)

    seen: set[str] = set()
    cursor = None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        r = _request_with_retry("POST", query_url, headers=headers, json=body, timeout=30)
        data = r.json()
        for page in data["results"]:
            cell = page["properties"].get(url_prop, {})
            pid = _url_to_id(cell.get("url"))
            if pid:
                seen.add(pid)
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
    return seen


def publish_to_notion(papers: list[dict], cfg: dict) -> list[dict]:
    db_id = os.environ[cfg["database_id_env"]]
    headers = _headers(cfg)
    results = []
    for p in papers:
        props = {
            cfg["title_prop"]: {"title": [{"text": {"content": p["title"][:200]}}]},
            cfg["url_prop"]: {"url": p["url"]},
            cfg["score_prop"]: {"number": p["score"]},
            cfg["tags_prop"]: {"multi_select": [{"name": t[:40]} for t in p.get("tags", [])]},
            cfg["summary_prop"]: {"rich_text": [{"text": {"content": p.get("summary", "")[:1900]}}]},
        }
        body = {
            "parent": {"database_id": db_id},
            "properties": props,
            "children": [
                {"object": "block", "type": "heading_2",
                 "heading_2": {"rich_text": [{"text": {"content": "Summary"}}]}},
                {"object": "block", "type": "paragraph",
                 "paragraph": {"rich_text": [{"text": {"content": p.get("summary", "")}}]}},
                {"object": "block", "type": "heading_2",
                 "heading_2": {"rich_text": [{"text": {"content": "Abstract"}}]}},
                {"object": "block", "type": "paragraph",
                 "paragraph": {"rich_text": [{"text": {"content": p["abstract"][:1900]}}]}},
            ],
        }
        r = _request_with_retry("POST", NOTION_PAGES, headers=headers, json=body, timeout=30)
        page = r.json()
        results.append({**p, "notion_url": page.get("url", "")})
    return results
