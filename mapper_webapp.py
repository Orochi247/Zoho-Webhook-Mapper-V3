#!/usr/bin/env python3
"""Local web UI for Zoho Webhook Mapper V3.

Standard library only. Binds to 127.0.0.1, runs webhook_mapper.py as a
subprocess, and turns its two console Enter prompts into web buttons.
The mapper logic is unchanged: the user still clicks Auto-Map Fields and
Save manually in Zoho. No credentials are handled by this webapp.
"""

import argparse
import codecs
import json
import os
import signal
import subprocess
import sys
import threading
import time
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
    "free-threaded build), run repair_playwright.bat to install "
    "Playwright into that interpreter, then run start_webapp.bat again. "
    "The batch scripts automatically prefer py -3.13, py -3.12, then "
    "py -3.11; run py -0p to see installed Pythons.")

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zoho Webhook Mapper</title>
<style>
 body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:0;background:#f4f6f8;color:#17202a}
 main{max-width:920px;margin:28px auto;padding:0 18px 36px}
 .card{background:#fff;border:1px solid #d9e0e7;border-radius:14px;padding:22px;box-shadow:0 2px 12px #0001}
 h1{margin:0 0 6px;font-size:26px} p{color:#52616e} label{display:block;font-weight:650;margin:16px 0 6px}
 input[type=url],input[type=file],input[type=number]{width:100%;box-sizing:border-box;padding:11px;border:1px solid #b9c4cf;border-radius:8px;background:#fff}
 .row{display:grid;grid-template-columns:1fr 1fr;gap:16px}.check{display:flex;gap:9px;align-items:center;margin-top:18px;font-weight:600}
 .actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:22px}
 button{border:0;border-radius:8px;padding:11px 16px;font-weight:700;cursor:pointer;background:#1769d2;color:#fff}
 button.secondary{background:#e7edf3;color:#17202a} button.danger{background:#b42318}
 button:disabled{opacity:.45;cursor:not-allowed}
 #status{display:inline-block;padding:5px 10px;border-radius:999px;background:#e7edf3;font-weight:750;text-transform:capitalize}
 #message{min-height:22px;color:#b42318;font-weight:650}
 pre{height:360px;overflow:auto;background:#101820;color:#d7e3ee;border-radius:10px;padding:14px;white-space:pre-wrap;word-break:break-word}
 a{font-weight:700}.hint{font-size:14px}
 @media(max-width:640px){.row{grid-template-columns:1fr}}
</style></head><body><main><section class="card">
<h1>Zoho Webhook Mapper</h1>
<p>Local only. Paste the form Integrate URL, choose keys.json, then start.
Chrome will open Zoho; you click <b>Auto-Map Fields</b> and <b>Save</b> yourself.</p>
<p>Status: <span id="status">idle</span> <span id="waiting"></span></p>
<label for="url">Zoho Integrate URL</label>
<input id="url" type="url" placeholder="https://forms.zoho.com/.../integrate">
<label for="keys">keys.json</label>
<input id="keys" type="file" accept=".json,application/json">
<div class="row"><div><label for="start">Start row (optional)</label>
<input id="start" type="number" min="0" step="1" placeholder="0"></div>
<div><label for="limit">Row limit (optional, test first)</label>
<input id="limit" type="number" min="1" step="1" placeholder="All rows"></div></div>
<label class="check"><input id="nostandard" type="checkbox"> No standard fields (--no-standard)</label>
<div class="actions">
<button id="startBtn">Start mapper</button>
<button id="automapBtn" class="secondary" disabled>Auto-Map done - continue</button>
<button id="savedBtn" class="secondary" disabled>Saved - close</button>
<button id="stopBtn" class="danger" disabled>Stop run</button>
</div>
<p id="message"></p>
<p id="downloads"></p>
<h2>Log</h2><pre id="log"></pre>
<p class="hint">Tip: run with a small limit first, review Zoho, then run the full file.</p>
</section></main>
<script>
const $=id=>document.getElementById(id); let logOffset=0,state='idle';
async function api(path,opts){const r=await fetch(path,opts);let d={};try{d=await r.json()}catch(e){}
 if(!r.ok)throw new Error(d.error||('Request failed: '+r.status));return d}
function setButtons(){const active=(state==='running'||state==='waiting');
 $('startBtn').disabled=active;$('automapBtn').disabled=!active;
 $('savedBtn').disabled=!active;$('stopBtn').disabled=!active}
async function poll(){try{const s=await api('/api/status');state=s.state;
 $('status').textContent=state;
 $('waiting').textContent=s.waiting_for?('— waiting: '+s.waiting_for):'';
 if(s.message)$('message').textContent=s.message;
 const l=await api('/api/log?offset='+logOffset);
 if(l.reset){$('log').textContent='';logOffset=0}
 if(l.text){$('log').textContent+=l.text;logOffset=l.next_offset;$('log').scrollTop=$('log').scrollHeight}
 const links=[];for(const name of s.downloads)links.push(`<a href="/download/${name}">${name}</a>`);
 $('downloads').innerHTML=links.length?('Downloads: '+links.join(' &nbsp; ')):'';
 setButtons()}catch(e){$('message').textContent=e.message}}
$('startBtn').onclick=async()=>{$('message').textContent='';const f=$('keys').files[0];
 if(!f){$('message').textContent='Choose a keys.json file.';return}
 try{const text=await f.text();logOffset=0;$('log').textContent='';
 const body={url:$('url').value.trim(),keys_name:f.name,keys_text:text,
 start:$('start').value,limit:$('limit').value,no_standard:$('nostandard').checked};
 await api('/api/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 poll()}catch(e){$('message').textContent=e.message}};
async function sendEnter(){try{$('message').textContent='';await api('/api/continue',{method:'POST'});poll()}
 catch(e){$('message').textContent=e.message}}
$('automapBtn').onclick=sendEnter;$('savedBtn').onclick=sendEnter;
$('stopBtn').onclick=async()=>{try{await api('/api/stop',{method:'POST'});poll()}
 catch(e){$('message').textContent=e.message}};
poll();setInterval(poll,700);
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
                f"({sys.executable}). Close the webapp, run "
                "repair_playwright.bat in this folder, then start the "
                "webapp again. The webapp does not install packages "
                "automatically.")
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
                        "64-bit Python 3.13 via start_webapp.bat / "
                        "repair_playwright.bat. Otherwise close Chrome, "
                        "rename zoho_profile to zoho_profile_old, retry "
                        "with limit 5, and run diagnose_playwright.bat.")
        self._append_log(f"\n[webapp] Mapper exited with code {code}.\n")
        if crash and not self.stopped:
            self._append_log(
                "[webapp] Exit code 3221225477 is 0xC0000005 (access "
                "violation): a native Chrome/Playwright crash during "
                "browser launch, before Auto-Map. Try in order:\n"
                "[webapp] 1. Check the Python build: python3.14t.exe / "
                "free-threading Python crashes Playwright at driver "
                "start. Run py -0p; install/use standard 64-bit "
                "Python 3.13 (not free-threaded), run "
                "repair_playwright.bat, then start_webapp.bat (they "
                "prefer py -3.13, py -3.12, py -3.11).\n"
                "[webapp] 2. Close all Chrome windows.\n"
                "[webapp] 3. Rename the zoho_profile folder beside the "
                "webapp to zoho_profile_old (do not delete it yet; you "
                "will need to log in to Zoho again).\n"
                "[webapp] 4. Retry the mapper with a row limit of 5.\n"
                "[webapp] 5. If it still crashes, run "
                "diagnose_playwright.bat in this folder and share its "
                "whole output. The webapp does not delete profiles or "
                "install packages automatically.\n")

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


def main():
    parser = argparse.ArgumentParser(description="Local Zoho mapper webapp")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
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


if __name__ == "__main__":
    main()
