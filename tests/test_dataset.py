import asyncio
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402
import check_links  # noqa: E402
import validate  # noqa: E402
from lookup import Catalog, host_of  # noqa: E402

RAW = [
    {"name": "Amazon", "url": "https://amazon.com/delete", "difficulty": "medium", "domains": ["amazon.com", "www.amazon.ca"]},
    {"name": "Amazon AWS", "url": "https://aws.amazon.com/close", "difficulty": "hard", "domains": ["aws.amazon.com"]},
    {"name": "Proton", "url": "https://account.proton.me/u/0/mail/account-password", "difficulty": "easy",
     "domains": ["proton.me"], "notes": "Settings > Delete account", "notes_de": "ignored"},
    {"name": "Proton", "url": "https://example.org/dup", "difficulty": "easy", "domains": ["dup.example"]},
]


def test_build_normalises_and_dedupes_ids():
    sites = build.from_upstream(RAW)
    ids = [s["id"] for s in sites]
    assert ids == ["amazon", "amazon-aws", "proton", "proton-dup-example"]
    assert sites[0]["domains"] == ["amazon.ca", "amazon.com"]
    assert "notes_de" not in sites[2]


def test_overrides_aliases_and_new_sites():
    sites = build.from_upstream(RAW)
    sites, errors = build.apply_overrides(sites, {
        "aliases": {"protonmail.ch": "proton", "x.example": "nope"},
        "sites": [{"id": "proton", "privacy_email": "privacy@proton.me", "verified": "2026-12-19"},
                  {"name": "New Site", "url": "https://new.example/del", "difficulty": "hard",
                   "domains": ["https://www.New.Example/"], "verified": "2026-12-19"}],
    })
    by = {s["id"]: s for s in sites}
    assert "protonmail.ch" in by["proton"]["domains"] and by["proton"]["source"] == "jdm+local"
    assert by["new-site"]["domains"] == ["new.example"] and by["new-site"]["source"] == "local"
    assert errors == ["alias x.example -> unknown site id 'nope'"]


def test_lookup_longest_suffix_and_name_fallback():
    cat = Catalog(build.from_upstream(RAW))
    assert cat.match("https://console.aws.amazon.com/x")["id"] == "amazon-aws"
    assert cat.match("smile.amazon.com")["id"] == "amazon"
    assert cat.match("com") is None and cat.match("unknown.example") is None
    assert cat.match(None, name="PROTON")["id"] == "proton"
    assert host_of("HTTPS://WWW.Proton.me:443/a") == "proton.me"


def test_validate_flags_bad_records():
    doc = {"sites": [{"id": "a", "name": "A", "url": "ftp://x", "difficulty": "trivial", "domains": [],
                      "privacy_email": "nope"}]}
    errors, _ = validate.check(doc, {"sites": [{"id": "a"}]})
    assert len(errors) == 5


def test_real_dataset_is_valid():
    doc, errors = build.build(ROOT / "upstream" / "sites.json")
    assert not errors
    import yaml
    errs, _ = validate.check(doc, yaml.safe_load((ROOT / "overrides.yaml").read_text()))
    assert errs == []
    cat = Catalog(doc["sites"])
    for d in ("protonmail.ch", "office365.com", "instagram.com", "snapchat.com", "amazon.com"):
        assert cat.match(d), d


def test_link_check_classifies_and_needs_two_dead_runs():
    def handler(req):
        return {"ok.example": httpx.Response(200), "gone.example": httpx.Response(404),
                "wall.example": httpx.Response(403)}.get(req.url.host) or httpx.Response(500)

    urls = ["https://ok.example/", "https://gone.example/", "https://wall.example/", "https://err.example/"]
    fresh = asyncio.run(check_links.run(urls, transport=httpx.MockTransport(handler)))
    assert {u: r["status"] for u, r in fresh.items()} == {
        urls[0]: "ok", urls[1]: "dead", urls[2]: "blocked", urls[3]: "error"}
    sites = [{"id": "g", "name": "Gone", "url": urls[1]}]
    day1 = check_links.merge({}, fresh, "2026-12-01")
    assert check_links.broken(day1, sites) == []
    day2 = check_links.merge(day1, fresh, "2026-12-08")
    assert [b["id"] for b in check_links.broken(day2, sites)] == ["g"]
    assert check_links.classify(None, httpx.ConnectError("[Errno -2] Name or service not known")) == "dead"
