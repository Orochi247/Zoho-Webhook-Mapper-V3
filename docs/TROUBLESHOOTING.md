# Troubleshooting

Use this order when the mapper does not start:

1. Check that you are using standard Python 3.13.
2. Run `repair_playwright.bat` if Playwright or greenlet is broken.
3. Run `diagnose_playwright.bat` if Chrome still does not launch.
4. Rename `zoho_profile` only after the steps above, if the saved Chrome profile is suspected.

## Free-threading Python crash

Exact signature:

```text
Python executable: ...\python3.14t.exe
Python version: 3.14.0 free-threading build ... 64 bit (AMD64)
[PASS] 1. Import playwright.sync_api
Diagnosis finished with failures (exit code -1073741819).
```

The mapper may also exit with code `3221225477`.

This means Playwright imported, then crashed when its driver started on the free-threaded Python build. It is not a keys-file problem and not a Zoho profile problem.

Check the Pythons installed on the machine:

```bat
py -0p
```

If standard Python 3.13 is listed, install Playwright into it:

```bat
py -3.13 -m pip install --upgrade --force-reinstall greenlet playwright
py -3.13 -c "from playwright.sync_api import sync_playwright; print('Playwright import OK')"
```

Then run:

```bat
repair_playwright.bat
diagnose_playwright.bat
start_webapp.bat
```

The batch scripts automatically prefer `py -3.13`, then `py -3.12`, then `py -3.11`. If no standard Python is listed, install **standard 64-bit Python 3.13** from python.org. Do not install the free-threaded build for this tool.

## `ModuleNotFoundError: No module named 'greenlet._greenlet'`

This means the `greenlet` package is present, but its compiled extension is missing or incompatible with the Python being used. The same fix applies to other Playwright import errors.

Close the webapp and double-click:

```bat
repair_playwright.bat
```

It selects the same standard Python as `start_webapp.bat`, prints the Python path/version/architecture, force-reinstalls `greenlet` and `playwright`, and verifies:

```bat
from playwright.sync_api import sync_playwright
```

Manual equivalent:

```bat
py -3.13 -m pip install --upgrade --force-reinstall greenlet playwright
py -3.13 -c "from playwright.sync_api import sync_playwright; print('Playwright import OK')"
```

Use `py -3.12` or `py -3.11` instead if that is your standard Python. Do not mix interpreters: install Playwright into the same Python that starts the webapp.

If pip says there is no matching greenlet wheel, share the Python version and architecture printed by `repair_playwright.bat`, plus the pip error lines.

## Mapper exits with code 3221225477

`3221225477` is `0xC0000005`, a native Windows access violation. In this tool it usually happens during Playwright/Chrome launch, after the mapper prints `Ready to map ...` and before the Auto-Map prompt.

Try in order:

1. Rule out free-threading Python as described above. Use standard Python 3.13 and run `repair_playwright.bat`.
2. Close all Chrome windows opened by the mapper.
3. Run `diagnose_playwright.bat`. It tests import, driver start, launching installed Chrome with a fresh temporary profile, opening `about:blank`, and closing. It does not touch `zoho_profile`.
4. If diagnosis passes but the mapper still crashes, rename the saved profile as described below.
5. Retry the mapper with a row limit of 5.

If diagnosis fails at driver start or Chrome launch, share its whole output. The likely area is the Python build, Playwright driver, greenlet install, or installed Chrome.

## Rename the saved Chrome profile

The mapper keeps its Chrome/Zoho session in `zoho_profile` beside the webapp. If that profile is locked or corrupted, Chrome launch can fail even when diagnosis with a fresh temporary profile passes.

1. Close Chrome windows opened by the mapper.
2. Rename `zoho_profile` to `zoho_profile_old`. Do not delete it yet.
3. Start the webapp again and test with a row limit of 5.
4. Log in to Zoho again when Chrome opens, because the fresh profile has no saved session.

Only rename the profile after checking the Python build and running repair/diagnosis. Renaming it will not fix a free-threading Python crash.

## Page does not open

Check the console window for errors, then open this address manually:

```text
http://127.0.0.1:8765/
```

If the port is busy, start the webapp on another local port:

```bat
py -3.13 mapper_webapp.py --port 8766
```

## No rows or harvest is empty

Confirm that:

- Chrome is on the Zoho Webhooks / Payload Mapping page;
- you clicked **Auto-Map Fields** in Zoho;
- Auto-Map created the rows before you clicked **Auto-Map done - continue** in the webapp.

## Failed rows

Download `failed_rows.txt` from the webapp page and compare each `zoho_label` with the exact label in the Zoho builder. Spelling, spacing, and duplicate labels matter.
