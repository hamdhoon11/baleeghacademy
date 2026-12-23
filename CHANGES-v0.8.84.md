# v0.8.84: Classroom → Outline and rules (course outline, rules and regulations)

Asked: a section in the classrooms where the academy can upload the course outline and the rules and regulations, for students and teachers
to view.

**Database change (added on its own when the new version starts):** one new empty table, `class_docs`. Nothing existing changes.

## Classroom → Outline and rules (new tab, between Gradebook and Materials)
- **Admins (with Classroom)** upload a file: PDF, Word, PowerPoint or a photo.
  - **Type:** Course outline, or Rules and regulations.
  - **Who sees it:** all batches of this course (new batches included), only this batch, or every batch of the academy. An outline starts on
    "all batches of the course" and rules start on "every batch"; both can be changed before uploading.
  - Title and note are optional. With no title it is called "Course outline" or "Rules and regulations".
- **Teachers** see the same tab for the batches they teach. They can open and download, not upload or delete.
- **Students** have no Classroom, so the documents are at the **top of their Materials page**. Only students actively enrolled see them.
- Students and teachers get a **notification** when something is uploaded; tapping it opens the right place. Closed batches are not told.
- **My files** lists them too.
- **To replace a file:** delete the old one and upload the new one. Delete asks first, and says so when it is removed for every batch.

## Good to know
- A batch or course that has its own outline or rules cannot be deleted until they are deleted.
- The activity log records uploads and deletes. Clear data and the missing-files check include them.
- A substitute teacher does not see them, the same as Materials.
- A student whose account is limited and has no Materials permission does not see them.

## For the next session
- **`classdocs.py`** (new, registered from `learning.py`, which gives it its own `my_batches`, `save_file`, `rm`, `send_private`):
  `GET/POST /api/class-docs`, `DELETE /api/class-docs/<id>`, `GET /api/class-docs/<id>/file`. `visible(batches)` is the one rule for who sees what.
- **`static/learning.js`:** `CT.class_docs`, `docRow`, `docFor`, `DO.cdOpen`, `DO.cdDel`; `views.materials` shows the panel `#cdp`.
- **`static/notify.js`:** a link can have a third part: `classroom:<batch>:docs` opens this tab.
- **`sw.js`:** VERSION v0.8.84.

## Checks run
- **Unit tests:** whole suite, **687**. One failed on a missing screen text; it was added and that test passes. The two push tests that failed
  in earlier sessions pass when `pywebpush` is installed.
- New **`tests/test_v0884.py`** (6 tests): who sees each choice, who may upload and delete, notifications, file checks, My files, a dropped
  student, and deleting a batch.
- **Browser:** new `tests/e2e_v0884.py` at 390 px and 1280 px, all pass. `e2e_navigation`, `e2e_permissions`, `e2e_browser` and `e2e_v0873`
  still pass. `e2e_ui` stops at its line 33 with and without this change.
- **PostgreSQL 16 (a local copy):** upgraded from v0.8.83, then upload, view, download, notifications and delete all worked.
- **Not tested:** the live site.
