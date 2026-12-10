#!/usr/bin/env python3
"""Diagnose Playwright + installed Chrome launch, step by step.

Uses a fresh temporary Chrome profile (never zoho_profile), so it isolates
driver/Chrome problems from a corrupted or locked zoho_profile. Installs
nothing and deletes nothing except its own temporary profile.
"""

import importlib.metadata
import platform
import shutil
import sys
import tempfile
import traceback


def version_of(package):
    try:
        return importlib.metadata.version(package)
    except Exception:
        return "not found"


def gil_enabled():
    if hasattr(sys, "_is_gil_enabled"):
        return sys._is_gil_enabled()
    return None


def is_free_threading(executable=None, version=None, gil=None):
    """True for free-threaded CPython (e.g. python3.14t.exe)."""
    if executable is None and version is None and gil is None:
        gil = gil_enabled()
    exe = (executable if executable is not None else sys.executable).lower()
    ver = (version if version is not None else sys.version).lower()
    return (exe.endswith("t.exe") or "free-threading" in ver
            or gil is False)


def main():
    print("Playwright / Chrome launch diagnosis")
    print("Python executable:", sys.executable)
    print("Python version:", sys.version)
    print("Architecture:", platform.architecture()[0], platform.machine())
    print("playwright version:", version_of("playwright"))
    print("greenlet version:", version_of("greenlet"))
    print("GIL enabled:", gil_enabled())
    print("Free-threading build:", is_free_threading())
    print()

    if is_free_threading():
        print("=" * 68)
        print("FAIL: FREE-THREADING PYTHON DETECTED")
        print("=" * 68)
        print("This interpreter is a free-threading build (for example")
        print("python3.14t.exe). Playwright imports on it but crashes")
        print("when its driver starts, with exit code 3221225477 /")
        print("-1073741819 (0xC0000005). Diagnosis stops here instead")
        print("of crashing at driver start.")
        print()
        print("Fix: install standard 64-bit Python 3.13 (not the")
        print("free-threaded build), then run repair_playwright.bat")
        print("and diagnose_playwright.bat again. The batch scripts")
        print("automatically prefer py -3.13, py -3.12, then py -3.11.")
        print("Run py -0p to see installed Pythons.")
        return 2

    results = []

    def report(step, ok, detail=""):
        status = "PASS" if ok else "FAIL"
        results.append((step, ok))
        print(f"[{status}] {step}" + (f" - {detail}" if detail else ""),
              flush=True)

    def skip(step, reason):
        results.append((step, False))
        print(f"[SKIP] {step} - {reason}", flush=True)

    sync_playwright = None
    playwright = None
    context = None
    profile_dir = None

    # Step 1: import
    try:
        from playwright.sync_api import sync_playwright as _sp
        sync_playwright = _sp
        report("1. Import playwright.sync_api", True)
    except Exception as exc:
        report("1. Import playwright.sync_api", False,
               f"{type(exc).__name__}: {exc}")
        traceback.print_exc()

    # Step 2: start Playwright driver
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

    # Step 3: launch installed Chrome with a fresh temporary profile
    if playwright is None:
        skip("3. Launch installed Chrome (channel='chrome', fresh profile)",
             "driver did not start")
    else:
        try:
            profile_dir = tempfile.mkdtemp(prefix="mapper-diagnose-profile-")
            print("Temporary profile:", profile_dir, flush=True)
            context = playwright.chromium.launch_persistent_context(
                profile_dir, channel="chrome", headless=False)
            report("3. Launch installed Chrome "
                   "(channel='chrome', fresh profile)", True)
        except Exception as exc:
            report("3. Launch installed Chrome "
                   "(channel='chrome', fresh profile)", False,
                   f"{type(exc).__name__}: {exc}")
            traceback.print_exc()

    # Step 4: open about:blank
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

    # Step 5: close cleanly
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
    if all(ok for _, ok in results):
        print("RESULT: All steps passed with a fresh profile.")
        print("If the mapper still crashes with exit code 3221225477, the")
        print("problem is likely the existing zoho_profile folder (locked or")
        print("corrupted). Close Chrome, rename zoho_profile to")
        print("zoho_profile_old beside the webapp, then retry the mapper")
        print("with a row limit of 5. Do not delete the old profile yet.")
        return 0
    print("RESULT: A step failed above, even with a fresh profile.")
    print("This points to the Playwright driver / installed Chrome, not")
    print("zoho_profile. Share this whole window output.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
