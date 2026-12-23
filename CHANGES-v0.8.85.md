# v0.8.85: Final tests with an invigilator

Asked: a final test section in the classroom with the rules; a new position, the academy invigilator, who joins the test from the admin side;
the admin puts in the test link and the test settings; a test area in the portal that a student can open only with special access from an admin,
with the camera on and the time remaining; and a room like Google Meet where the invigilator watches the students.

Builds on v0.8.84 (Classroom → Outline and rules, pull request #52). Merge #52 first.

**Database change: additive only.** Six new tables (`final_tests` and `final_test_...`) are added when the new version starts, and the accounts table
accepts the new position. No existing row changes.

## The new position: Invigilator
- **Make her account in People:** Add person, role **Invigilator**. Her sign-in ID looks like BAL/I/001.
- **She sees one tab, Final test,** and in it only the tests an admin chose her for. Every other part of the portal refuses her: fees, student records,
  classes, messages between staff.

## For admins: Classroom → Final test (and the new tab Final test)
- **Set up a final test:** batch, title, link to the test, date, start time, length, invigilators.
  - Also: how early the area opens, the latest entry, the minutes to press Submit after the time is up, camera required / optional / off,
    microphone on or off, and whether the test opens inside the test area or in a new tab.
  - The rules are filled in with the standard ones. Change them for one test here, or for all tests in **Settings → Final test**.
- **Who may enter:** give access to all students of the batch with one tap, or one by one. Each is notified. Until then the test is locked.
- **The link** can be added or changed at any time. Students receive it only when the test starts. Teachers and the invigilator never see it.
- **After the test:** when each student entered and finished, how often they left the page, and a log of everything that happened.
- An admin limited to certain areas needs the new area **Final test** ticked in People. A full admin has it.

## For students: the tab Final test
1. Read the rules, turn the camera on, tick "I accept", press **Enter the test area**.
2. Before the start: a countdown. At the start the test appears by itself.
3. The **time remaining** is always at the top, with a warning at 10, 5 and 1 minute.
4. **Raise hand** and **Messages** reach the invigilator. The invigilator's voice is heard when she talks.
5. When the time is up there are 2 minutes (or what the admin chose) to press Submit. Then the area closes.

Everyone's time ends at the same moment; entering late gives no extra time. After a lost connection or a reload the student can go back in.

## For the invigilator: the test room
- One tile per student with the **live camera**, and who is not here yet.
- An alert when a student **leaves the test page**, turns the camera off, loses the connection or raises a hand.
- For one student: Enlarge, Listen, Talk, Message, add time, Remove (with a reason) and Let back in. Late students can be let in.
- For everyone: Talk, Message, Add time, End the test.
- Admins with the area can open the same room.

## Good to know
- **Nothing is recorded.** The live picture goes straight from the student to the invigilator. Where a network blocks that, the portal shows a **still
  picture** every few seconds instead; only the newest is kept, and it is deleted when the student finishes.
- **Google Forms:** use the long link (docs.google.com/forms/...). In the form's settings turn off "Limit to 1 response" and anything that needs a Google
  sign-in. Close the form yourself after the test: someone who copied the link could still open it.
- **What it cannot do:** it cannot see a second phone or a book outside the camera's view, and it cannot stop a screenshot.
- **"In a new tab":** the portal then cannot tell when a student goes elsewhere, and a phone may stop the camera. "Inside the test area" is better.
- **Many students:** each live picture uses about 0.2 Mbps of the invigilator's internet. For 20 students use a computer with a good connection.
- **Optional:** Settings → Final test has a place for a video relay (TURN) server. With one, live video also works on strict mobile networks.

## For the next session
- **`finaltest.py`:** all routes (`/api/final-tests/...`); its header explains times, access and the camera notes. `clock()` and `phase()` decide everything.
- **`static/finaltest.js`:** `views.final_test`, `CT.final_test`, and `FT` (the two live rooms). The rooms are in `#ftroom`, outside `#root`, so a redraw of the
  portal never touches the camera or the test.
- **Camera:** the invigilator's page sends `want`, the student's page answers with `offer`, then `answer`, as rows in `final_test_signals` that each side polls
  (Vercel has no sockets). Not live after 8 seconds: `snap` asks for still pictures.
- **Role `invigilator`:** `app.auth()` refuses it on every route that does not name it, except `INVIGILATOR_PATHS`. `dbx.upgrade_v0885` loosens the role rule.
- `settings_schema.py`: area `final_test`, settings `final_test_rules`, `turn_url`, `turn_username`, `turn_credential`.

## Checks run
- **Unit tests:** whole suite together with v0.8.84, **696, all pass**, run one after the other. Run in parallel (`pytest -n 2`) some clash with each other;
  that was so before this version.
- **New `tests/test_v0885.py`** (9 tests): the position and everything it is refused, setting up, access, times and the link, late entry, one device at a
  time, extra time, removing, messages, still pictures, the camera notes (nobody can write as someone else), removing people, upgrading an older database.
- `e2e_v0884` (Outline and rules), `e2e_navigation`, `e2e_permissions` and `e2e_presence` still pass.
- **Browser: new `tests/e2e_v0885.py`**, three people at once with Chrome's pretend camera, student at 390 px and 1280 px, **all pass**: the account, the setup,
  locked and given access, the camera check, live pictures over a real WebRTC connection, start, leaving the page, hand, messages, added time, voice, listening,
  camera off and on, reload, still pictures when live is blocked, remove and let back in, finish, end and close.
- **PostgreSQL 16:** the new unit tests pass on it, and a v0.8.83 database upgrades.
- **Not tested:** real phones (iPhone and Android), a real Google Form inside the test area, mobile networks, the live Vercel site, and a full class at once.
  **Do a practice test with two or three students first.**
