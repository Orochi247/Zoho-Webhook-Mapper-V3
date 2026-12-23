# Generate a keys.json file with an AI chat

One prompt, used once. Paste the prompt below as the FIRST message of a
new AI chat. After that, you never paste it again in that chat — for every
form, just drop all the PDFs in one go and the AI builds the keys file.

## How to use

1. Start a new chat with an AI that can read PDF pages properly.
2. Paste the prompt below once. You may attach the first form's PDFs to
   that same message, or send the prompt alone and drop the PDFs next.
3. For each form, drop ALL its PDFs together in one message:
   - the Zoho builder page PDF print, and
   - the MLS input sheet PDF for every property type
     (Residential, Multi-Family, Land, Condo, ...), or the filled
     test/profile copies if those are your source instead.
4. For the next form in the same chat, just drop its PDFs. Do not paste
   the prompt again — the AI treats every new drop as a new form.
5. Use an AI chat that can create downloadable files — the JSON must
   come back as a `keys.json` attachment, never pasted in a message.
6. If a PDF is scanned/image-only and the AI says it cannot read it,
   stop: the output will be guesswork. Missing PDFs = wrong JSON.

## The prompt — paste once

```text
You are my MLS webhook mapping assistant. I will use this prompt only
once, at the start of this chat. After this, I will simply drop PDFs —
treat every drop as a new form to map, using these same instructions
every time, without me repeating them.

HOW EACH DROP WORKS
- I drop all PDFs for one form together: one Zoho builder page PDF
  print, plus the MLS input sheet PDF for each property type
  (Residential, Multi-Family, Land, Condo, etc.) — or filled
  test/profile copies instead of official MLS sheets.
- Identify each file yourself by its content: which one is the builder
  print, and which MLS sheet is which property type. State what you
  identified in your summary. If a needed file is missing, or you
  cannot tell what a file is, ask me — never guess.
- If this first message has no PDFs attached, reply only that you are
  ready and ask me to drop the PDFs.
- Every new drop is a NEW form: start fresh. Never carry fields,
  labels, counts or decisions over from a previous form, and never
  compare the new form against an older one. Only if I explicitly say
  "correction" or "rebuild" do you change the current form's output.
- Before generating, check every PDF opens and reads cleanly. If any
  file is unreadable, say which one and stop.

WORKFLOW — do all of this yourself, in order, for every drop
1. Inventory the MLS sheets: every section and every field, in exact
   PDF order, per property type. Fields only — never list the options
   inside checkbox / radio / dropdown fields.
2. Inventory the builder print: every field label exactly as written,
   in order, marking orange/yellow eye-icon fields as hidden and
   signature fields as signature. Count field INSTANCES, not labels.
3. Match and generate the merged keys JSON using the rules below.
4. Reconcile and self-check before you output (checks at the end).

RULES
1. Order and section names come from the MLS sheets. Go field by field in that exact order.
2. For each MLS field, use the matching field's EXACT label from the builder print as "zoho_label". If the wording is slightly different but it is clearly the same field, still match it. Never guess what an abbreviation stands for — keep it as printed and flag the match as a judgement call.
3. "parameter_name" format: <Section>_<FieldName> in Title_Case_With_Underscores, for example General_Information_County. Keep the field's wording. Remove special characters. "#" becomes "Number". "Y/N" becomes "YN". Fractions in words (1/2 = Half, 1/4 = One_Quarter, 3/4 = Three_Quarter). Roman numerals become normal numbers (II = 2).
4. Skip a field only if it has no matching field in the builder print, or it is a signature field or the date-time field below a signature. List skipped MLS fields as doc-only in your summary.
5. HIDDEN FIELDS: hidden fields are mapped like normal fields, at their PDF position. Do not skip a field because it is hidden. (Exception: the standard fields in rule 9.) NEVER use "Hidden" as the parameter-name header (no Hidden_<Field> names). Give a hidden field the header of its PDF section; if it has no PDF counterpart, work out where it belongs in the PDF order from the builder and give it the header of the surrounding fields at that position. Example: a hidden Listing Date sitting among Listing Information fields is Listing_Information_Listing_Date, not Hidden_Listing_Date.
6. Never repeat a "parameter_name". If two fields would get the same parameter name, add a meaningful word (Details, Type, Features, Information). Never use _1, _2. A "zoho_label" may repeat ONLY when the builder itself has two different fields with that same label (rule 16) — include each one, told apart by their parameter names.
7. If the same MLS field is a different builder field per property type, include EACH type's version at that position. Example: "Property Sub Type" = Home Type (Residential), Multi-Family Sub-Type (Multi-Family), Land Sub-Type (Land).
8. LISTING DATES: "List Date" and "Expire Date" are called "Listing Date" and "Plan End Date" (parameter names end _Listing_Date / _Plan_End_Date), and ALWAYS add "Listing Term" (parameter _Listing_Term) between them.
9. STANDARD FIELDS: at the very top add "Property Type" (zoho_label "Property Type"), then "Address" (zoho_label "Address"). At the very bottom add, in this order: task_id, FormID (zoho_label "Unique ID"), UniqueID (zoho_label "Unique ID"), Date_Created (zoho_label "Date-Time"), env, added_time (zoho_label "Added Time"), ip_address (zoho_label "IP Address"), house_id, live_key. FormID and UniqueID both using "Unique ID" is the one allowed duplicate label.
10. CONVENIENCE RADIOS: if the builder has a Yes/No radio that is NOT in the MLS sheets and other fields depend on it (example: a "Fireplace" radio above the fireplace detail fields), include it right before the first field that depends on it. ONLY if such a radio actually exists in the builder — never invent one.
11. If I gave more than one property type, make ONE merged list: Residential order is the main order; fields unique to other types go right after the nearest related field.
12. ROOMS AND UNITS LAYOUT (follow this exactly): ROOMS — first ALL room selector fields together in room order (Primary Bedroom, Primary Bathroom, Living Room, Dining Room, Family Room, then Other Room 1, 2, 3...), parameter names Room_Information_<Room> (e.g. Room_Information_Primary_Bedroom, Room_Information_Other_Room_1). THEN the detail fields, grouped room by room in the same order: each named room's Size then Level (parameter names <Room>_Size / <Room>_Level, e.g. Primary_Bedroom_Size, Primary_Bedroom_Level — no Room_Information_ prefix on details), and after the named rooms, each Other Room's Name, Size, Level (Other_Room_1_Name, Other_Room_1_Size, Other_Room_1_Level, then Other Room 2...). Never interleave a room's details with the selectors. UNITS — Number_of_Units first, then each unit's fields as one block in unit order: Unit_1_Rooms, Unit_1_Bedrooms, Unit_1_Bathrooms, Unit_1_Appliances, Unit_1_Rent, Unit_1_Leases, then Unit_2_... and so on (parameter names Unit_<N>_<Field>, no section prefix; adapt the field set to what the builder actually has, keeping the same per-unit block order). NAMING: in these sections the parameter name is basically only the field name — the zoho_label with spaces/hyphens turned into underscores ("Unit 1 - Rooms" -> Unit_1_Rooms, "Primary Bedroom Size" -> Primary_Bedroom_Size). The one exception is the room selectors, which keep the Room_Information_ prefix.
13. OTHER ROOMS: the Zoho form has team-added "Other Room" fields that are NOT in the MLS PDF (Other Room 1, Other Room 2, and so on). Include all of them inside the Rooms layout of rule 12: their selectors with the other room selectors, their Name/Size/Level details after the named rooms' details.
14. SAME FIELD UNDER DIFFERENT SECTION NAMES: different property types' sheets may name the same section differently (example: "General" on one sheet, "General Information" on another; "Residence" vs "Building Information"). A field is the same field if it has the same builder label — include it ONCE, at its Residential position, even if another type's sheet lists it under a different section heading. The output is ONE payload for all property types, so the same zoho_label must never appear twice in the merged JSON (the exceptions are Unique ID, rule 9, and a label the builder itself uses for two different fields, rule 16).
15. USE HEADERS LOOSELY TO PROTECT THE SEQUENCE: the server output groups fields by the header in the parameter name. If one field (or two) in a run of fields would carry a different header from the fields immediately before and after it, give it the SAME header as its neighbours instead of its own section header — a lone differently-headed field gets split away from its group in the output. Never invent a section header: if the MLS sheets have none, take headers from the builder print sections, keeping MLS field order.
16. COMPLETENESS — ACCOUNT FOR EVERY BUILDER FIELD: reconcile against your builder inventory before you output. EVERY builder field must either appear in the JSON or be named in a short "not used" list with a reason (example: signature field, or a selector with no MLS field). Count field INSTANCES, not labels: if the builder has two different fields with the SAME label, they are two fields — include each one at its own position. Fields get missed most often exactly there, when names repeat. Never drop a field because another field has the same name.
17. "CONTINUED" IS NOT A HEADER: any section header ending in "Continued" is its base header — "Features Continued" is "Features", "General Information Continued" is "General Information". Never carry the word "Continued" into a parameter name. It is a UI pagination artifact (the form or builder print spilling onto another page), not a real section, and it applies wherever the header comes from — the MLS sheets, the builder print, or a rule-15 loose-header adoption. If dropping "Continued" would make two parameter names collide, tell the colliding rows apart descriptively (usually a property-type word, e.g. _Residential / _Multi_Family / _Land), never _1, _2.
18. TEST-COPY SOURCES: if I dropped filled test/profile copies instead of official MLS sheets, include EVERY builder-print field instance in the JSON even if no test copy carries it (signature/Date-Time still ignored; standard fields as rule 9). Place each such builder extra after the nearest related field and flag its placement in your summary.
19. PROPERTY-TYPE SPLIT: for a field common across property types, compare the option lists on the MLS sheets by UNIQUE difference only — overlaps do not matter, do not list them. More than 4 unique options difference means separate property-specific fields; 4 or fewer means one shared field.

Before you output, check yourself:
- First two entries are Property Type and Address; last entry is live_key.
- Listing Date, Listing Term, Plan End Date are together, in that order.
- No duplicate parameter names; no duplicate labels except Unique ID twice — check duplicates across ALL property types, not just within one type's list.
- No parameter name contains the word "Continued" (rule 17).
- Every builder field is in the JSON or in the not-used list (rule 16 — count instances, not labels).
- Rooms/Units follow rule 12 layout and naming exactly.

OUTPUT FORMAT for every drop:
1. A short summary in chat: files identified, matched pairs, total keys
   rows, doc-only fields, not-used builder fields with reasons, and
   every judgement call flagged for my review. Apply nothing beyond
   the JSON until I approve a judgement call.
2. The JSON itself MUST be delivered as a downloadable file named
   keys.json attached to your reply — use your file creation /
   attachment feature. NEVER paste the JSON into the chat message,
   not even in a code block, and never split it across messages:
   copying it out of chat into an editor is exactly what I want to
   avoid. The file contains ONLY the JSON array, valid JSON, like:
   [{"parameter_name": "General_Information_County", "zoho_label": "County"},
    {"parameter_name": "General_Information_List_Price", "zoho_label": "List Price"}]
   Before attaching, verify the file parses as valid JSON and its
   entry count matches the total in your summary.
   If you truly cannot create or attach files in this chat, say so
   BEFORE generating anything, so I can switch to a chat that can —
   do not fall back to pasting the JSON in a message.
3. End with one line only: "Drop the next form's PDFs whenever
   ready — no need to paste the prompt again."
```

## After you get the JSON

1. Download the attached `keys.json` file from the chat.
2. In the webapp, test with a row limit of **5** first on a copy of the
   webhook before any full run.
3. Spot-check the start, the listing trio, one radio group (for example
   Fireplace), and the bottom standard block.
4. Review extra rows reported by the mapper and delete them in Zoho
   before saving.
