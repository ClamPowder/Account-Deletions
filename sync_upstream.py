#!/usr/bin/env python3
"""Refresh upstream/ from a local clone of jdm-contrib/jdm.

    git clone --depth 1 https://github.com/jdm-contrib/jdm.git /tmp/jdm
    python sync_upstream.py /tmp/jdm
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 1:
        print(__doc__)
        return 2
    clone = Path(argv[0])
    src = clone / "_data" / "sites.json"
    json.loads(src.read_text(encoding="utf-8"))  # refuse to vendor a broken file
    commit, when = subprocess.check_output(["git", "-C", str(clone), "log", "-1", "--format=%H|%cI"],
                                           text=True).strip().split("|")
    shutil.copyfile(src, ROOT / "upstream" / "sites.json")
    meta = {"repo": "https://github.com/jdm-contrib/jdm", "path": "_data/sites.json", "commit": commit,
            "committed_at": when, "license": "MIT"}
    (ROOT / "upstream" / "UPSTREAM.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"upstream at {commit[:12]} ({when})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
