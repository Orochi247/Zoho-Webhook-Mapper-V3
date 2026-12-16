# Generate a keys.json file with an AI chat

Use this 3-step prompt pack to create a `keys.json` file for Zoho Webhook
Mapper V3. Do not use a single all-in-one prompt: it often gives wrong or
incomplete JSON. This pack works better because it copies how verified
keys files are actually built: first list the fields, then match them,
then generate.

Use ONE AI chat that can read PDF pages properly. Send the three messages
one after another, and wait for each reply before sending the next.
Attach ALL the PDFs each message asks for. Missing attachments = wrong JSON.
If the MLS PDF is scanned/image-only and the AI says it cannot read it,
stop: the output will be guesswork.

## Message 1 — attach the MLS input sheet PDF(s) only

```text
Read every page of the attached MLS input sheet PDF(s) carefully.
List EVERY section and EVERY field, in the exact order they appear on the PDF.
Fields only — do not list the options inside checkbox / radio / dropdown fields.
Number the fields continuously and give me the total count at the end.
Do not create any JSON yet. Just give me the list, section by section.
```

Check the reply: does the total count look right? If the AI missed pages
or sections, tell it which page to re-read before going ahead.

If your source is filled test/profile copies instead of official MLS
sheets, attach those copies here and say so in the chat. The order then
follows the copies.

## Message 2 — attach the Zoho builder page PDF print

```text
Now read the attached Zoho form builder PDF print.
List EVERY field label exactly as written in the builder, in order.
Mark each field that has an orange/yellow eye icon next to it as [hidden].
Mark signature fields as [signature].
Give me the total count at the end. Do not create any JSON yet.
```

## Message 3 — no new attachments, just this prompt

```text
Now create the webhook mapping JSON from the two lists you just made.

Rules:
1. Order and section names come from the MLS list (Message 1). Go field by field in that exact order.
2. For each MLS field, use the matching field's EXACT label from the builder list (Message 2) as "zoho_label". If the wording is slightly different but it is clearly the same field, still match it.
3. "parameter_name" format: <Section>_<FieldName> in Title_Case_With_Underscores, for example General_Information_County. Keep the field's wording. Remove special characters. "#" becomes "Number". "Y/N" becomes "YN". Fractions in words (1/2 = Half, 1/4 = One_Quarter, 3/4 = Three_Quarter). Roman numerals become normal numbers (II = 2).
4. Skip a field only if it has no matching field in the builder list, or it is a signature field or the date-time field below a signature.
5. HIDDEN FIELDS: hidden fields are mapped like normal fields, at their PDF position. Do not skip a field because it is hidden. (Exception: the standard fields in rule 9.)
6. Never repeat a "parameter_name". If two fields would get the same parameter name, add a meaningful word (Details, Type, Features, Information). Never use _1, _2. A "zoho_label" may repeat ONLY when the builder list itself has two different fields with that same label (rule 16) — include each one, told apart by their parameter names.
7. If the same MLS field is a different builder field per property type, include EACH type's version at that position. Example: "Property Sub Type" = Home Type (Residential), Multi-Family Sub-Type (Multi-Family), Land Sub-Type (Land).
8. LISTING DATES: "List Date" and "Expire Date" are called "Listing Date" and "Plan End Date" (parameter names end _Listing_Date / _Plan_End_Date), and ALWAYS add "Listing Term" (parameter _Listing_Term) between them.
9. STANDARD FIELDS: at the very top add "Property Type" (zoho_label "Property Type"), then "Address" (zoho_label "Address"). At the very bottom add, in this order: task_id, FormID (zoho_label "Unique ID"), UniqueID (zoho_label "Unique ID"), Date_Created (zoho_label "Date-Time"), env, added_time (zoho_label "Added Time"), ip_address (zoho_label "IP Address"), house_id, live_key. FormID and UniqueID both using "Unique ID" is the one allowed duplicate label.
10. CONVENIENCE RADIOS: if the builder list has a Yes/No radio that is NOT in the MLS list and other fields depend on it (example: a "Fireplace" radio above the fireplace detail fields), include it right before the first field that depends on it. ONLY if such a radio actually exists in the builder list — never invent one.
11. If I gave more than one property type, make ONE merged list: Residential order is the main order; fields unique to other types go right after the nearest related field.
12. ROOMS AND UNITS LAYOUT (follow this exactly): ROOMS — first ALL room selector fields together in room order (Primary Bedroom, Primary Bathroom, Living Room, Dining Room, Family Room, then Other Room 1, 2, 3...), parameter names Room_Information_<Room> (e.g. Room_Information_Primary_Bedroom, Room_Information_Other_Room_1). THEN the detail fields, grouped room by room in the same order: each named room's Size then Level (parameter names <Room>_Size / <Room>_Level, e.g. Primary_Bedroom_Size, Primary_Bedroom_Level — no Room_Information_ prefix on details), and after the named rooms, each Other Room's Name, Size, Level (Other_Room_1_Name, Other_Room_1_Size, Other_Room_1_Level, then Other Room 2...). Never interleave a room's details with the selectors. UNITS — Number_of_Units first, then each unit's fields as one block in unit order: Unit_1_Rooms, Unit_1_Bedrooms, Unit_1_Bathrooms, Unit_1_Appliances, Unit_1_Rent, Unit_1_Leases, then Unit_2_... and so on (parameter names Unit_<N>_<Field>, no section prefix; adapt the field set to what the builder actually has, keeping the same per-unit block order). NAMING: in these sections the parameter name is basically only the field name — the zoho_label with spaces/hyphens turned into underscores ("Unit 1 - Rooms" -> Unit_1_Rooms, "Primary Bedroom Size" -> Primary_Bedroom_Size). The one exception is the room selectors, which keep the Room_Information_ prefix.
13. OTHER ROOMS: the Zoho form has team-added "Other Room" fields that are NOT in the MLS PDF (Other Room 1, Other Room 2, and so on). Include all of them inside the Rooms layout of rule 12: their selectors with the other room selectors, their Name/Size/Level details after the named rooms' details.
14. SAME FIELD UNDER DIFFERENT SECTION NAMES: different property types' sheets may name the same section differently (example: "General" on one sheet, "General Information" on another; "Residence" vs "Building Information"). A field is the same field if it has the same builder label — include it ONCE, at its Residential position, even if another type's sheet lists it under a different section heading. The output is ONE payload for all property types, so the same zoho_label must never appear twice in the merged JSON (the exceptions are Unique ID, rule 9, and a label the builder itself uses for two different fields, rule 16).
15. USE HEADERS LOOSELY TO PROTECT THE SEQUENCE: the server output groups fields by the header in the parameter name. If one field (or two) in a run of fields would carry a different header from the fields immediately before and after it, give it the SAME header as its neighbours instead of its own section header — a lone differently-headed field gets split away from its group in the output.
16. COMPLETENESS — ACCOUNT FOR EVERY BUILDER FIELD: reconcile against the builder list (Message 2) before you output. EVERY builder field must either appear in the JSON or be named in a short "not used" list with a reason (example: signature field, or a selector with no MLS field). Count field INSTANCES, not labels: if the builder has two different fields with the SAME label, they are two fields — include each one at its own position. Fields get missed most often exactly there, when names repeat. Never drop a field because another field has the same name. Give me the reconciliation before the JSON: builder fields total = fields in the JSON + fields in the not-used list.
17. "CONTINUED" IS NOT A HEADER: any section header ending in "Continued" is its base header — "Features Continued" is "Features", "General Information Continued" is "General Information". Never carry the word "Continued" into a parameter name. It is a UI pagination artifact (the form or builder print spilling onto another page), not a real section, and it applies wherever the header comes from — the MLS list, the builder list, or a rule-15 loose-header adoption. If dropping "Continued" would make two parameter names collide, tell the colliding rows apart descriptively (usually a property-type word, e.g. _Residential / _Multi_Family / _Land), never _1, _2.
18. TEST-COPY SOURCES: if Message 1 used filled test/profile copies instead of official MLS sheets, include EVERY builder-print field instance in the JSON even if no test copy carries it (signature/Date-Time still ignored; standard fields as rule 9). Place each such builder extra after the nearest related field and flag its placement in the reconciliation.

Before you output, check yourself:
- First two entries are Property Type and Address; last entry is live_key.
- Listing Date, Listing Term, Plan End Date are together, in that order.
- No duplicate parameter names; no duplicate labels except Unique ID twice — check duplicates across ALL property types, not just within one type's list.
- No parameter name contains the word "Continued" (rule 17).
- Every builder-list field is in the JSON or in the not-used list (rule 16 — count instances, not labels).
- Count your entries and tell me the count in one line BEFORE the JSON.

Output format: one line with the total count, then ONLY a JSON array like this — no explanation after it:
[
  {"parameter_name": "General_Information_County", "zoho_label": "County"},
  {"parameter_name": "General_Information_List_Price", "zoho_label": "List Price"}
]
If the JSON is too long for one reply, give it in parts, section by section, and I will say "continue" — do not skip or summarise any field.
```

## After you get the JSON

1. Save it as `keys.json`.
2. In the webapp, test with a row limit of **5** first on a copy of the
   webhook before any full run.
3. Spot-check the start, the listing trio, one radio group (for example
   Fireplace), and the bottom standard block.
4. Review extra rows reported by the mapper and delete them in Zoho
   before saving.
