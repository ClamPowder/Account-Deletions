#!/usr/bin/env python3
"""Check every deletion URL and record the result in status/links.json.

    python check_links.py                 # all sites
    python check_links.py --only proton   # a few ids
    python check_links.py --limit 200     # the 200 least recently checked

Statuses:
  ok       2xx after redirects (deletion pages that bounce to a sign-in page land here too)
  blocked  401/403/429/503 or a bot wall: the page may be fine, a script just can't see it
  dead     404/410, unknown host or refused connection
  error    anything else (timeouts, 5xx, TLS)

A link is only reported as broken once it has been dead on two runs in a row (`dead_since` is kept), so a
site that is down for an afternoon doesn't produce a pull request.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (compatible; account-deletions-linkcheck/1; +https://github.com/ClamPowder/Account-Deletions)"


def classify(code: int | None, exc: Exception | None = None, server: str = "") -> str:
    if exc is not None:
        # unknown host / refused connection; TLS failures also surface as ConnectError but mean "error"
        if isinstance(exc, httpx.ConnectError) and "SSL" not in str(exc) and "certificate" not in str(exc):
            return "dead"
        return "error"
    if code is None:
        return "error"
    if 200 <= code < 300:
        return "ok"
    if code in (404, 410):
        return "dead"
    if code in (401, 403, 429, 503) or "cloudflare" in server.lower():
        return "blocked"
    return "error"


async def probe(client: httpx.AsyncClient, url: str) -> dict:
    try:
        async with client.stream("GET", url) as r:
            return {"status": classify(r.status_code, server=r.headers.get("server", "")), "code": r.status_code,
                    "final_url": str(r.url)}
    except httpx.HTTPError as e:
        return {"status": classify(None, e), "code": None, "error": type(e).__name__}


async def run(urls: list[str], concurrency: int = 16, transport: httpx.AsyncBaseTransport | None = None) -> dict:
    sem = asyncio.Semaphore(concurrency)
    out: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": UA},
                                 transport=transport) as client:
        async def one(u):
            async with sem:
                out[u] = await probe(client, u)
        await asyncio.gather(*(one(u) for u in urls))
    return out


def merge(previous: dict, fresh: dict, today: str) -> dict:
    merged = dict(previous)
    for url, res in fresh.items():
        prev = previous.get(url, {})
        rec = {**res, "checked": today}
        if res.get("final_url") == url:
            rec.pop("final_url")
        if res["status"] == "dead":
            rec["dead_since"] = prev.get("dead_since") or today
        merged[url] = rec
    return merged


def broken(links: dict, sites: list[dict]) -> list[dict]:
    """Sites whose URL has been dead on at least two checks (dead_since earlier than the last check)."""
    out = []
    for s in sites:
        st = links.get(s["url"])
        if st and st["status"] == "dead" and st.get("dead_since") and st["dead_since"] < st["checked"]:
            out.append({"id": s["id"], "name": s["name"], "url": s["url"], "code": st.get("code"),
                        "dead_since": st["dead_since"]})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="site ids to check")
    ap.add_argument("--limit", type=int, help="check at most N urls, least recently checked first")
    ap.add_argument("--report", type=Path, default=ROOT / "status" / "broken.md")
    a = ap.parse_args(argv)

    sites = json.loads((ROOT / "dist" / "accounts.json").read_text(encoding="utf-8"))["sites"]
    links_path = ROOT / "status" / "links.json"
    links = json.loads(links_path.read_text()) if links_path.exists() else {}
    if a.only:
        sites_to_check = [s for s in sites if s["id"] in set(a.only)]
    else:
        sites_to_check = sorted(sites, key=lambda s: links.get(s["url"], {}).get("checked", ""))
    urls = list(dict.fromkeys(s["url"] for s in sites_to_check))
    if a.limit:
        urls = urls[: a.limit]

    fresh = asyncio.run(run(urls))
    links = merge(links, fresh, date.today().isoformat())
    links_path.parent.mkdir(exist_ok=True)
    links_path.write_text(json.dumps(dict(sorted(links.items())), indent=1) + "\n")

    counts: dict[str, int] = {}
    for r in fresh.values():
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"checked {len(fresh)}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))

    bad = broken(links, sites)
    lines = ["# Broken deletion links", "", f"{len(bad)} links dead on two or more checks in a row.", ""]
    lines += [f"- **{b['name']}** (`{b['id']}`) — {b['url']} — {b['code'] or 'no response'}, dead since {b['dead_since']}"
              for b in bad]
    a.report.write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
