# v0.8.73: Teachers' room → Test papers (upload, head teacher review and comments)

Asked: a section in the Teachers' room where teachers upload the test papers they prepare. The head teacher reviews them and gives
comments. Only the teacher who uploaded a paper, the head teacher and the admins can see it.

## Database change (added on its own when the new version starts)
Three new empty tables: `test_papers`, `test_paper_files` (every version), `test_paper_comments`. Nothing existing changes.

## Teachers' room → Test papers (new tab, next to Teachers' guide)
**Who sees a paper:**
- the teacher who uploaded it;
- every head teacher (chosen by an admin under Teachers' room → Head teachers, as since v0.8.58);
- the admins of the Teachers' room.

Other teachers do not see it in the list, and opening its address, file or comments directly answers "not found". Students never reach
any part of it.

**A teacher:**
- **Upload a test paper:** title, batch (optional), test date (optional), notes for the head teacher (optional), and the file (PDF, Word
  or a photo, the same checks and size limit as the Teachers' guide). It shows as **To review**, and the head teachers get a notification.
- Sees their own papers with the status: **To review**, **Needs changes** or **Approved**.
- **Upload corrected version** after changes are asked, with a note on what changed. Versions 1, 2, 3… are all kept and can each be
  opened. The paper goes back to **To review** and the reviewer is told.
- Replies with a comment; **Edit** changes the title, batch, date and notes; **Delete** works until the paper is approved.

**A head teacher (or an admin):**
- Sees every teacher's papers, with **To review** first. Filters: status, teacher, and a search by title or teacher.
- Opens the paper, opens any version, writes a review, then presses **Approve**, **Needs changes** (a comment is required) or
  **Comment only**. The teacher gets a notification, and tapping it opens that paper.
- A head teacher's own paper is reviewed by another head teacher or an admin. With no other head teacher, the admins are told.

**Admins** can also delete any paper, approved ones included.

**Other details:**
- When there is no head teacher yet, new papers go to the admins, and the tab says so.
- The activity log records uploading, new versions, approvals, changes asked, edits and deletes.
- Deleting a paper removes every version's file.
- Removing a teacher from the portal keeps their papers, moved to the admin who removes them (the academy keeps its exam papers). Comments
  stay, without the name of a removed writer.
- Settings → Clear data clears test papers too. Storage health (missing files) checks test paper files.

## Server
New `testpapers.py`, registered from `staffroom.py` (it uses the room's own file checks and private storage area):
`GET/POST /api/staff/papers`, `GET/PATCH/DELETE /api/staff/papers/<id>`, `POST /api/staff/papers/<id>/versions`,
`POST /api/staff/papers/<id>/comments` `{body, decision: "" | "approved" | "changes"}`, `GET /api/staff/papers/<id>/files/<version id>`.
Notification link `staff_room:<paper id>`.

## For the next session
- `static/staffroom.js`: `srPapers()`, `tpDetail()`, `TP` (filters), `SR.paper` (the open paper), `S.srPaper` (set by a notification link).
- `removeperson.py` PLAN has the four new user columns; `resetdata.py` and `filecheck.py` list the new tables.

## Checks run
- **Unit tests:** whole suite, **650 pass**. The two phone-notification tests from v0.8.70 still fail on the test machine only, because
  `pywebpush` is not installed there.
- **New `tests/test_v0873.py`** (4 tests):
  - who sees a paper and its files (teacher, head teacher, admin: yes; another teacher: not found; a student: refused);
  - the whole cycle: needs changes (a reason is required), corrected version, approve, with the notifications;
  - a head teacher cannot approve their own paper;
  - editing and the delete rules;
  - upload checks (no title, no file, a fake PDF) and filters;
  - removing a teacher keeps the paper.
- `test_session32` (security map) lists the new routes.
- **Browser: new `tests/e2e_v0873.py`**, **all pass**:
  - a teacher uploads at 390 px;
  - another teacher sees nothing;
  - the head teacher asks for changes at 1280 px;
  - the teacher opens the notification and uploads version 2;
  - the head teacher sees it and approves;
  - the teacher can no longer delete it;
  - the admin sees it.
- Also re-run and passing: `e2e_v0858` (Teachers' room).
- **Not tested:** PostgreSQL and the live site.
