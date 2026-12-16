#!/usr/bin/env python3
"""Bootstrap shim (pre-3.6 installs call this file directly).

The real webapp lives in app/mapper_webapp.py so the user folder only
shows START_HERE.bat. If app/ is missing (old flat-layout install),
download the missing app files from GitHub, then delegate.
"""
import json
import runpy
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_MAIN = ROOT / "app" / "mapper_webapp.py"
RAW = "https://raw.githubusercontent.com/Orochi247/Zoho-Webhook-Mapper-V3/main/"
TREE = ("https://api.github.com/repos/Orochi247/"
        "Zoho-Webhook-Mapper-V3/git/trees/main?recursive=1")


def heal():
    if APP_MAIN.exists():
        return
    try:
        req = urllib.request.Request(TREE, headers={"User-Agent": "Mapper"})
        with urllib.request.urlopen(req, timeout=15) as r:
            tree = json.loads(r.read())
        for item in tree.get("tree", []):
            rel = item.get("path", "")
            if item.get("type") != "blob" or not rel.startswith("app/"):
                continue
            target = ROOT / rel
            if target.exists():
                continue
            req = urllib.request.Request(RAW + rel,
                                         headers={"User-Agent": "Mapper"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            print(f"[webapp] Downloaded missing {rel} from GitHub.")
    except Exception as exc:
        print(f"[webapp] Could not download app files: {exc}")


if __name__ == "__main__":
    heal()
    if not APP_MAIN.exists():
        print("app/mapper_webapp.py is missing and could not be "
              "downloaded. Check your internet connection and retry.")
        raise SystemExit(1)
    sys.argv[0] = str(APP_MAIN)
    runpy.run_path(str(APP_MAIN), run_name="__main__")
