# v0.8.80: Office documents keep their file type when downloaded, so they can be uploaded again (fee payment slips)

Reported: "Office documents after download is an unsupported file type so can't upload for fees payment slip, could you correct that."

This version builds on v0.8.79. **No database change and no server change.**

## Cause
- For a document whose name has only English letters, the server sent the right name, for example "DOC-2026-0003 Bank slip.pdf". But the
  page saved the file under its own label, "DOC-2026-0003 Bank slip", **without the ".pdf"**.
- Chrome on a computer adds the missing ending by itself, so it looked fine there and in the tests. **iPhones and some Android phones do
  not**, so the saved file had no type.
- Uploading that file as a fee payment slip then failed with "Use PDF, JPG, PNG".

## Fixes
1. **Downloads always keep their file type.**
   - Office documents (the chat card, the message options, Office → Files, task history) are saved as "DOC-2026-0003 Bank slip.pdf".
   - Safety net for every other download in the portal: when the page gives a name with no type, the type is taken from the server's name,
     or else from the kind of file (PDF, JPG, PNG, Word, Excel, PowerPoint, audio, video).
   - Arabic and Dhivehi names work as before.
2. **Files already saved without a type can be uploaded.**
   - When a file with no type is picked in any upload box (fee slip, ID copy, Office, …), the portal looks at its first bytes.
   - If it is really a **PDF, JPG or PNG**, the portal adds the missing ".pdf", ".jpg" or ".png" itself, and the upload is accepted.
   - Anything else is still refused, as before.

   So the files people already downloaded on their phones work now, without downloading again.

## For the next session
- **`static/index.html`:**
  - `nameFromHeader()` adds the type with `FILE_EXT` and `TYPE_EXT`.
  - `sniffType()` and the file-input `change` listener rename a type-less PDF, JPG or PNG (`DataTransfer`) before `checkFile`.
- **`static/office.js`:** `ofDocName(d)` is the number, the name and the file's own type.
- **`sw.js`:** VERSION v0.8.80, so installed phones load the fix.

## Checks run
- **Unit tests:** whole suite, **672, all pass**.
- **Saving names:** checked directly, all correct:
  - an English name with no type gets ".pdf";
  - a name with a dot in it ("Receipt v1.2026") gets ".jpg";
  - a name with no server name takes its type from the file kind;
  - a name that already has its type is unchanged;
  - an Arabic or Dhivehi name comes from the server, as before.
- **Browser** (`tests/e2e_v0870.py`, at 390 px and 1280 px), **all pass**:
  - the page saves Office downloads as "DOC-2026-0001 Exam timetable 390.pdf";
  - a PDF picked with no type is accepted and becomes ".pdf";
  - a type-less file that is not a PDF, JPG or PNG is still refused.
- `e2e_v0858`, `e2e_v0859`, `e2e_navigation` and `e2e_permissions` still pass.
- **`e2e_ui` fails, but not because of this change.** It fails the same way on the code before this change, at its first step (adding a
  person whose email is taken, in People). It needs a look on its own.
- **Not tested on a real iPhone.** After deploying, download an Office document on an iPhone and upload it as a slip. An older file saved
  without a type should also upload now.
