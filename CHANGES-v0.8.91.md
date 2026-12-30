# v0.8.91: Teachers can join the final test of their own class

Asked: all teachers should be able to join the final test related to them, and talk to the students if needed.

Builds on v0.8.90. **No database change.** Nothing to switch on: every teacher with Classroom has it.

## For teachers
1. Classroom → choose the class → **Final test** → **Join the test room**. The button is there until the test is over.
2. In the room: see each student's live camera, **Listen**, **Talk** to one student or to everyone, write **Messages**, and lower a raised hand.
3. **Leave the room** at any time. The test goes on.

## What stays with the invigilator and the admins
- Adding time, ending the test, removing a student and letting a student in. A teacher does not see these buttons, and the server refuses them.
- Checking the papers before they go to the admin, as before.
- The teacher still does not see the link to the test, or the question paper before the test is over.

## Good to know
- **Only their own class.** A teacher cannot join another teacher's test. This is also so for the chairman with "All classes": he can look at every test's
  details, but joins only the tests of classes he teaches. A substitute teacher cannot join either.
- **Students are told:** the camera text now says that the invigilator, the teacher and the academy's admins can see (and hear) them.
- A teacher's message shows the teacher's name to the student. The invigilator sees all messages, but does not hear what a teacher says by voice.
- Each person watching adds to the student's internet use, about 0.2 Mbps.

## For the next session
- `finaltest.py`: `sit(tid)` = may be in the room (`ROOM` routes: monitor, frame, action `hand_down`, messages, signal). `watch(tid)` = runs the test, and still
  decides who checks the papers (`finalpapers.py`). `monitor` answers `can_control`; the list has `can_join`.

## Checks run
- **Unit tests:** whole suite, 725, all pass. New `tests/test_v0891.py` (4 tests).
- **Browser:** new `tests/e2e_v0891.py` at 390 px and 1280 px with a real live connection, all pass; `e2e_v0885` passes too.
- **Not tested:** real phones, PostgreSQL (no new kind of SQL), the live site.
