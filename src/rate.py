"""Rate papers by piping them to Claude Code (`claude -p`)."""
from __future__ import annotations
import json
import re
import subprocess
from pathlib import Path


def rate_papers(papers: list[dict], llm_cfg: dict) -> list[dict]:
    if not papers:
        return []
    prompt_template = Path(llm_cfg["rate_prompt_file"]).read_text()
    slim = [
        {"id": p["id"], "title": p["title"], "abstract": p["abstract"],
         "authors": p["authors"][:5], "url": p["url"], "source": p["source"]}
        for p in papers
    ]
    full_prompt = (
        f"{prompt_template}\n\n<papers>\n{json.dumps(slim, ensure_ascii=False)}\n</papers>"
    )
    cmd = [llm_cfg["command"], *llm_cfg.get("extra_args", [])]
    proc = subprocess.run(cmd, input=full_prompt, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"claude exited {proc.returncode}: {proc.stderr[:500]}")

    raw = proc.stdout
    # `--output-format json` returns an envelope { "result": "...", ... }
    try:
        envelope = json.loads(raw)
        body = envelope.get("result", raw) if isinstance(envelope, dict) else raw
    except json.JSONDecodeError:
        body = raw

    # extract the first JSON array from the model output
    m = re.search(r"\[\s*\{.*\}\s*\]", body, re.DOTALL)
    if not m:
        raise RuntimeError(f"No JSON array in rater output: {body[:500]}")
    ratings = json.loads(m.group(0))

    by_id = {r["id"]: r for r in ratings}
    merged = []
    for p in papers:
        r = by_id.get(p["id"])
        if not r:
            continue
        merged.append({**p, "score": int(r["score"]), "tags": r.get("tags", []),
                       "summary": r.get("summary", "")})
    return merged
