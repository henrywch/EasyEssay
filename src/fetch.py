"""Fetch candidate papers from configured sources."""
from __future__ import annotations
import datetime as dt
import xml.etree.ElementTree as ET
import requests

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def _arxiv_request(url: str) -> str | None:
    """GET arXiv API with 3 retries; return XML text or None."""
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=30)
            if r.status_code == 200 and r.text:
                return r.text
        except requests.RequestException as e:
            print(f"[fetch][arxiv] attempt {attempt+1} error: {e}", flush=True)
        print(f"[fetch][arxiv] attempt {attempt+1} empty, retrying...", flush=True)
    return None


def fetch_arxiv(categories: list[str], max_per_source: int, lookback_hours: int) -> list[dict]:
    cat_query = "+OR+".join(f"cat:{c}" for c in categories)
    url = (
        f"https://export.arxiv.org/api/query?search_query={cat_query}"
        f"&sortBy=submittedDate&sortOrder=descending&max_results={max_per_source}"
    )
    xml_text = _arxiv_request(url)
    if not xml_text:
        return []

    root = ET.fromstring(xml_text)
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=lookback_hours)
    out = []
    for e in root.findall("atom:entry", ATOM_NS):
        pub_text = e.findtext("atom:published", default="", namespaces=ATOM_NS)
        try:
            published = dt.datetime.fromisoformat(pub_text.replace("Z", "+00:00"))
        except ValueError:
            continue
        if published < cutoff:
            continue
        entry_id = e.findtext("atom:id", default="", namespaces=ATOM_NS)
        arxiv_id = entry_id.rsplit("/", 1)[-1]
        title = (e.findtext("atom:title", default="", namespaces=ATOM_NS) or "").strip()
        abstract = (e.findtext("atom:summary", default="", namespaces=ATOM_NS) or "").strip()
        authors = [
            (a.findtext("atom:name", default="", namespaces=ATOM_NS) or "").strip()
            for a in e.findall("atom:author", ATOM_NS)
        ]
        # Prefer the alternate (HTML) link; fall back to <id>.
        link = entry_id
        for l in e.findall("atom:link", ATOM_NS):
            if l.get("rel") == "alternate":
                link = l.get("href", entry_id)
                break
        out.append({
            "id": f"arxiv:{arxiv_id}",
            "title": " ".join(title.split()),
            "abstract": " ".join(abstract.split()),
            "authors": authors,
            "url": link,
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
