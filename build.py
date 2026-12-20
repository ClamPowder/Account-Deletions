#!/usr/bin/env python3
"""Build dist/accounts.json from the JustDeleteMe snapshot, local overrides and the last link check.

    python build.py                       # uses upstream/sites.json
    python build.py --upstream path.json  # build from another copy

Output is deterministic (sorted, no timestamps except the upstream commit date) so diffs stay readable.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
DIFFICULTIES = ("easy", "medium", "hard", "limited", "impossible")
FIELDS = ("name", "domains", "url", "difficulty", "notes", "email", "email_subject", "email_body")
SCHEMA_VERSION = 1


def slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "site"


def norm_domain(d: str) -> str:
    d = d.strip().lower()
    d = re.sub(r"^[a-z]+://", "", d).split("/")[0].split(":")[0]
    return d.removeprefix("www.")


def from_upstream(raw: list[dict]) -> list[dict]:
    out, used = [], set()
    for s in raw:
        sid = slug(s["name"])
        if sid in used:  # same name twice upstream: disambiguate with the first domain
            sid = f"{sid}-{slug(s['domains'][0])}" if s.get("domains") else f"{sid}-{len(used)}"
        used.add(sid)
        rec = {"id": sid, "source": "jdm"}
        for k in FIELDS:
            if s.get(k) not in (None, "", []):
                rec[k] = s[k]
        rec["domains"] = sorted({norm_domain(d) for d in s.get("domains") or [] if d.strip()})
        out.append(rec)
    return out


def apply_overrides(sites: list[dict], ov: dict) -> tuple[list[dict], list[str]]:
    errors = []
    by_id = {s["id"]: s for s in sites}
    for entry in ov.get("sites") or []:
        sid = entry.get("id") or slug(entry.get("name", ""))
        base = by_id.get(sid)
        if base is None:
            base = {"id": sid, "source": "local", "domains": []}
            sites.append(base)
            by_id[sid] = base
        else:
            base["source"] = "jdm+local"
        for k, v in entry.items():
            if k == "id":
                continue
            base[k] = sorted({norm_domain(d) for d in v}) if k == "domains" else v
    for dom, sid in (ov.get("aliases") or {}).items():
        if sid not in by_id:
            errors.append(f"alias {dom} -> unknown site id {sid!r}")
            continue
        doms = set(by_id[sid]["domains"])
        doms.add(norm_domain(dom))
        by_id[sid]["domains"] = sorted(doms)
    return sites, errors


def apply_links(sites: list[dict], links: dict) -> None:
    for s in sites:
        st = links.get(s.get("url", ""))
        if st:
            s["link"] = {"status": st["status"], "checked": st["checked"]}
            if "final_url" in st:
                s["link"]["final_url"] = st["final_url"]


def build(upstream_path: Path) -> tuple[dict, list[str]]:
    raw = json.loads(upstream_path.read_text(encoding="utf-8"))
    meta_path = ROOT / "upstream" / "UPSTREAM.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    ov_path = ROOT / "overrides.yaml"
    ov = yaml.safe_load(ov_path.read_text()) if ov_path.exists() else {}
    links_path = ROOT / "status" / "links.json"
    links = json.loads(links_path.read_text()) if links_path.exists() else {}

    sites = from_upstream(raw)
    sites, errors = apply_overrides(sites, ov or {})
    apply_links(sites, links)
    sites.sort(key=lambda s: s["id"])
    doc = {
        "schema": SCHEMA_VERSION,
        "upstream": {k: meta.get(k) for k in ("repo", "commit", "committed_at", "license")},
        "count": len(sites),
        "sites": sites,
    }
    return doc, errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream", type=Path, default=ROOT / "upstream" / "sites.json")
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "accounts.json")
    a = ap.parse_args(argv)
    doc, errors = build(a.upstream)
    for e in errors:
        print("error:", e, file=sys.stderr)
    if errors:
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {a.out} ({doc['count']} sites)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
