# Zoho Webhook Mapper V3

Zoho Webhook Mapper V3 is a small local webapp for Windows that rewrites both sides of Zoho Forms webhook payload rows in the order given by a `keys.json` file. You paste the form's Integrate URL, choose the keys file, click **Auto-Map Fields** in Zoho yourself, and the mapper fills each row's Parameter Name and matching Zoho field; you review the result and click **Save** yourself.

## Quick start

You need:

- Windows with Google Chrome installed
- **Standard 64-bit Python 3.13** (standard 3.12 or 3.11 also works)
- Playwright installed for that Python

Do not use a free-threaded Python build such as `python3.14t.exe`. Playwright can import on that build but crashes when its driver starts. The batch scripts prefer `py -3.13`, then `py -3.12`, then `py -3.11`, and refuse a free-threading-only install.

1. Install Playwright into standard Python 3.13:

   ```bat
   py -3.13 -m pip install playwright
   ```

   The mapper uses your installed Chrome, so no Playwright Chromium download is needed.

2. If Playwright was previously installed into the wrong Python, or you see a `greenlet._greenlet` error, double-click **`repair_playwright.bat`** first.

3. Double-click **`start_webapp.bat`**. Your browser opens the local page at `http://127.0.0.1:8765/`.

4. Paste the Zoho form **Integrate URL** and choose your `keys.json` file.

5. Set a row limit of **5** for the first test run, then click **Start mapper**.

6. Chrome opens Zoho. Log in if needed, open Webhooks / Payload Mapping, and click **Auto-Map Fields** yourself so Zoho creates one row per form field.

7. Return to the webapp and click **Auto-Map done - continue**. Watch the live log while the rows are rewritten.

8. Review the rows in Zoho, delete any extra rows reported by the mapper, and click **Save** yourself. Then click **Saved - close** in the webapp.

9. After the 5-row test looks correct, run the full keys file without a limit.

Leave **No standard fields** unchecked unless you specifically want to skip the standard top and bottom fields.

## Safety notes

- The webapp binds to **127.0.0.1 only**. It is a local page on your computer, not a hosted service.
- The webapp never asks for, receives, or stores your Zoho credentials. You log in directly in Chrome.
- The mapper never clicks **Auto-Map Fields** and never clicks **Save**. Those two actions stay manual so you can review before anything is saved.
- Always test with a limit of 5 rows first, especially on a new form or a new keys file.
- Keep the folder in a writable location. Chrome keeps its Zoho session in the local `zoho_profile` folder; do not share that folder.

## Repo map

| File | What it does |
| --- | --- |
| `start_webapp.bat` | Double-click launcher. Selects a standard Python and starts the local webapp. |
| `mapper_webapp.py` | The local web page and server. Accepts the Integrate URL and keys file, runs the mapper, shows the live log, and provides the continue/close/stop buttons. |
| `webhook_mapper.py` | The core mapper. Opens Zoho in Chrome with Playwright and rewrites webhook rows in keys-file order. |
| `select_python.bat` | Shared helper used by the batch scripts to choose standard Python 3.13/3.12/3.11 and reject free-threaded builds. |
| `repair_playwright.bat` | Reinstalls `greenlet` and `playwright` into the selected standard Python and verifies the import. |
| `diagnose_playwright.bat` | Double-click diagnosis launcher for Playwright/Chrome launch problems. |
| `diagnose_playwright.py` | Step-by-step Playwright and Chrome launch test using a fresh temporary profile. |
| `requirements.txt` | Python dependency list. It contains Playwright only. |
| `examples/keys.example.json` | A tiny example keys file showing the expected format. |
| `docs/HOW_IT_WORKS.md` | Plain-language explanation of the flow, standard fields, fast path, and row reports. |
| `docs/TROUBLESHOOTING.md` | Fixes for Python, Playwright, greenlet, Chrome launch, and profile problems. |

## `keys.json` format

The simplest format is a JSON list. Each item maps one webhook Parameter Name to one exact Zoho field label:

```json
[
  {
    "parameter_name": "Contract_Information_List_Price",
    "zoho_label": "List Price"
  },
  {
    "parameter_name": "Contract_Information_List_Date",
    "zoho_label": "List Date"
  },
  {
    "parameter_name": "Address_Information_County",
    "zoho_label": "County"
  }
]
```

Row order in the file becomes row order in the Zoho webhook. Use the exact Zoho builder label for `zoho_label`, including its spelling. See [`examples/keys.example.json`](examples/keys.example.json) for a ready-to-open example.

## More help

- [How it works](docs/HOW_IT_WORKS.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
