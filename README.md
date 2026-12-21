# Zoho Webhook Mapper V3

Zoho Webhook Mapper V3 is a small local webapp for Windows that rewrites both sides of Zoho Forms webhook payload rows in the order given by a `keys.json` file. You paste the form's Integrate URL, choose the keys file, click **Auto-Map Fields** in Zoho yourself, and the mapper fills each row's Parameter Name and matching Zoho field; you review the result and click **Save** yourself.

## Quick start

You need only:

- Windows with Google Chrome installed
- **[Download standard 64-bit Python 3.13](https://www.python.org/downloads/release/python-31317/)** from python.org — choose **Windows installer (64-bit)** on that page (standard 3.12 or 3.11 also works)

Do not use a free-threaded Python build such as `python3.14t.exe`. Playwright can import on that build but crashes when its driver starts.

1. Double-click **`START_HERE.bat`**.

   On start it checks GitHub for a newer version and offers to update itself. Your `zoho_profile`, `runs`, and keys files are never touched by an update. Set `MAPPER_NO_UPDATE=1` to skip the check.

   That one file does everything: it selects standard Python (`py -3.13`, then `py -3.12`, then `py -3.11`), checks Playwright, installs or repairs `greenlet` + `playwright` only if needed, and starts the local webapp. Your browser opens `http://127.0.0.1:8765/`.

   The mapper uses your installed Chrome, so no Playwright Chromium download is needed.

2. Paste the Zoho form **Integrate URL** and drop in or choose your `keys.json` file.

3. Open **Advanced**, set a row limit of **5** for the first test run, then click **Start mapper**.

4. Chrome opens Zoho. Log in if needed, open Webhooks / Payload Mapping, and click **Auto-Map Fields** yourself so Zoho creates one row per form field.

5. Return to the webapp and click **Auto-Map done — continue**. Watch the live log while the rows are rewritten.

6. Review the rows in Zoho, delete any extra rows reported by the mapper, and click **Save** yourself. Then click **Saved — close** in the webapp.

7. After the 5-row test looks correct, run the full keys file without a limit.

Leave **No standard fields** unchecked unless you specifically want to skip the standard top and bottom fields.

If Chrome or Playwright will not launch, run the full diagnosis from Command Prompt in this folder:

```bat
START_HERE.bat diagnose
```

## Safety notes

- The webapp binds to **127.0.0.1 only**. It is a local page on your computer, not a hosted service.
- The webapp never asks for, receives, or stores your Zoho credentials. You log in directly in Chrome.
- The mapper never clicks **Auto-Map Fields** and never clicks **Save**. Those two actions stay manual so you can review before anything is saved.
- Always test with a limit of 5 rows first, especially on a new form or a new keys file.
- Keep the folder in a writable location. Chrome keeps its Zoho session in the local `zoho_profile` folder; do not share that folder.

## Repo map

| File | What it does |
| --- | --- |
| `START_HERE.bat` | The only launcher. Checks GitHub for updates, selects standard Python, sets up/repairs Playwright if needed, starts the webapp, and runs full diagnosis with `START_HERE.bat diagnose`. |
| `VERSION` | Current app version. Bump this when publishing a fix so teammates are offered the update on next start. |
| `app/index.html` | The web page design (HTML/CSS/JS). Edit this for design changes; refresh the browser to see them, no restart needed. Keep the element `id`s unchanged, the script depends on them. |
| `app/mapper_webapp.py` | The local server. Serves `index.html`, accepts the Integrate URL and keys file, runs the mapper, shows the live log, and provides setup/diagnosis helper modes for `START_HERE.bat`. |
| `app/webhook_mapper.py` | The core mapper. Opens Zoho in Chrome with Playwright and rewrites webhook rows in keys-file order. |
| `app/requirements.txt` | Python dependency list. It contains Playwright only; `START_HERE.bat` installs it when needed. |
| `app/examples/keys.example.json` | A tiny example keys file showing the expected format. |
| `app/docs/HOW_IT_WORKS.md` | Plain-language explanation of the flow, standard fields, fast path, and row reports. |
| `app/docs/TROUBLESHOOTING.md` | Fixes for Python, Playwright, greenlet, Chrome launch, and profile problems. |
| `app/docs/GENERATE_KEYS_PROMPT.md` | Copy-paste single AI prompt for generating a `keys.json` file — paste once, then just drop each form's PDFs (MLS sheets + Zoho builder print) in one go. |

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

Row order in the file becomes row order in the Zoho webhook. Use the exact Zoho builder label for `zoho_label`, including its spelling. See [`app/examples/keys.example.json`](app/examples/keys.example.json) for a ready-to-open example.

## More help

- [How it works](app/docs/HOW_IT_WORKS.md)
- [Troubleshooting](app/docs/TROUBLESHOOTING.md)
- [Generate a keys.json file with an AI chat](app/docs/GENERATE_KEYS_PROMPT.md)
