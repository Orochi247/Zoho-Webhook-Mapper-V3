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

BASE_DIR = Path(__file__).resolve().parent          # app/ folder
ROOT_DIR = BASE_DIR.parent                          # user-visible folder
MAPPER = BASE_DIR / "webhook_mapper.py"
RUNS_DIR = ROOT_DIR / "runs"
FAILED = ROOT_DIR / "failed_rows.txt"
EXTRA = ROOT_DIR / "extra_rows.txt"
DOWNLOADS = {"failed_rows.txt": FAILED, "extra_rows.txt": EXTRA}

VERSION_FILE = ROOT_DIR / "VERSION"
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
    "VERSION", "README.md", ".gitignore", "mapper_webapp.py",
    "app/mapper_webapp.py", "app/webhook_mapper.py", "app/index.html",
    "app/requirements.txt",
}
UPDATE_PREFIXES = ("app/docs/", "app/examples/")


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


def apply_update_zip(zip_bytes, base_dir=ROOT_DIR):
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


OLD_LAYOUT_FILES = ("webhook_mapper.py", "index.html", "requirements.txt")
OLD_LAYOUT_DIRS = ("docs", "examples")


def cleanup_old_layout():
    """Remove pre-3.6 flat-layout copies once app/ versions exist."""
    if not (BASE_DIR / "mapper_webapp.py").exists():
        return
    for name in OLD_LAYOUT_FILES:
        old = ROOT_DIR / name
        if old.exists() and (BASE_DIR / name).exists():
            try:
                old.unlink()
            except OSError:
                pass
    for name in OLD_LAYOUT_DIRS:
        old = ROOT_DIR / name
        if old.is_dir() and (BASE_DIR / name).is_dir():
            shutil.rmtree(old, ignore_errors=True)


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
    cleanup_old_layout()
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

PAGE_FILE = BASE_DIR / "index.html"
REPO_RAW = ("https://raw.githubusercontent.com/Orochi247/"
            "Zoho-Webhook-Mapper-V3/main/")
REPO_TREE_URL = ("https://api.github.com/repos/Orochi247/"
                 "Zoho-Webhook-Mapper-V3/git/trees/main?recursive=1")
# Never self-heal user data, even if a path like it appears in the repo.
HEAL_EXCLUDE_PREFIXES = ("zoho_profile/", "runs/", "update_backup/", ".git/")
HEAL_EXCLUDE_FILES = {"failed_rows.txt", "extra_rows.txt", "keys.json"}


def _fetch(url, timeout=30):
    request = urllib.request.Request(
        url, headers={"User-Agent": "Zoho-Webhook-Mapper-V3"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def ensure_app_files():
    """Download any missing app file from GitHub; never overwrite.

    Older auto-updaters only replace files they already know about, so
    a newly added file (index.html in 3.5.0, anything added later)
    never arrives on an old install. Ask GitHub for the repo file
    list and fetch whatever is missing locally, so nobody has to
    re-download the repo. Existing files, including design edits to
    index.html, are left untouched. Offline: silently continue.
    """
    try:
        tree = json.loads(_fetch(REPO_TREE_URL, timeout=15))
        paths = [item["path"] for item in tree.get("tree", [])
                 if item.get("type") == "blob"]
    except Exception as exc:
        print(f"[webapp] Self-heal check skipped: {exc}")
        return
    # index.html first: the page cannot render without it.
    paths.sort(key=lambda rel: rel != "app/index.html")
    for rel in paths:
        if rel in HEAL_EXCLUDE_FILES or rel.startswith(HEAL_EXCLUDE_PREFIXES):
            continue
        target = ROOT_DIR / rel
        if target.exists():
            continue
        try:
            data = _fetch(REPO_RAW + rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            print(f"[webapp] Downloaded missing {rel} from GitHub.", flush=True)
        except Exception as exc:
            print(f"[webapp] Could not download {rel}: {exc}", flush=True)


def load_page():
    """Read the web UI from index.html (edit that file for design changes).

    Read on every request, so design edits show on browser refresh with
    no server restart. Element IDs in index.html are the contract with
    the JavaScript/API below; renaming them breaks the page.
    """
    if not PAGE_FILE.exists():
        ensure_app_files()
    try:
        return PAGE_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        return ("<!doctype html><title>Mapper UI missing</title>"
                "<p>index.html is missing next to mapper_webapp.py "
                f"({exc}). Re-download the mapper or restore index.html.</p>")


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
                cmd, cwd=str(ROOT_DIR), stdin=subprocess.PIPE,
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
            if proc is None or proc.poll() is not None or self.state != "waiting":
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
            body = load_page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/api/page-version":
            try:
                st = PAGE_FILE.stat()
                version = f"{st.st_mtime_ns}-{st.st_size}"
            except OSError:
                version = "missing"
            self.send_json({"version": version})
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
    threading.Thread(target=ensure_app_files, daemon=True).start()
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
