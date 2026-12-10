# How Zoho Webhook Mapper V3 works

This tool has two parts:

- `START_HERE.bat` is the only launcher: it selects standard Python, checks/repairs Playwright setup, and starts the webapp.
- `mapper_webapp.py` is the friendly local page you use in your browser.
- `webhook_mapper.py` is the core mapper that controls Chrome through Playwright.

The webapp does not contain separate mapping logic. It starts the core mapper as a subprocess, passes it your Integrate URL and uploaded keys file, streams its log back to the page, and turns the mapper's two console Enter prompts into web buttons.

## Simple flow

```text
You
 |
 |  1. Double-click START_HERE.bat (setup check, then webapp)
 v
Local webapp on 127.0.0.1
 |
 |  2. You paste the Integrate URL and choose keys.json
 |  3. Webapp starts webhook_mapper.py as a subprocess
 v
Core mapper
 |
 |  4. Playwright opens installed Chrome with the local zoho_profile
 v
Zoho Forms
 |
 |  5. You log in if needed and click Auto-Map Fields yourself
 |  6. You click "Auto-Map done - continue" in the webapp
 v
Core mapper rewrites each webhook row in keys-file order
 |
 |  7. You review the rows and click Save yourself in Zoho
 |  8. You click "Saved - close" in the webapp
 v
Done
```

## What the mapper changes

Zoho's Auto-Map creates one webhook row per form field. The mapper then rewrites the existing rows in input-file order:

- Left side: the Parameter Name from `parameter_name`
- Right side: the Zoho field whose label matches `zoho_label`

For example, if row 1 in the keys file is `Contract_Information_List_Price -> List Price`, the first webhook row becomes that pair. This is how the webhook payload order is made to follow the keys file instead of Zoho's original form order.

The mapper does not create the rows. You create them by clicking **Auto-Map Fields**. It also never clicks **Save**; saving stays manual after your review.

## Standard fields

Unless **No standard fields** is checked, the mapper makes sure these standard fields are present once:

Top:

```text
Property Type -> Property Type
Address -> Address
```

Bottom:

```text
task_id -> task_id
FormID -> Unique ID
UniqueID -> Unique ID
Date_Created -> Date-Time
env -> env
added_time -> Added Time
ip_address -> IP Address
house_id -> house_id
live_key -> live_key
```

If the keys file already contains a standard Parameter Name, the file's pair keeps its position and the mapper does not add a duplicate.

## Harvest fast path

After Auto-Map, each Zoho row already has a selected field. The mapper first makes one page-level JavaScript call to harvest every row's selected option into a label-to-internal-field-ID map.

For most rows, it can then set the right side directly by the harvested ID and verify the result by reading the row back. That is much faster than opening the Select2 dropdown for every row.

It falls back to the visible Select2 dropdown only when needed, for example when:

- the same label belongs to more than one builder field, so one label has several IDs;
- the label was not present in the harvested Auto-Map rows;
- the direct set cannot be verified.

The log prints a line like:

```text
Harvested N unique labels from M row(s).
```

## Failed rows

If a pair cannot be placed, the mapper logs a `[FAIL]` line and appends the row to `failed_rows.txt`. Common reasons are a Zoho label that does not exactly match the builder, or Auto-Map creating fewer rows than the keys file has pairs.

When `failed_rows.txt` exists, the webapp shows it as a download link. Check the exact `zoho_label` values against the Zoho builder before rerunning.

## Extra rows

If Auto-Map created more rows than the keys file uses, the remaining rows are reported in `extra_rows.txt` and left in place. The mapper does not delete them.

Review those rows in Zoho and delete the extras yourself before saving. If they are left in place, they can be sent with their Auto-Map names.

When `extra_rows.txt` exists, the webapp shows it as a download link.

## Local files created while running

- `zoho_profile/` keeps the Chrome/Zoho login session between runs.
- `runs/<timestamp>/` stores the uploaded keys copy and `mapper.log` for that run.
- `failed_rows.txt` and `extra_rows.txt` are row reports described above.

These are local runtime files and are ignored by Git.
