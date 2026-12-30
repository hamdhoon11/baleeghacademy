# v0.8.92: The invigilator checks the pages before a student can finish

Asked: after the students hand in, the invigilator sees and checks the pages; after she gives her OK, the student can press Finish.

Builds on v0.8.91.

**Database change: additive only.** Two new columns on `final_test_students` are added when the new version starts. No existing row changes.

## For students
1. Upload the pages and press **Hand in**, as before.
2. The page says that the invigilator is checking. **Finish** is there but cannot be pressed yet. The pages cannot be changed now.
3. After her OK: "Your pages are checked. Press Finish."
4. If she sends them back, the student reads why, corrects the pages and presses Hand in again. There are always at least 5 minutes for this.

## For the invigilator: in the test room
- A student who hands in moves to the top, with the button **Check the pages**. It opens all the pages in the room.
- Press **OK, the student may finish**, or **Send back to the student** and write what to do, for example "Page 2 is not clear".
- An admin can do the same. A teacher in the room sees that a student is waiting, but cannot open the pages or give the OK.

## Good to know
- **The hand-in time does not run out while waiting.** A student who has handed in can wait up to 30 minutes after the hand-in time. The invigilator can still
  open the room then. If nobody checks in that time, the test closes and the pages count as handed in, at the time the student pressed Hand in.
- A student who never presses Hand in is as before: when the time is over, what was uploaded counts.
- **After the test nothing changes:** the invigilator still sends the papers to the admin. Papers with her OK are marked "Checked in the test".
- A test that is only an online form has no pages here, so there is no check and Finish works as before.
- The standard rules say this now. If you changed the rules in Settings, or wrote rules for one test, add the line yourself.

## For the next session
- `check_state` (waiting, ok, back) and `check_note`; `POST /hand-in` in `finalpapers.py`; actions `pages_ok` and `pages_back` in `finaltest.py`; `CHECK_MIN`, `REDO_MIN`.
- `clock(T, st)` adds `CHECK_MIN` to the close while a student waits. `card()` has `room`: the test room can be opened, also after the close.

## Checks run
- **Unit tests:** whole suite, 730, all pass. New `tests/test_v0892.py` (5 tests).
- **Browser:** new `tests/e2e_v0892.py` (student and invigilator, phone and computer sizes), all pass; `e2e_v0886` and `e2e_v0891` too.
- **Not tested:** real phones, PostgreSQL, the live site, a full class handing in at once.
