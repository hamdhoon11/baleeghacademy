# v0.8.76: Office → Notes (admins keep notes and keep track of them)

Asked: "Include a notes section in the office where admin can keep notes and keep track of them."

This version builds on v0.8.74. It does not depend on the other open pull request, #43 (v0.8.75, registration fee in Record payment); either can be merged first.

**Database change: additive only.** It is made automatically when the new version starts:
- one new table, `office_notes`;
- no existing table or row changes.

## Office → Notes (admins only)
A new sub-tab after Tasks. Admins need the Office area, as for the rest of the Office. Teachers do not see Notes.

- **Take a note…** opens the editor:
  - title and text;
  - **who can see it**;
  - colour (white, yellow, green, blue, pink, purple);
  - due date (optional);
  - "Remind me on the due date" (on by default);
  - "Pin to the top".
- **Who can see it:**
  - **🔒 Only me:** a private note. Nobody else can read it, not even the superadmin.
  - **👥 All admins (shared):** every admin with the Office area can read it, edit it, tick it and mark it done. The card shows who wrote it
    and who edited it last.
  - Only the writer can switch a note between private and shared.
- **Checklists:** start a line with `[ ]`, for example `[ ] Call the printer`, and it becomes a tick box on the card. Ticking it saves at
  once, the card shows how many are done (☑ 2/5), and ticked lines are crossed out.
- **Keeping track:**
  - **Mark done** moves a note to **Done**, recording who and when; **Reopen** brings it back.
  - The list shows **Open (n)**, **Done (n)** or **All**.
  - **Show:** all my notes and shared notes, only my private notes, or only shared notes.
  - Search looks in titles and text.
- **Order:**
  - pinned notes first;
  - then open notes with a due date, the earliest first;
  - then the most recently changed.
- **Due dates:**
  - The card shows 📅 and the date: amber **Today**, or red **Overdue**.
  - A line at the top counts notes due today or overdue.
  - The count is added to the Office badge and to the Notes tab.
- **Reminders:** the daily reminder run (the same one as fee and assignment reminders) sends the note's **writer** "Note due today: …" on
  the due date, and "Note overdue: …" each day after while the note is still open. Each goes to the bell and pops up on the phone.
  Tapping it opens Notes at that note. Turn "Remind me" off to stop them.
- **Deleting:**
  - A private note: its writer.
  - A shared note: its writer or the superadmin.

  The note is hidden, but the row is kept.
- **Notes look like sticky notes:** cards in columns (one column on a phone), in the note's colour. A pin sits in the corner.

## The activity log
- **Shared notes:** every change is in Office → Activity and the activity log, with who did it:
  - written, changed, ticked, done, reopened, shared, made private, deleted.
- **Private notes are never written to the activity log,** because other admins can read the log.

## Removing a person, and Clear portal data
- **Removing an admin:**
  - their **private** notes are deleted;
  - their **shared** notes stay and move to the admin who removes them.

  The "what will be removed" list counts their private notes.
- **Clear portal data** also clears Office notes.

## For the next session
- **`office.py`, the notes section:**
  - `GET/POST /api/office/notes`, `PATCH/DELETE /api/office/notes/<id>`.
  - `POST /api/office/notes/<id>/check {item, done}` ticks the n-th checklist line on the server, so two admins ticking at once do not
    overwrite each other.
  - `notes_due()` is the daily reminder, registered through the new hook `app.extensions["daily_reminders"]`, which `notify.run_reminders`
    calls; the result has `office_notes`.
- **`/api/office/summary`** adds `notes_due`.
- **`static/office.js`:**
  - `ofNotes`, `ofNoteCard`, `ofNoteBody` (checklists), `DO.ofNote*`.
  - A notification link `office:n<id>` opens Notes and highlights the note.
- **`removeperson.py`:** private notes are deleted first, then `office_notes.created_by` moves to the remover (OWNER).
- **`sw.js`:** VERSION v0.8.76.

## Checks run
- **Unit tests:** whole suite, **655, all pass**. Three new tests in `tests/test_v0870.py`:
  - **private and shared:**
    - the superadmin cannot read or edit a private note;
    - another admin edits and ticks a shared note;
    - only the writer makes it private;
    - done, reopen, filters and search;
    - delete rights;
    - the activity log has the shared note's history and nothing of the private note;
  - **due reminders:**
    - due today and overdue are reminded, with the right link;
    - a note with "Remind me" off, and a note due later, are not;
    - each reminder pops up on the phone;
    - running it twice the same day adds nothing;
    - done notes stop counting;
  - **removing an admin:** their private note is deleted, and their shared note moves to the remover.
- **Browser:** `tests/e2e_v0870.py`, now also checking Notes at 390 px and 1280 px. **All pass**:
  - a teacher has no Notes;
  - a shared yellow note with a checklist;
  - ticking saves and updates the count;
  - the tick box sits beside its text;
  - Mark done moves the note to Done.
- `e2e_v0858`, `e2e_v0873`, `e2e_v0859`, `e2e_navigation` and `e2e_permissions` still pass.
- **Not tested:** PostgreSQL and the live site.
