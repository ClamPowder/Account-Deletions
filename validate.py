#!/usr/bin/env python3
"""Check dist/accounts.json and overrides.yaml. Exit 1 on errors; warnings are printed but don't fail."""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
DIFFICULTIES = {"easy", "medium", "hard", "limited", "impossible"}
DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def check(doc: dict, ov: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    ids, owner = set(), {}
    for s in doc["sites"]:
        sid = s.get("id")
        where = f"{sid or '?'}"
        if not sid or sid in ids:
            errors.append(f"{where}: missing or duplicate id")
        ids.add(sid)
        if not s.get("name"):
            errors.append(f"{where}: no name")
        url = s.get("url", "")
        if not url.startswith(("https://", "http://")):
            errors.append(f"{where}: url must be http(s): {url!r}")
        elif url.startswith("http://"):
            warnings.append(f"{where}: url is plain http")
        if s.get("difficulty") not in DIFFICULTIES:
            errors.append(f"{where}: difficulty {s.get('difficulty')!r} not in {sorted(DIFFICULTIES)}")
        if not s.get("domains"):
            errors.append(f"{where}: no domains")
        for d in s.get("domains", []):
            if not DOMAIN.match(d):
                warnings.append(f"{where}: odd domain {d!r}")
            if d in owner and owner[d] != sid:
                warnings.append(f"{where}: domain {d} also listed on {owner[d]} (first one wins on lookup)")
            owner.setdefault(d, sid)
        for k in ("email", "privacy_email"):
            if s.get(k) and not EMAIL.match(s[k]):
                errors.append(f"{where}: {k} {s[k]!r} isn't an email address")
    for e in (ov or {}).get("sites") or []:
        v = e.get("verified")
        try:
            date.fromisoformat(str(v))
        except (TypeError, ValueError):
            errors.append(f"overrides: {e.get('id') or e.get('name')}: needs verified: YYYY-MM-DD")
    return errors, warnings


def main() -> int:
    doc = json.loads((ROOT / "dist" / "accounts.json").read_text(encoding="utf-8"))
    ov = yaml.safe_load((ROOT / "overrides.yaml").read_text()) or {}
    errors, warnings = check(doc, ov)
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("error:", e, file=sys.stderr)
    print(f"{doc['count']} sites, {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
