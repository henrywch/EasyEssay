"""Fetch candidate papers from configured sources."""
from __future__ import annotations
import datetime as dt
import feedparser
import requests
from urllib.parse import quote


def fetch_arxiv(categories: list[str], max_per_source: int, lookback_hours: int) -> list[dict]:
    cat_query = "+OR+".join(f"cat:{c}" for c in categories)
    url = (
        f"http://export.arxiv.org/api/query?search_query={cat_query}"
        f"&sortBy=submittedDate&sortOrder=descending&max_results={max_per_source}"
    )
    feed = None
    for attempt in range(3):
        feed = feedparser.parse(url)
        if feed.entries:
            break
        print(f"[fetch][arxiv] attempt {attempt+1} got 0 entries, retrying...", flush=True)
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=lookback_hours)
    out = []
    for e in feed.entries:
        published = dt.datetime(*e.published_parsed[:6], tzinfo=dt.timezone.utc)
        if published < cutoff:
            continue
        arxiv_id = e.id.rsplit("/", 1)[-1]
        out.append({
            "id": f"arxiv:{arxiv_id}",
            "title": e.title.strip().replace("\n", " "),
            "abstract": e.summary.strip().replace("\n", " "),
            "authors": [a.name for a in getattr(e, "authors", [])],
            "url": e.link,
            "source": "arxiv",
        })
    return out


def fetch_huggingface(max_per_source: int) -> list[dict]:
    # HF doesn't post on weekends; walk back up to 4 days to find a non-empty day.
    # Each request gets up to 3 retries to tolerate transient TLS/connection errors.
    items: list = []
    for delta in range(5):
        day = (dt.date.today() - dt.timedelta(days=delta)).isoformat()
        url = f"https://huggingface.co/api/daily_papers?date={day}"
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=20)
                if r.status_code == 200 and r.json():
                    items = r.json()
                break
            except requests.RequestException as e:
                if attempt == 2:
                    print(f"[fetch][hf] giving up on {day}: {e}", flush=True)
                    break
        if items:
            break
    out = []
    for item in items[:max_per_source]:
        p = item.get("paper", {})
        pid = p.get("id")
        if not pid:
            continue
        out.append({
            "id": f"hf:{pid}",
            "title": p.get("title", "").strip(),
            "abstract": p.get("summary", "").strip(),
            "authors": [a.get("name", "") for a in p.get("authors", [])],
            "url": f"https://huggingface.co/papers/{pid}",
            "source": "huggingface",
        })
    return out


def fetch_all(sources: list[dict]) -> list[dict]:
    papers = []
    for s in sources:
        t = s["type"]
        try:
            if t == "arxiv":
                papers += fetch_arxiv(s["categories"], s["max_per_source"], s["lookback_hours"])
            elif t == "huggingface_papers":
                papers += fetch_huggingface(s["max_per_source"])
            else:
                raise ValueError(f"Unknown source type: {t}")
        except Exception as e:
            print(f"[fetch] source {t} failed, skipping: {e}", flush=True)
    # de-dup by id
    seen, uniq = set(), []
    for p in papers:
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        uniq.append(p)
    return uniq
