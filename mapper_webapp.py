#!/usr/bin/env python3
"""Local web UI for Zoho Webhook Mapper V3.

Standard library only. Binds to 127.0.0.1, runs webhook_mapper.py as a
subprocess, and turns its two console Enter prompts into web buttons.
The mapper logic is unchanged: the user still clicks Auto-Map Fields and
Save manually in Zoho. No credentials are handled by this webapp.
"""

import argparse
import codecs
import importlib.metadata
import json
import os
import platform
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import zipfile
from io import BytesIO
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
MAPPER = BASE_DIR / "webhook_mapper.py"
RUNS_DIR = BASE_DIR / "runs"
FAILED = BASE_DIR / "failed_rows.txt"
EXTRA = BASE_DIR / "extra_rows.txt"
DOWNLOADS = {"failed_rows.txt": FAILED, "extra_rows.txt": EXTRA}

VERSION_FILE = BASE_DIR / "VERSION"
UPDATE_VERSION_URL = (
    "https://raw.githubusercontent.com/Orochi247/"
    "Zoho-Webhook-Mapper-V3/main/VERSION")
UPDATE_ZIP_URL = (
    "https://codeload.github.com/Orochi247/"
    "Zoho-Webhook-Mapper-V3/zip/refs/heads/main")
# Only these app files are replaced by an update. User data such as
# zoho_profile/, runs/, failed_rows.txt, extra_rows.txt and any local
# keys files are never touched.
UPDATE_FILES = {
    "VERSION", "README.md", "requirements.txt", ".gitignore",
    "mapper_webapp.py", "webhook_mapper.py",
}
UPDATE_PREFIXES = ("docs/", "examples/")


def parse_version(text):
    parts = []
    for piece in str(text).strip().lstrip("v").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


def local_version():
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip() or "0"
    except OSError:
        return "0"


def fetch_latest_version(timeout=6):
    request = urllib.request.Request(
        UPDATE_VERSION_URL, headers={"User-Agent": "ZohoWebhookMapper"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace").strip()


def apply_update_zip(zip_bytes, base_dir=BASE_DIR):
    """Replace allowlisted app files from a GitHub repo ZIP.

    START_HERE.bat is staged as START_HERE.bat.new because Windows batch
    files should not replace themselves while running; the launcher
    swaps it in and restarts. Returns the list of updated paths.
    """
    updated = []
    backup_dir = base_dir / "update_backup"
    with zipfile.ZipFile(BytesIO(zip_bytes)) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            parts = Path(info.filename).parts
            if len(parts) < 2:
                continue
            rel = "/".join(parts[1:])  # strip repo-branch folder
            if rel != "START_HERE.bat" and rel not in UPDATE_FILES \
                    and not rel.startswith(UPDATE_PREFIXES):
                continue
            data = archive.read(info)
            if rel == "START_HERE.bat":
                target = base_dir / "START_HERE.bat.new"
            else:
                target = base_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and rel != "START_HERE.bat":
                backup = backup_dir / rel
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)
            target.write_bytes(data)
            updated.append(rel)
    return updated


def check_for_update(prompt=input):
    """Check GitHub for a newer VERSION; offer to install it.

    Returns 0 always: update problems must never block starting the
    mapper. Offline or declined simply continues with this version.
    """
    if os.environ.get("MAPPER_NO_UPDATE") == "1":
        return 0
    current = local_version()
    try:
        latest = fetch_latest_version()
    except Exception:
        print("Update check skipped (could not reach GitHub).")
        return 0
    if parse_version(latest) <= parse_version(current):
        print(f"Zoho Webhook Mapper {current} is up to date.")
        return 0
    print(f"\nUpdate available: {current} -> {latest}")
    try:
        answer = prompt("Install the update now? [Y/n] ").strip().lower()
    except EOFError:
        answer = "n"
    if answer not in ("", "y", "yes"):
        print("Update skipped. Starting current version.")
        return 0
    print("Downloading update...")
    try:
        request = urllib.request.Request(
            UPDATE_ZIP_URL, headers={"User-Agent": "ZohoWebhookMapper"})
        with urllib.request.urlopen(request, timeout=60) as response:
            zip_bytes = response.read()
        updated = apply_update_zip(zip_bytes)
    except Exception as exc:
        print(f"Update failed ({exc}). Starting current version.")
        return 0
    print(f"Updated {len(updated)} file(s) to version {latest}.")
    print("Your zoho_profile, runs and keys files were not touched.")
    return 0



def is_free_threading(executable=None, version=None, gil_enabled=None):
    """True for free-threaded CPython (e.g. python3.14t.exe).

    Playwright imports on that build but crashes when its driver starts
    (exit 3221225477 / -1073741819), so the webapp must refuse it early.
    Arguments are injectable for testing; defaults inspect this process.
    """
    if executable is None and version is None and gil_enabled is None:
        gil_enabled = (sys._is_gil_enabled()
                       if hasattr(sys, "_is_gil_enabled") else None)
    exe = (executable if executable is not None else sys.executable).lower()
    ver = (version if version is not None else sys.version).lower()
    return (exe.endswith("t.exe") or "free-threading" in ver
            or gil_enabled is False)


FREE_THREADING_MESSAGE = (
    "This webapp is running on a free-threading Python build "
    f"({sys.executable}). Playwright crashes on python3.14t / "
    "free-threading Python when its driver starts (exit code "
    "3221225477 / -1073741819), even though the import succeeds. "
    "Close the webapp, install standard 64-bit Python 3.13 (not the "
    "free-threaded build), then double-click START_HERE.bat again. "
    "It automatically prefers py -3.13, py -3.12, then py -3.11 and "
    "sets up Playwright; run py -0p to see installed Pythons.")

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zoho Webhook Mapper</title>
<script>(function(){try{var t=localStorage.getItem('mapper-theme');
if(t!=='light'&&t!=='dark')t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';
document.documentElement.dataset.theme=t;var b=localStorage.getItem('mapper-bg');document.documentElement.dataset.bg=b||'grid'}catch(e){document.documentElement.dataset.theme='light';document.documentElement.dataset.bg='grid'}})();</script>
<style>
:root{--bg:#F6F9FC;--panel:#FFFFFF;--ink:#17212B;--muted:#5E6B76;--line:#D7E3EE;
--accent:#F26522;--brand:#0B5FA5;--navy:#062B45;--sky:#2FA9E0;--pale:#EAF4FC;
--onaccent:#FFFFFF;--fieldbg:#FFFFFF;--danger:#C81E1E;--logbg:#062B45;--logink:#EAF4FC;
--display:"Inter Tight","Archivo","Space Grotesk","Helvetica Neue",Arial,sans-serif;
--mono:"IBM Plex Mono","Space Mono","JetBrains Mono",ui-monospace,SFMono-Regular,Consolas,monospace}
html[data-theme="dark"]{--bg:#041E30;--panel:#0A2E47;--ink:#EAF4FC;--muted:#A9C2D4;--line:#2A4A63;
--brand:#2FA9E0;--fieldbg:#062B45;--logbg:#031623;--logink:#EAF4FC}
*{box-sizing:border-box;border-radius:0}
body{margin:0;min-height:100vh;background:var(--bg);color:var(--ink);
font:14px/1.55 var(--mono);transition:background-color .25s ease,color .25s ease}
/* futuristic background: blueprint grid, corner glows, HUD rings, scan sweep */
body::before{content:"";position:fixed;inset:0;z-index:-2;pointer-events:none;
background:
radial-gradient(620px 420px at 12% -6%,rgba(47,169,224,.20),transparent 65%),
radial-gradient(560px 400px at 96% 8%,rgba(242,101,34,.14),transparent 65%),
radial-gradient(700px 520px at 50% 115%,rgba(11,95,165,.16),transparent 65%),
linear-gradient(var(--line) 1px,transparent 1px),
linear-gradient(90deg,var(--line) 1px,transparent 1px);
background-size:auto,auto,auto,44px 44px,44px 44px;opacity:.55;
animation:gridDrift 26s linear infinite}
body::after{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;
background:
radial-gradient(circle at 88% 22%,transparent 118px,rgba(47,169,224,.35) 119px,transparent 120px),
radial-gradient(circle at 88% 22%,transparent 168px,rgba(242,101,34,.28) 169px,transparent 170px),
radial-gradient(circle at 6% 82%,transparent 88px,rgba(47,169,224,.30) 89px,transparent 90px),
linear-gradient(180deg,transparent 0,rgba(47,169,224,.10) 50%,transparent 100%);
background-size:auto,auto,auto,100% 240px;background-repeat:no-repeat;
animation:scanSweep 9s ease-in-out infinite alternate}
@keyframes gridDrift{to{background-position:0 0,0 0,0 0,44px 44px,44px 44px}}
@keyframes scanSweep{from{background-position:0 0,0 0,0 0,0 -240px}
to{background-position:0 0,0 0,0 0,0 calc(100vh + 240px)}}
main{position:relative}
/* background variants, chosen next to the theme toggle; Grid HUD is default */
html[data-bg="circuit"] body::before{background:
radial-gradient(circle,rgba(47,169,224,.55) 2px,transparent 3px),
radial-gradient(circle,rgba(242,101,34,.5) 2px,transparent 3px),
linear-gradient(var(--line) 1px,transparent 1px),linear-gradient(90deg,var(--line) 1px,transparent 1px);
background-size:132px 132px,196px 196px,66px 66px,66px 66px;background-position:0 0,66px 66px,0 0,0 0;opacity:.7;animation:none}
html[data-bg="circuit"] body::after{background:radial-gradient(560px 380px at 90% 0,rgba(47,169,224,.18),transparent 65%);animation:none}
html[data-bg="stars"] body::before{background:
radial-gradient(circle,rgba(47,169,224,.8) 1.5px,transparent 2.5px),
radial-gradient(circle,rgba(242,101,34,.7) 1.5px,transparent 2.5px),
radial-gradient(circle,var(--muted) 1px,transparent 2px),
radial-gradient(700px 460px at 50% -10%,rgba(11,95,165,.22),transparent 65%);
background-size:180px 180px,260px 260px,120px 120px,auto;opacity:.8;animation:gridDrift 40s linear infinite}
html[data-bg="stars"] body::after{background:none;animation:none}
html[data-bg="aurora"] body::before{background:
radial-gradient(900px 340px at 15% -5%,rgba(47,169,224,.35),transparent 65%),
radial-gradient(800px 320px at 85% 5%,rgba(242,101,34,.25),transparent 65%),
radial-gradient(900px 420px at 50% 110%,rgba(11,95,165,.30),transparent 65%);
background-size:auto;opacity:.9;animation:auroraMove 12s ease-in-out infinite alternate}
html[data-bg="aurora"] body::after{background:none;animation:none}
@keyframes auroraMove{from{transform:translateX(-2%) scale(1)}to{transform:translateX(2%) scale(1.06)}}
html[data-bg="hex"] body::before{background:
radial-gradient(circle at 50% 50%,transparent 26px,rgba(47,169,224,.35) 27px,transparent 28px),
radial-gradient(circle at 50% 50%,transparent 26px,rgba(242,101,34,.25) 27px,transparent 28px);
background-size:64px 110px,64px 110px;background-position:0 0,32px 55px;opacity:.55;animation:none}
html[data-bg="hex"] body::after{background:radial-gradient(620px 420px at 100% 0,rgba(242,101,34,.14),transparent 65%);animation:none}
html[data-bg="dots"] body::before{background:
radial-gradient(circle,var(--line) 1.5px,transparent 2px),
radial-gradient(620px 420px at 12% -6%,rgba(47,169,224,.18),transparent 65%);
background-size:26px 26px,auto;opacity:.8;animation:none}
html[data-bg="dots"] body::after{background:none;animation:none}
html[data-bg="stripes"] body::before{background:
repeating-linear-gradient(45deg,var(--line) 0 1px,transparent 1px 26px),
radial-gradient(620px 420px at 96% 0,rgba(242,101,34,.16),transparent 65%);
background-size:auto;opacity:.55;animation:stripeMove 18s linear infinite}
html[data-bg="stripes"] body::after{background:none;animation:none}
@keyframes stripeMove{to{background-position:73px 0,0 0}}
html[data-bg="cyber"] body::before{background:
radial-gradient(640px 420px at 8% -8%,rgba(255,0,200,.28),transparent 65%),
radial-gradient(640px 420px at 98% 4%,rgba(0,240,255,.28),transparent 65%),
radial-gradient(760px 480px at 50% 118%,rgba(255,220,0,.18),transparent 65%),
linear-gradient(rgba(255,0,200,.35) 1px,transparent 1px),
linear-gradient(90deg,rgba(0,240,255,.35) 1px,transparent 1px);
background-size:auto,auto,auto,52px 52px,52px 52px;opacity:.75;animation:gridDrift 18s linear infinite}
html[data-bg="cyber"] body::after{background:
repeating-linear-gradient(0deg,rgba(0,240,255,.07) 0 2px,transparent 2px 5px),
linear-gradient(180deg,transparent,rgba(255,0,200,.12),transparent);
background-size:auto,100% 260px;background-repeat:repeat,no-repeat;
animation:scanSweep 6s ease-in-out infinite alternate}
html[data-bg="neon"] body::before{background:
radial-gradient(520px 360px at 15% 10%,rgba(255,0,128,.30),transparent 65%),
radial-gradient(520px 360px at 88% 85%,rgba(0,255,200,.26),transparent 65%),
repeating-linear-gradient(115deg,rgba(255,0,200,.22) 0 2px,transparent 2px 34px),
repeating-linear-gradient(25deg,rgba(0,240,255,.20) 0 2px,transparent 2px 34px);
background-size:auto;opacity:.8;animation:neonPulse 5s ease-in-out infinite alternate}
html[data-bg="neon"] body::after{background:
repeating-linear-gradient(0deg,transparent 0 3px,rgba(255,255,255,.05) 3px 4px);animation:none}
@keyframes neonPulse{from{filter:saturate(1)}to{filter:saturate(1.5) brightness(1.08)}}
#bgSelect{padding:9px 10px;font:700 11px/1 var(--mono);letter-spacing:.08em;text-transform:uppercase;
background:var(--panel);color:var(--brand);border:1px solid var(--brand);cursor:pointer}
#bgSelect:focus-visible{outline:2px solid var(--sky);outline-offset:2px}
.topbar{position:sticky;top:0;z-index:20;background:var(--bg);border-bottom:1px solid var(--line);
transition:background-color .25s ease,border-color .25s ease}
.card,.stepcard,.pill,.drop,.field input,pre,.stepcard .num,.stepcard h2,h1,.eyebrow{
transition:background-color .25s ease,color .25s ease,border-color .25s ease,opacity .3s ease}
.topbar-in{max-width:980px;margin:0 auto;padding:14px 18px;display:flex;align-items:center;
justify-content:space-between;gap:16px}
.brand{display:flex;align-items:center;gap:12px;font:700 13px/1 var(--mono);
letter-spacing:.14em;text-transform:uppercase}
.brand{color:var(--navy)}html[data-theme="dark"] .brand{color:var(--ink)}
.brand:before{content:"";width:14px;height:14px;background:var(--brand);flex:none}
.top-actions{display:flex;align-items:center;gap:12px}
main{max-width:980px;margin:0 auto;padding:44px 18px 56px}
.eyebrow{display:flex;align-items:center;gap:10px;font:700 12px/1 var(--mono);
letter-spacing:.18em;text-transform:uppercase;color:var(--brand)}
.eyebrow:before{content:"";width:10px;height:10px;background:var(--brand);flex:none}
h1{color:var(--navy);font-family:var(--display);font-weight:500;font-size:clamp(42px,7vw,65px);line-height:.95;
letter-spacing:-.03em;text-transform:uppercase;margin:18px 0 0}
html[data-theme="dark"] h1{color:var(--ink)}
.sub{color:var(--muted);margin:18px 0 34px;max-width:700px;text-transform:uppercase;
font-size:12px;letter-spacing:.06em}
.pill{display:inline-flex;align-items:center;gap:8px;padding:8px 12px;border:1px solid var(--line);
background:var(--panel);color:var(--ink);font:700 11px/1 var(--mono);
text-transform:uppercase;letter-spacing:.1em;white-space:nowrap}
.pill:before{content:"";width:8px;height:8px;background:var(--muted)}
.pill.running,.pill.waiting{border-color:var(--accent);color:var(--ink)}
.pill.running:before,.pill.waiting:before{background:var(--accent);animation:pulse 1.4s infinite}
.pill.finished{border-color:var(--ink)}.pill.finished:before{background:var(--accent)}
.pill.failed,.pill.stopped{border-color:var(--danger);color:var(--danger)}
.pill.failed:before,.pill.stopped:before{background:var(--danger)}
@keyframes pulse{50%{opacity:.3}}
#waiting{color:var(--muted);font-size:11px;margin-top:7px;text-align:right;text-transform:uppercase;letter-spacing:.06em}
.card{border:1px solid var(--line);background:var(--panel);padding:0}
.progress{height:8px;border-bottom:1px solid var(--line);background:var(--bg)}
.progress i{display:block;height:100%;width:0;background:var(--accent);transition:width .5s ease}
.flow{display:flex;flex-direction:column}
.stepcard{display:grid;grid-template-columns:64px 1fr;gap:20px;padding:26px;
border-bottom:1px solid var(--line);opacity:.55;position:relative}
.stepcard:last-child{border-bottom:0}
.stepcard .num{display:flex;align-items:center;justify-content:center;width:48px;height:48px;
border:1px solid var(--line);color:var(--muted);font:700 18px/1 var(--mono);background:var(--bg)}
.stepcard h2{color:var(--brand);font-family:var(--display);font-weight:500;font-size:26px;line-height:1;
letter-spacing:-.02em;text-transform:uppercase;margin:4px 0 8px}
.stepcard .how{color:var(--muted);margin:0 0 18px;max-width:680px;font-size:13px}
.stepcard .how b{color:var(--ink)}
.stepcard.active{opacity:1;box-shadow:inset 4px 0 0 var(--accent)}
.stepcard.active .num{background:var(--accent);border-color:var(--accent);color:var(--onaccent);
animation:numPulse 1.8s ease-in-out infinite}
.stepcard.done{opacity:.9}
/* Stop must never be dimmed by its step card */
.stepcard:has(#stopBtn){opacity:1}
.stepcard.done .num{background:var(--brand);border-color:var(--brand);color:#FFFFFF;
animation:numPop .38s cubic-bezier(.2,1.6,.4,1)}
@keyframes numPulse{0%,100%{box-shadow:0 0 0 0 rgba(242,101,34,.45)}
50%{box-shadow:0 0 0 9px rgba(242,101,34,0)}}
@keyframes numPop{0%{transform:scale(.6)}60%{transform:scale(1.18)}100%{transform:scale(1)}}
.stepcard.hero{padding:34px 26px;background:var(--pale)}html[data-theme="dark"] .stepcard.hero{background:var(--panel)}
.stepcard.hero h2{font-size:32px}
label{display:block;font-weight:700;margin:18px 0 8px;text-transform:uppercase;
font-size:11px;letter-spacing:.12em}
.field{position:relative;margin-top:14px}
/* HUD corner brackets that extend on focus */
.field:before,.field:after{content:"";position:absolute;width:18px;height:18px;z-index:2;
pointer-events:none;transition:width .3s cubic-bezier(.2,.9,.3,1.3),height .3s cubic-bezier(.2,.9,.3,1.3),border-color .25s ease}
.field:before{left:-7px;top:-7px;border-left:2px solid var(--brand);border-top:2px solid var(--brand)}
.field:after{right:-7px;bottom:-7px;border-right:2px solid var(--brand);border-bottom:2px solid var(--brand)}
.field:focus-within:before,.field:focus-within:after{width:34px;height:34px;border-color:var(--accent)}
.field label{position:absolute;left:0;top:-11px;margin:0;padding:3px 10px;background:var(--accent);
color:var(--onaccent);font-size:11px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;pointer-events:none;
z-index:3;transition:transform .25s cubic-bezier(.2,.9,.3,1.4),background-color .25s ease,filter .25s ease}
.field:focus-within label{transform:translateX(8px);background:var(--brand);
filter:drop-shadow(0 3px 8px rgba(11,95,165,.5))}
.field input{width:100%;padding:24px 44px 18px 16px;border:2px solid var(--accent);
background:var(--fieldbg);color:var(--ink);font:700 18px/1.35 var(--mono);outline:none;
caret-color:var(--accent);transition:border-color .25s ease,box-shadow .25s ease}
.field input::placeholder{color:var(--muted);font-weight:400;transition:opacity .25s ease,transform .25s ease}
.field input:focus{border-color:var(--accent);animation:urlBreathe 1.9s ease-in-out infinite}
.field input:focus::placeholder{opacity:.35;transform:translateX(6px)}
@keyframes urlBreathe{0%,100%{box-shadow:0 0 0 2px rgba(242,101,34,.25),0 0 10px rgba(242,101,34,.18)}
50%{box-shadow:0 0 0 4px rgba(242,101,34,.45),0 0 24px rgba(242,101,34,.42)}}
/* scanning underline sweep while focused */
.field .scan{position:absolute;left:0;right:0;bottom:0;height:3px;overflow:hidden;pointer-events:none;z-index:2}
.field .scan:before{content:"";position:absolute;top:0;bottom:0;left:-30%;width:30%;
background:linear-gradient(90deg,transparent,var(--sky),var(--accent),transparent);opacity:0}
.field:focus-within .scan:before{opacity:1;animation:urlScan 1.5s ease-in-out infinite}
@keyframes urlScan{0%{left:-30%}100%{left:105%}}
/* valid URL: brand-blue border + check pop */
.field.valid input{border-color:var(--brand)}
.field.valid:focus-within input{animation:none;box-shadow:0 0 0 3px rgba(47,169,224,.35),0 0 18px rgba(47,169,224,.3)}
.field .urlcheck{position:absolute;right:14px;top:50%;transform:translateY(-50%) scale(0);
width:26px;height:26px;display:flex;align-items:center;justify-content:center;
background:var(--brand);color:#fff;font:700 15px/1 var(--mono);pointer-events:none;z-index:3;
clip-path:polygon(7px 0,100% 0,100% calc(100% - 7px),calc(100% - 7px) 100%,0 100%,0 7px)}
.field.valid .urlcheck{animation:checkPop .38s cubic-bezier(.2,1.6,.4,1) forwards}
@keyframes checkPop{0%{transform:translateY(-50%) scale(0) rotate(-30deg)}
60%{transform:translateY(-50%) scale(1.25) rotate(6deg)}
100%{transform:translateY(-50%) scale(1) rotate(0)}}
.field.invalid input{border-color:var(--danger);outline-color:var(--danger);
animation:shake .28s ease,redGlow .6s ease}
@keyframes redGlow{0%,100%{box-shadow:0 0 0 0 rgba(200,30,30,0)}
35%{box-shadow:0 0 0 4px rgba(200,30,30,.4),0 0 22px rgba(200,30,30,.45)}}
@keyframes shake{25%{transform:translateX(-3px)}75%{transform:translateX(3px)}}
.urlhelp{color:var(--muted);font-size:12px;margin:14px 0 0;text-transform:uppercase;letter-spacing:.04em}
.urlhelp b{color:var(--ink)}
input[type=number]{width:100%;padding:12px 2px;border:0;border-bottom:1px solid var(--line);
background-color:transparent;color:var(--ink);font:inherit;outline:none;caret-color:var(--accent);
background-image:linear-gradient(var(--accent),var(--accent));
background-repeat:no-repeat;background-position:left bottom;background-size:0% 2px;
transition:background-size .35s cubic-bezier(.65,0,.25,1),border-color .2s ease}
input[type=number]:hover{border-bottom-color:var(--sky)}
input[type=number]:focus{background-size:100% 2px;border-bottom-color:transparent}
.grid>div label{transition:color .2s ease,transform .2s ease}
.grid>div:focus-within label{color:var(--accent);transform:translateX(4px)}
.drop{position:relative;border:1px dashed var(--line);padding:28px 22px;text-align:center;
background-color:var(--bg);cursor:pointer;text-transform:uppercase;letter-spacing:.06em;
transition:background-color .25s ease,border-color .25s ease}
.drop strong{display:block;font-size:15px;transition:transform .25s cubic-bezier(.2,.9,.3,1.4)}
.drop span{color:var(--muted);font-size:11px;display:block;transition:transform .25s ease,opacity .25s ease}
/* marching-ants dashed border on hover / drag-over / focus */
.drop:hover,.drop.drag,.drop:focus{border-color:transparent;outline:none;background-color:var(--pale);
background-image:repeating-linear-gradient(90deg,var(--accent) 0 10px,transparent 10px 20px),
repeating-linear-gradient(90deg,var(--accent) 0 10px,transparent 10px 20px),
repeating-linear-gradient(0deg,var(--accent) 0 10px,transparent 10px 20px),
repeating-linear-gradient(0deg,var(--accent) 0 10px,transparent 10px 20px);
background-size:calc(100% + 20px) 2px,calc(100% + 20px) 2px,2px calc(100% + 20px),2px calc(100% + 20px);
background-position:0 0,0 100%,0 0,100% 0;background-repeat:repeat-x,repeat-x,repeat-y,repeat-y;
animation:marchingAnts .7s linear infinite}
html[data-theme="dark"] .drop:hover,html[data-theme="dark"] .drop.drag,
html[data-theme="dark"] .drop:focus{background-color:var(--fieldbg)}
@keyframes marchingAnts{to{background-position:20px 0,-20px 100%,0 -20px,100% 20px}}
.drop.drag strong{transform:translateY(-4px) scale(1.06);color:var(--accent)}
.drop.drag span{transform:translateY(2px);opacity:.75}
.drop.has-file{border:2px solid var(--brand);background-image:none;animation:none}
.drop.has-file strong:before{content:"✓ ";color:var(--brand);display:inline-block;
animation:checkPop2 .38s cubic-bezier(.2,1.6,.4,1)}
@keyframes checkPop2{0%{transform:scale(0) rotate(-30deg)}60%{transform:scale(1.5) rotate(8deg)}
100%{transform:scale(1) rotate(0)}}
.drop.invalid{border-color:var(--danger);animation:shake .28s ease,redGlow .6s ease}
details{margin-top:20px;border-top:1px solid var(--line);padding-top:14px}
summary{cursor:pointer;font-weight:700;text-transform:uppercase;font-size:11px;letter-spacing:.12em}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.check{display:flex;align-items:center;gap:9px;margin-top:16px;font-weight:700}
input[type=checkbox]{appearance:none;-webkit-appearance:none;width:19px;height:19px;flex:none;
margin:0;border:2px solid var(--brand);background-color:transparent;cursor:pointer;position:relative;
background-image:linear-gradient(var(--accent),var(--accent));
background-repeat:no-repeat;background-position:left center;background-size:0% 100%;
transition:background-size .28s cubic-bezier(.65,0,.25,1),border-color .2s ease,transform .15s ease}
input[type=checkbox]:hover{border-color:var(--sky);transform:scale(1.12)}
input[type=checkbox]:active{transform:scale(.92)}
input[type=checkbox]:checked{background-size:100% 100%;border-color:var(--accent)}
input[type=checkbox]:checked:after{content:"";position:absolute;left:5px;top:1px;width:5px;height:10px;
border:solid #fff;border-width:0 3px 3px 0;transform:rotate(45deg);animation:checkDraw .3s ease}
@keyframes checkDraw{from{clip-path:inset(0 0 100% 0);opacity:0}to{clip-path:inset(0 0 0 0);opacity:1}}
input[type=checkbox]:focus-visible{outline:2px solid var(--sky);outline-offset:2px}
.actions{display:flex;flex-wrap:wrap;gap:12px}
button{position:relative;overflow:hidden;border:0;padding:14px 22px;
font:700 13px/1 var(--mono);letter-spacing:.08em;text-transform:uppercase;cursor:pointer;
background:var(--accent);color:var(--onaccent);
clip-path:polygon(12px 0,100% 0,100% calc(100% - 12px),calc(100% - 12px) 100%,0 100%,0 12px);
transition:transform .18s cubic-bezier(.2,.9,.3,1.4),filter .18s ease,
background-color .18s ease,color .18s ease,letter-spacing .18s ease,opacity .18s ease}
button.big{padding:18px 28px;font-size:15px}
/* futuristic light-sweep across primary buttons */
button:not(.secondary):not(.danger)::after{content:"";position:absolute;top:0;bottom:0;left:-70%;
width:45%;pointer-events:none;transform:skewX(-22deg);
background:linear-gradient(90deg,transparent,rgba(255,255,255,.55),transparent);
transition:left .55s ease}
button:not(.secondary):not(.danger):hover:not(:disabled)::after{left:125%}
button:hover:not(:disabled){background:var(--navy);color:#FFFFFF;letter-spacing:.13em;
transform:translateY(-2px);filter:drop-shadow(0 6px 14px rgba(242,101,34,.45))}
button:active:not(:disabled){transform:translateY(0) scale(.96);
filter:drop-shadow(0 2px 6px rgba(242,101,34,.5))}
button:focus-visible{outline:2px solid var(--sky);outline-offset:3px;
filter:drop-shadow(0 0 0 3px rgba(47,169,224,.55))}
/* secondary: brand-blue fill sweeps in from the left */
button.secondary{background-color:transparent;color:var(--brand);border:1px solid var(--brand);
background-image:linear-gradient(var(--brand),var(--brand));
background-repeat:no-repeat;background-position:left center;background-size:0% 100%;
transition:background-size .32s cubic-bezier(.65,0,.25,1),color .22s ease,
transform .18s cubic-bezier(.2,.9,.3,1.4),filter .18s ease,letter-spacing .18s ease,
border-color .18s ease,opacity .18s ease}
button.secondary:hover:not(:disabled){background-size:100% 100%;color:#FFFFFF;
border-color:var(--sky);filter:drop-shadow(0 6px 14px rgba(11,95,165,.4))}
button.danger{background-color:rgba(255,59,48,.12);color:#FF6B5E;border:1px solid #FF5A4E;opacity:1;
cursor:pointer;filter:drop-shadow(0 0 10px rgba(255,59,48,.55));
isolation:isolate;
transition:transform .18s ease,
filter .18s ease,letter-spacing .18s ease,opacity .18s ease}
button.danger::before{content:"";position:absolute;inset:0;z-index:1;background:#E0231A;
transform:scaleX(0);transform-origin:left center;pointer-events:none;
transition:transform .32s cubic-bezier(.65,0,.25,1)}
button.danger:hover::before{transform:scaleX(1)}
button.danger span{position:relative;z-index:2}
button.danger::after{content:"";position:absolute;top:0;bottom:0;left:-70%;width:45%;z-index:3;
pointer-events:none;transform:skewX(-22deg);
background:linear-gradient(90deg,transparent,rgba(255,255,255,.6),transparent);
transition:left .55s ease}
button.danger:hover{background-color:rgba(255,59,48,.12);color:#FFFFFF;
filter:drop-shadow(0 8px 18px rgba(255,59,48,.85))}
button.danger::after{display:none}
button.danger:active{transform:scale(1.07)}
/* while mapping (enabled): pulsing red glow, stronger on hover */
button.danger:not(:disabled){animation:stopGlow 1.4s ease-in-out infinite}
button.danger:not(:disabled):hover{animation:none;background-color:rgba(255,59,48,.12);
filter:drop-shadow(0 0 22px rgba(255,59,48,1)) drop-shadow(0 8px 18px rgba(255,59,48,.8))}
@keyframes stopGlow{0%,100%{filter:drop-shadow(0 0 6px rgba(255,59,48,.55))}
50%{filter:drop-shadow(0 0 18px rgba(255,59,48,.95)) brightness(1.08)}}
button.danger:disabled{opacity:1;cursor:pointer}
button:disabled{opacity:.35;cursor:not-allowed}
/* next action: pulsing glow + scanning line so the eye finds it */
button.next{background:var(--accent);color:var(--onaccent);border-color:var(--accent);
animation:nextGlow 1.6s ease-in-out infinite}
button.next::before{content:"";position:absolute;top:0;bottom:0;left:-15%;width:10%;
pointer-events:none;transform:skewX(-22deg);
background:linear-gradient(90deg,transparent,rgba(255,255,255,.65),transparent);
animation:scanLine 1.6s ease-in-out infinite}
@keyframes nextGlow{0%,100%{filter:drop-shadow(0 0 2px rgba(242,101,34,.35));transform:scale(1)}
50%{filter:drop-shadow(0 0 16px rgba(242,101,34,.85));transform:scale(1.03)}}
@keyframes scanLine{0%{left:-15%}55%,100%{left:115%}}
/* start button while running: animated sheen stripes */
button.running-fill{opacity:.85;color:#FFFFFF;
background-image:repeating-linear-gradient(115deg,var(--accent) 0 16px,#FF8A4D 16px 32px);
background-size:200% 100%;animation:sheenStripes 1.1s linear infinite}
@keyframes sheenStripes{to{background-position:-64px 0}}
#themeToggle{padding:10px 16px;font-size:11px;transform-style:preserve-3d}
#themeToggle.flip{animation:themeFlip .45s cubic-bezier(.3,1.4,.4,1)}
@keyframes themeFlip{0%{transform:rotateX(0)}50%{transform:rotateX(90deg) scale(1.06)}
100%{transform:rotateX(0)}}
#message{min-height:22px;margin:0;padding:0 26px;color:var(--danger);font-weight:700;text-transform:uppercase;font-size:12px}
#message:not(:empty){padding-top:18px}
#downloads{margin:0;padding:0 26px}
#downloads a{color:var(--brand);font-weight:700;text-transform:uppercase;font-size:12px}
.loghead{display:flex;align-items:center;justify-content:space-between;margin:0;
padding:22px 26px 12px;border-top:1px solid var(--line)}
.loghead h2{color:var(--brand);font-family:var(--display);font-weight:500;font-size:20px;margin:0;
letter-spacing:-.02em;text-transform:uppercase}
.auto{margin:0;display:flex;gap:7px;align-items:center;font-size:11px;color:var(--muted)}
.logwrap{padding:0 26px 26px}
pre{height:340px;overflow:auto;margin:0;background:var(--logbg);color:var(--logink);
border:1px solid var(--line);padding:16px;white-space:pre-wrap;word-break:break-word;
font:13px/1.55 var(--mono)}
.hint{color:var(--muted);font-size:12px;margin:16px 0 0;text-transform:uppercase;letter-spacing:.04em}
@media(max-width:680px){main{padding-top:28px}.topbar-in{align-items:flex-start}
.brand{font-size:11px}.grid{grid-template-columns:1fr}
.stepcard{grid-template-columns:44px 1fr;gap:14px;padding:20px 16px}
.stepcard .num{width:40px;height:40px;font-size:15px}
.stepcard h2{font-size:21px}.stepcard.hero h2{font-size:24px}
.field input{font-size:14px;padding:22px 12px 16px}
.loghead,.logwrap{padding-left:16px;padding-right:16px}#message,#downloads{padding-left:16px;padding-right:16px}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}
.field.valid .urlcheck{transform:translateY(-50%) scale(1)}}
</style></head><body>
<header class="topbar"><div class="topbar-in">
<div class="brand">Zoho Webhook Mapper</div>
<div class="top-actions"><span id="status" class="pill idle">idle</span>
<button id="themeToggle" class="secondary" type="button" aria-label="Switch colour theme">Dark</button>
<select id="bgSelect" aria-label="Background style">
<option value="grid">Grid HUD</option><option value="circuit">Circuit</option>
<option value="stars">Starfield</option><option value="aurora">Aurora</option>
<option value="hex">Hex mesh</option><option value="dots">Dot matrix</option>
<option value="stripes">Stripes</option><option value="cyber">Cyberpunk</option>
<option value="neon">Neon glitch</option></select></div>
</div></header>
<main>
<div class="eyebrow">Automation · Zoho Forms</div><h1>Zoho Webhook<br>Mapper</h1>
<p class="sub">Follow the steps in order: paste the Integrate URL, add keys.json, start the mapper, click Auto-Map in Zoho, then come back here and continue. You still click Auto-Map and Save in Zoho yourself.</p>
<div id="waiting"></div>
<section class="card">
<div class="progress"><i id="progressBar"></i></div>
<div class="flow">

<div class="stepcard hero" id="stepUrl"><div class="num">1</div><div>
<h2>Paste the Zoho Integrate URL</h2>
<p class="how">This is the page the mapper opens and rewrites. Copy it from Zoho first, then paste it here.</p>
<div class="field"><input id="url" type="url" placeholder="https://forms.zoho.com/.../integrate" autocomplete="off">
<label for="url">Zoho Integrate URL</label><i class="scan"></i><span class="urlcheck">✓</span></div>
<p class="urlhelp">Where to get it: open your form in <b>Zoho Forms</b> → <b>Integrate</b> tab → <b>Webhook</b>, then copy that page&rsquo;s URL from the browser address bar.</p>
</div></div>

<div class="stepcard" id="stepKeys"><div class="num">2</div><div>
<h2>Add the keys JSON</h2>
<p class="how">Drop the <b>keys.json</b> for this form — the parameter-name / Zoho-field pairs, in the order the output should follow.</p>
<div id="drop" class="drop" role="button" tabindex="0">
<strong id="dropTitle">Drop keys.json here</strong><span id="dropHint">or click to choose a file</span></div>
<input id="keys" type="file" accept=".json,application/json" hidden>
</div></div>

<div class="stepcard" id="stepStart"><div class="num">3</div><div>
<h2>Start the mapper</h2>
<p class="how">A Chrome window opens on the Integrate page. Log in to Zoho there if it asks, and leave that window open.</p>
<div class="actions"><button id="startBtn" class="big">Start mapper</button></div>
<details><summary>Advanced</summary><div class="grid">
<div><label for="start">Start row</label><input id="start" type="number" min="0" step="1" placeholder="0"></div>
<div><label for="limit">Row limit</label><input id="limit" type="number" min="1" step="1" placeholder="All rows"></div></div>
<label class="check"><input id="nostandard" type="checkbox"> No standard fields</label></details>
</div></div>

<div class="stepcard" id="stepAutomap"><div class="num">4</div><div>
<h2>Click Auto-Map in Zoho</h2>
<p class="how">Switch to the <b>Zoho window</b> that opened and click <b>Auto-Map Fields</b> on the webhook. Wait until Zoho finishes filling the rows.</p>
</div></div>

<div class="stepcard" id="stepContinue"><div class="num">5</div><div>
<h2>Come back here and continue</h2>
<p class="how">Return to this mapper page and click the button below. The mapper then rewrites every row from your keys.json, in order.</p>
<div class="actions"><button id="automapBtn" class="secondary big" disabled>Auto-Map done — continue</button></div>
</div></div>

<div class="stepcard" id="stepReview"><div class="num">6</div><div>
<h2>Review, then Save in Zoho</h2>
<p class="how">When the log says it is done, check the rows in Zoho and click <b>Save</b> there yourself. Then close the run here.</p>
<div class="actions">
<button id="savedBtn" class="secondary big" disabled>Saved — close</button>
<button id="stopBtn" class="danger" disabled><span>Stop</span></button></div>
</div></div>

</div>
<p id="message"></p><p id="downloads"></p>
<div class="loghead"><h2>Live log</h2>
<label class="auto"><input id="autoscroll" type="checkbox" checked> Auto-scroll</label></div>
<div class="logwrap"><pre id="log"></pre>
<p class="hint">First run on a form? Set row limit to 5 in Advanced (step 3), review Zoho, then run the full file.</p></div>
</section></main>
<script>
const $=id=>document.getElementById(id);
function applyThemeLabel(){$('themeToggle').textContent=
 document.documentElement.dataset.theme==='dark'?'Light':'Dark'}
$('themeToggle').onclick=()=>{const next=
 document.documentElement.dataset.theme==='dark'?'light':'dark';
 const btn=$('themeToggle');btn.classList.remove('flip');void btn.offsetWidth;
 btn.classList.add('flip');
 setTimeout(()=>{document.documentElement.dataset.theme=next;
  try{localStorage.setItem('mapper-theme',next)}catch(e){}
  applyThemeLabel()},160);
 btn.addEventListener('animationend',()=>btn.classList.remove('flip'),{once:true})};
applyThemeLabel();
$('bgSelect').value=document.documentElement.dataset.bg||'grid';
$('bgSelect').onchange=()=>{document.documentElement.dataset.bg=$('bgSelect').value;
 try{localStorage.setItem('mapper-bg',$('bgSelect').value)}catch(e){}};
let logOffset=0,state='idle',waitingFor='',selectedFile=null;
async function api(path,opts){const r=await fetch(path,opts);let d={};try{d=await r.json()}catch(e){}
 if(!r.ok)throw new Error(d.error||('Request failed: '+r.status));return d}
function updateSteps(){const hasUrl=!!$('url').value.trim(),hasKeys=!!selectedFile;
 const active=state==='running'||state==='waiting',done=state==='finished';
 const waitAutomap=waitingFor==='Auto-Map Fields',waitSave=waitingFor==='manual Save';
 const marks=[
  {done:hasUrl||active||done,active:!hasUrl&&!active&&!done},
  {done:hasKeys||active||done,active:hasUrl&&!hasKeys&&!active&&!done},
  {done:active||done,active:hasUrl&&hasKeys&&!active&&!done},
  {done:waitSave||done,active:active&&!waitSave},
  {done:waitSave||done,active:waitAutomap},
  {done:done,active:waitSave}];
 ['stepUrl','stepKeys','stepStart','stepAutomap','stepContinue','stepReview'].forEach((id,i)=>{
  $(id).classList.toggle('done',marks[i].done&&!marks[i].active);
  $(id).classList.toggle('active',marks[i].active)});
 $('progressBar').style.width=(marks.filter(m=>m.done).length/6*100)+'%';
 $('startBtn').classList.toggle('running-fill',active)}
function setFile(file){selectedFile=file||null;const drop=$('drop');
 drop.classList.toggle('has-file',!!file);drop.classList.remove('invalid');
 $('dropTitle').textContent=file?file.name:'Drop keys.json here';
 $('dropHint').textContent=file?'Ready — click or drop to replace':'or click to choose a file';updateSteps()}
function urlValid(){try{const u=new URL($('url').value.trim());
 return u.protocol==='http:'||u.protocol==='https:'}catch(e){return false}}
$('url').addEventListener('input',()=>{const f=$('url').closest('.field');
 f.classList.remove('invalid');f.classList.toggle('valid',urlValid());updateSteps()});
$('drop').onclick=()=>$('keys').click();
$('drop').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('keys').click()}};
$('keys').onchange=()=>setFile($('keys').files[0]);
for(const ev of ['dragenter','dragover'])$('drop').addEventListener(ev,e=>{e.preventDefault();$('drop').classList.add('drag')});
for(const ev of ['dragleave','drop'])$('drop').addEventListener(ev,e=>{e.preventDefault();$('drop').classList.remove('drag')});
$('drop').addEventListener('drop',e=>setFile(e.dataTransfer.files[0]));
function setButtons(){const active=state==='running'||state==='waiting';
 $('startBtn').disabled=active;$('automapBtn').disabled=!active;
 $('savedBtn').disabled=!active;$('stopBtn').disabled=!active;
 $('automapBtn').classList.toggle('next',waitingFor==='Auto-Map Fields');
 $('savedBtn').classList.toggle('next',waitingFor==='manual Save');updateSteps()}
async function poll(){try{const s=await api('/api/status');state=s.state;waitingFor=s.waiting_for||'';
 const pill=$('status');pill.textContent=state;pill.className='pill '+state;
 $('waiting').textContent=waitingFor?('Waiting: '+waitingFor):'';
 if(s.message)$('message').textContent=s.message;
 const l=await api('/api/log?offset='+logOffset);
 if(l.reset){$('log').textContent='';logOffset=0}
 if(l.text){$('log').textContent+=l.text;logOffset=l.next_offset;
  if($('autoscroll').checked)$('log').scrollTop=$('log').scrollHeight}
 $('downloads').innerHTML=s.downloads.length?
  'Downloads: '+s.downloads.map(n=>`<a href="/download/${n}">${n}</a>`).join(' &nbsp; '):'';
 setButtons()}catch(e){$('message').textContent=e.message}}
$('startBtn').onclick=async()=>{$('message').textContent='';
 if(!$('url').value.trim()){$('url').closest('.field').classList.add('invalid');
  $('message').textContent='Step 1: paste the Zoho Integrate URL.';$('url').focus();return}
 if(!selectedFile){$('drop').classList.add('invalid');
  $('message').textContent='Step 2: add a keys.json file.';return}
 try{const text=await selectedFile.text();logOffset=0;$('log').textContent='';
 await api('/api/start',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({url:$('url').value.trim(),keys_name:selectedFile.name,keys_text:text,
 start:$('start').value,limit:$('limit').value,no_standard:$('nostandard').checked})});
 poll()}catch(e){$('message').textContent=e.message}};
async function sendEnter(){try{$('message').textContent='';await api('/api/continue',{method:'POST'});poll()}
 catch(e){$('message').textContent=e.message}}
$('automapBtn').onclick=sendEnter;$('savedBtn').onclick=sendEnter;
$('stopBtn').onclick=async()=>{try{await api('/api/stop',{method:'POST'});poll()}
 catch(e){$('message').textContent=e.message}};
updateSteps();poll();setInterval(poll,500);
</script></body></html>"""


class RunManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.state = "idle"  # idle/running/waiting/finished/failed/stopped
        self.waiting_for = None
        self.log_parts = []
        self.log_len = 0
        self.run_id = None
        self.run_dir = None
        self.exit_code = None
        self.stopped = False
        self.continues_sent = 0
        self.message = None
        self.preflight_ok = None

    def snapshot(self):
        with self.lock:
            return {
                "state": self.state,
                "waiting_for": self.waiting_for,
                "run_id": self.run_id,
                "exit_code": self.exit_code,
                "message": self.message,
                "preflight_ok": self.preflight_ok,
                "python_executable": sys.executable,
                "free_threading": is_free_threading(),
                "downloads": [n for n, p in DOWNLOADS.items() if p.exists()],
            }

    def log_since(self, offset):
        with self.lock:
            text = "".join(self.log_parts)
            reset = offset > len(text)
            if reset:
                offset = 0
            return {"text": text[offset:], "next_offset": len(text),
                    "reset": reset}

    def _append_log(self, text):
        if not text:
            return
        with self.lock:
            self.log_parts.append(text)
            self.log_len += len(text)
            if "click 'Auto-Map Fields'" in text:
                self.state = "waiting"
                self.waiting_for = "Auto-Map Fields"
            elif "SAVE the webhook manually" in text:
                self.state = "waiting"
                self.waiting_for = "manual Save"
        if self.run_dir:
            try:
                with (self.run_dir / "mapper.log").open(
                        "a", encoding="utf-8") as f:
                    f.write(text)
            except OSError:
                pass

    def _preflight_playwright(self):
        """Check Playwright imports in this interpreter; never install."""
        code = ("from playwright.sync_api import sync_playwright; "
                "print('Playwright import OK')")
        try:
            result = subprocess.run(
                [sys.executable, "-c", code], capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=30)
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"
        detail = (result.stdout + result.stderr).strip()
        return result.returncode == 0, detail

    def start(self, url, keys_name, keys_text, start, limit, no_standard):
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                raise ValueError("A mapper run is already active.")
            self.state = "running"
            self.waiting_for = None
            self.log_parts = []
            self.log_len = 0
            self.exit_code = None
            self.stopped = False
            self.continues_sent = 0
            self.message = None
            self.preflight_ok = None
            self.run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
            self.run_dir = RUNS_DIR / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        if is_free_threading():
            with self.lock:
                self.preflight_ok = False
                self.state = "failed"
                self.message = FREE_THREADING_MESSAGE
            self._append_log("[webapp] " + FREE_THREADING_MESSAGE + "\n")
            return self.snapshot()
        self._append_log("Checking Playwright import...\n")
        preflight_ok, preflight_detail = self._preflight_playwright()
        with self.lock:
            self.preflight_ok = preflight_ok
        if not preflight_ok:
            message = (
                "Playwright/greenlet install is broken for this Python "
                f"({sys.executable}). Close the webapp and double-click "
                "START_HERE.bat again; it will repair the setup before "
                "starting.")
            with self.lock:
                self.state = "failed"
                self.message = message
            detail_lines = preflight_detail.splitlines()[-8:]
            self._append_log(
                "[webapp] " + message + "\n"
                "[webapp] Import check output:\n"
                + "\n".join(detail_lines) + "\n")
            return self.snapshot()
        self._append_log("Playwright import OK.\n")
        safe_name = Path(keys_name or "keys.json").name or "keys.json"
        if not safe_name.lower().endswith(".json"):
            safe_name += ".json"
        keys_path = self.run_dir / safe_name
        keys_path.write_text(keys_text, encoding="utf-8")
        for output in DOWNLOADS.values():
            try:
                output.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass
        cmd = [sys.executable, "-u", str(MAPPER), str(keys_path),
               "--url", url]
        if start:
            cmd += ["--start", str(start)]
        if limit:
            cmd += ["--limit", str(limit)]
        if no_standard:
            cmd.append("--no-standard")
        env = dict(os.environ, PYTHONUNBUFFERED="1",
                   PYTHONIOENCODING="utf-8")
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(BASE_DIR), stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env=env, **kwargs)
        except Exception:
            with self.lock:
                self.state = "failed"
            raise
        with self.lock:
            self.proc = proc
        self._append_log("Starting mapper...\n")
        threading.Thread(target=self._reader, args=(proc,),
                         daemon=True).start()
        threading.Thread(target=self._waiter, args=(proc,),
                         daemon=True).start()
        return self.snapshot()

    def _reader(self, proc):
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            while True:
                chunk = proc.stdout.read1(4096) if proc.stdout else b""
                if not chunk:
                    break
                self._append_log(decoder.decode(chunk))
            tail = decoder.decode(b"", final=True)
            if tail:
                self._append_log(tail)
        except Exception as exc:  # keep webapp alive if pipe breaks
            self._append_log(f"\n[webapp] Log reader stopped: {exc}\n")

    def _waiter(self, proc):
        code = proc.wait()
        crash = code in (3221225477, -1073741819)  # 0xC0000005
        with self.lock:
            self.exit_code = code
            self.waiting_for = None
            if self.stopped:
                self.state = "stopped"
            elif code == 0:
                self.state = "finished"
            else:
                self.state = "failed"
                if crash:
                    self.message = (
                        "Mapper crashed with exit code 3221225477 "
                        "(0xC0000005 access violation) during browser "
                        "launch. First check for free-threading Python "
                        "(python3.14t.exe): run py -0p and use standard "
                        "64-bit Python 3.13 via START_HERE.bat. Otherwise "
                        "close Chrome, rename zoho_profile to "
                        "zoho_profile_old, retry with limit 5, and run "
                        "START_HERE.bat diagnose.")
        self._append_log(f"\n[webapp] Mapper exited with code {code}.\n")
        if crash and not self.stopped:
            self._append_log(
                "[webapp] Exit code 3221225477 is 0xC0000005 (access "
                "violation): a native Chrome/Playwright crash during "
                "browser launch, before Auto-Map. Try in order:\n"
                "[webapp] 1. Check the Python build: python3.14t.exe / "
                "free-threading Python crashes Playwright at driver "
                "start. Run py -0p; install/use standard 64-bit "
                "Python 3.13 (not free-threaded), then double-click "
                "START_HERE.bat (it prefers py -3.13, py -3.12, "
                "py -3.11 and repairs setup).\n"
                "[webapp] 2. Close all Chrome windows.\n"
                "[webapp] 3. Rename the zoho_profile folder beside the "
                "webapp to zoho_profile_old (do not delete it yet; you "
                "will need to log in to Zoho again).\n"
                "[webapp] 4. Retry the mapper with a row limit of 5.\n"
                "[webapp] 5. If it still crashes, run "
                "START_HERE.bat diagnose and share its whole output. "
                "The webapp does not delete profiles automatically.\n")

    def continue_run(self):
        with self.lock:
            proc = self.proc
            if proc is None or proc.poll() is not None:
                raise ValueError("No mapper run is waiting.")
            self.continues_sent += 1
            self.state = "running"
            self.waiting_for = None
        try:
            proc.stdin.write(b"\n")
            proc.stdin.flush()
        except Exception as exc:
            raise ValueError(f"Could not send Enter to mapper: {exc}")
        return self.snapshot()

    def stop(self):
        with self.lock:
            proc = self.proc
            if proc is None or proc.poll() is not None:
                raise ValueError("No mapper run is active.")
            self.stopped = True
            self.state = "stopped"
            self.waiting_for = None
        self._append_log("\n[webapp] Stopping mapper...\n")
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=10, check=False)
            else:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        return self.snapshot()


MANAGER = RunManager()
if is_free_threading():
    MANAGER.message = FREE_THREADING_MESSAGE
    MANAGER.preflight_ok = False


def validate_payload(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid request.")
    url = str(data.get("url") or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Enter a valid http/https Zoho Integrate URL.")
    keys_text = data.get("keys_text")
    if not isinstance(keys_text, str) or not keys_text.strip():
        raise ValueError("Choose a keys.json file.")
    try:
        keys = json.loads(keys_text.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"keys.json is not valid JSON: {exc}")
    if isinstance(keys, dict) and isinstance(keys.get("sections"), list):
        count = sum(len(s.get("fields", [])) for s in keys["sections"]
                    if isinstance(s, dict))
    elif isinstance(keys, list) and keys and all(
            isinstance(x, dict) for x in keys):
        if not any(x.get("parameter_name") or x.get("parameter") or
                   x.get("name") for x in keys):
            raise ValueError("Pairs JSON needs parameter_name fields.")
        count = len(keys)
    elif isinstance(keys, list) and keys and all(
            isinstance(x, str) for x in keys):
        count = len(keys)
    elif isinstance(keys, dict) and keys:
        count = len(keys)
    else:
        raise ValueError(
            "keys.json must be a pairs list, master JSON, object, or list.")
    if count == 0:
        raise ValueError("keys.json contains no fields.")

    def optional_int(name, minimum):
        raw = data.get(name)
        if raw in (None, ""):
            return None
        try:
            value = int(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be a whole number.")
        if value < minimum:
            raise ValueError(f"{name} must be at least {minimum}.")
        return value

    start = optional_int("start", 0) or 0
    limit = optional_int("limit", 1)
    return (url, str(data.get("keys_name") or "keys.json"), keys_text,
            start, limit, bool(data.get("no_standard")))


class Handler(BaseHTTPRequestHandler):
    server_version = "MapperWebapp/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[webapp] " + (fmt % args) + "\n")

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/api/status":
            self.send_json(MANAGER.snapshot())
        elif parsed.path == "/api/log":
            query = dict(p.split("=", 1) for p in parsed.query.split("&")
                         if "=" in p)
            try:
                offset = max(0, int(query.get("offset", "0")))
            except ValueError:
                offset = 0
            self.send_json(MANAGER.log_since(offset))
        elif parsed.path.startswith("/download/"):
            name = Path(parsed.path).name
            path = DOWNLOADS.get(name)
            if not path or not path.exists():
                self.send_json({"error": "File not available."}, 404)
                return
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition",
                             f'attachment; filename="{name}"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_json({"error": "Not found."}, 404)

    def do_POST(self):
        try:
            if self.path == "/api/start":
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 20_000_000:
                    raise ValueError("Invalid upload size.")
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                args = validate_payload(data)
                self.send_json(MANAGER.start(*args))
            elif self.path == "/api/continue":
                self.send_json(MANAGER.continue_run())
            elif self.path == "/api/stop":
                self.send_json(MANAGER.stop())
            else:
                self.send_json({"error": "Not found."}, 404)
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception as exc:
            self.send_json({"error": f"Webapp error: {exc}"}, 500)


def _package_version(package):
    try:
        return importlib.metadata.version(package)
    except Exception:
        return "not found"


def _print_python_info():
    print("Python executable:", sys.executable)
    print("Python version:", sys.version)
    print("Architecture:", f"{struct.calcsize('P') * 8}bit", platform.machine())
    print("Free-threading build:", is_free_threading())
    print("playwright version:", _package_version("playwright"))
    print("greenlet version:", _package_version("greenlet"))


def _playwright_import_check():
    code = ("from playwright.sync_api import sync_playwright; "
            "print('Playwright import OK')")
    try:
        result = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def setup_environment():
    """Check Playwright; install/repair it only when the import fails."""
    print("Zoho Webhook Mapper setup")
    _print_python_info()
    if is_free_threading():
        print("\nERROR: free-threading Python detected.")
        print(FREE_THREADING_MESSAGE)
        return 2
    ok, detail = _playwright_import_check()
    if ok:
        print("Playwright import OK. Setup is ready.")
        return 0
    print("\nPlaywright import failed; repairing setup...")
    if detail:
        print("\n".join(detail.splitlines()[-8:]))
    print("\nInstalling greenlet + playwright into this Python...")
    print("This can take a minute. Do not close this window.\n")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--upgrade",
             "--force-reinstall", "greenlet", "playwright"])
    except Exception as exc:
        print(f"FAILED: could not run pip: {type(exc).__name__}: {exc}")
        return 1
    if result.returncode != 0:
        print("\nFAILED: pip could not install greenlet/playwright.")
        print("If pip says there is no matching greenlet wheel, share "
              "the Python version/architecture above plus the pip errors.")
        return 1
    ok, detail = _playwright_import_check()
    if not ok:
        print("\nFAILED: packages installed, but Playwright still does "
              "not import.")
        if detail:
            print("\n".join(detail.splitlines()[-12:]))
        print("Share this whole window output.")
        return 1
    print("Playwright import OK. Setup is ready.")
    return 0


def diagnose_environment():
    """Full Playwright/Chrome launch diagnosis with a fresh profile."""
    setup_rc = setup_environment()
    if setup_rc != 0:
        return setup_rc
    print("\nPlaywright / Chrome launch diagnosis")
    print("A Chrome window may open briefly with a fresh temporary "
          "profile. Your zoho_profile folder is not touched.\n")
    results = []

    def report(step, ok, detail=""):
        results.append(ok)
        print(f"[{'PASS' if ok else 'FAIL'}] {step}"
              + (f" - {detail}" if detail else ""), flush=True)

    def skip(step, reason):
        results.append(False)
        print(f"[SKIP] {step} - {reason}", flush=True)

    sync_playwright = None
    playwright = None
    context = None
    profile_dir = None
    try:
        from playwright.sync_api import sync_playwright as imported
        sync_playwright = imported
        report("1. Import playwright.sync_api", True)
    except Exception as exc:
        report("1. Import playwright.sync_api", False,
               f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    if sync_playwright is None:
        skip("2. Start Playwright driver", "import failed")
    else:
        try:
            playwright = sync_playwright().start()
            report("2. Start Playwright driver", True)
        except Exception as exc:
            report("2. Start Playwright driver", False,
                   f"{type(exc).__name__}: {exc}")
            traceback.print_exc()
    if playwright is None:
        skip("3. Launch installed Chrome (fresh profile)",
             "driver did not start")
    else:
        try:
            profile_dir = tempfile.mkdtemp(
                prefix="mapper-diagnose-profile-")
            print("Temporary profile:", profile_dir, flush=True)
            context = playwright.chromium.launch_persistent_context(
                profile_dir, channel="chrome", headless=False)
            report("3. Launch installed Chrome (fresh profile)", True)
        except Exception as exc:
            report("3. Launch installed Chrome (fresh profile)", False,
                   f"{type(exc).__name__}: {exc}")
            traceback.print_exc()
    if context is None:
        skip("4. Open about:blank", "Chrome did not launch")
    else:
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto("about:blank")
            report("4. Open about:blank", True)
        except Exception as exc:
            report("4. Open about:blank", False,
                   f"{type(exc).__name__}: {exc}")
            traceback.print_exc()
    close_errors = []
    try:
        if context is not None:
            context.close()
    except Exception as exc:
        close_errors.append(f"context: {type(exc).__name__}: {exc}")
    try:
        if playwright is not None:
            playwright.stop()
    except Exception as exc:
        close_errors.append(f"driver: {type(exc).__name__}: {exc}")
    if context is None and playwright is None:
        skip("5. Close Chrome and stop driver", "nothing was started")
    elif close_errors:
        report("5. Close Chrome and stop driver", False,
               "; ".join(close_errors))
    else:
        report("5. Close Chrome and stop driver", True)
    if profile_dir:
        shutil.rmtree(profile_dir, ignore_errors=True)
    print()
    if all(results):
        print("RESULT: All steps passed with a fresh profile.")
        print("If the mapper still crashes, close Chrome, rename "
              "zoho_profile to zoho_profile_old, then retry with "
              "row limit 5. Do not delete the old profile yet.")
        return 0
    print("RESULT: A step failed above, even with a fresh profile.")
    print("This points to the Playwright driver / installed Chrome, "
          "not zoho_profile. Share this whole window output.")
    return 1


def main():
    parser = argparse.ArgumentParser(description="Local Zoho mapper webapp")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--setup", action="store_true",
                        help="check/repair Playwright setup and exit")
    parser.add_argument("--diagnose", action="store_true",
                        help="setup plus full Chrome launch diagnosis")
    parser.add_argument("--check-update", action="store_true",
                        help="check GitHub for a newer version, offer "
                             "to install it, then exit")
    args = parser.parse_args()
    if args.check_update:
        return check_for_update()
    if args.setup:
        return setup_environment()
    if args.diagnose:
        return diagnose_environment()
    RUNS_DIR.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Zoho Webhook Mapper webapp: {url}")
    print("Localhost only. Press Ctrl+C in this console to stop the webapp.")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping webapp...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
