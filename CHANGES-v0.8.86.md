# v0.8.86: Final test: question paper, reading time, handing in, and grading with approval

Asked: attach a file for the test; 10 minutes to read the paper before the real time starts, editable by the admin; 10 minutes at the end to scan
and upload the working paper; the invigilator checks the papers and sends them on; the admin approves; the teacher then sees and grades them; the
results go to the student's gradebook after the admin approves the grades.

Builds on v0.8.85.

**Database change: additive only.** One new table (`final_test_files`) and new columns on `final_tests` and `final_test_students` are added when the
new version starts. No existing row changes. A test set up before this version keeps working as it was: no reading time and no uploads, until you
change its setup.

## Setting up (admins)
- **Question paper:** a PDF, JPG or PNG, up to 4 MB. Save a Word file as PDF first. Students see it only when the reading time starts. A wrong paper can be
  replaced, also during the test; students are told.
- **Reading time** (10 minutes), **writing time** (60), **hand-in time** (10) and **marks for the whole test** (100) can all be changed on each test.
- The start time you enter is the start of the **reading time**. A test without a question paper has no reading time.
- An online test (Google Form) still works, alone or together with a paper.
- The standard rules have new lines about reading, stopping and handing in. If you changed the rules in Settings, yours are kept: add these yourself.

## In the test (students)
1. **Reading time:** the paper opens in the test area, on phones too, with + and − to change the size.
2. **Writing time** starts by itself. **Stop writing and hand in** lets a student finish early; their hand-in time starts then.
3. **Hand-in time:** the paper closes. The student takes photos of the pages or chooses a PDF, checks the list and presses **Hand in**. Photos are made
   smaller before sending. If the time runs out, what was uploaded counts.
- Using the phone to scan is not reported as leaving the page, and the camera may be off while handing in.
- The invigilator sees who is handing in and how many files arrived. **+ Time** then gives more time to upload.

## After the test
| Step | Who | What |
|---|---|---|
| 1 | Invigilator | opens the pages, adds one a student could not upload, takes away a wrong one, and **sends** them to the admin |
| 2 | Admin | **approves**, or sends them back with a reason. Only now does the teacher see them |
| 3 | Teacher | Classroom → Final test: grade and feedback for each student, then **sends** the grades |
| 4 | Admin | **approves** the grades, or sends them back with a reason |
| 5 | Student | sees the result in the gradebook (Progress) and in Final test, and is notified |

- Each person is notified when it is their turn, and the admin's Dashboard shows what waits. "All" buttons do a whole class at once.
- The invigilator never sees grades. The teacher and student see nothing before the approval that comes before them.
- **To correct an approved grade:** the admin opens it and sends it back to the teacher. The old grade stays until the new one is approved.
- The grades of a final test cannot be entered or changed in Classroom → Assignments, so nobody can go around the approval.
- **Deleting a test** also deletes its pages and takes its grades out of the gradebook. The page says so first.

## Good to know
- The pages are kept in the portal's database (about 0.2 to 0.5 MB for each photo). Twenty students with six pages is about 40 MB: check the space of
  your database plan. Settings → Files and storage shows the total.

## For the next session
- **`finalpapers.py`** (registered from `finaltest.py`): paper, uploads, `STEPS` (send, return, approve, submit, return_grades, publish), `to_gradebook()`.
  `final_test_students.work` holds the step. The gradebook entry is an `assignments` row of kind test, `final_tests.assignment_id`.
- **`finaltest.clock()`** has `writes` (end of reading) and a new phase `reading`. `wrote_at` = stopped early, `handin_extra` = more upload time.
- **`learning.of_final_test()`** closes the ordinary grade, edit, delete and submit routes for that entry.
- **`static/finaltest.js`:** `ftDraw` (PDF or picture), `ftShrink`, `ftPapers` (one list for all three roles). `static/vendor/` is pdf.js 4.10.38 (Apache-2.0),
  loaded only when a PDF is opened.
- Notification link `classroom:<batch>:final` opens the teacher's Final test tab.

## Checks run
- **Unit tests:** whole suite, **702, all pass**, run one after the other.
- **New `tests/test_v0886.py`** (6 tests), also run on **PostgreSQL 16**, where a v0.8.85 database with a test in it was upgraded too.
- **Browser: new `tests/e2e_v0886.py`**, all pass: admin, invigilator, teacher and two students (one with a phone screen) from the question paper to the gradebook.
- `e2e_v0885` (the online test), `e2e_navigation` and `e2e_permissions` still pass.
- **Not tested:** real phones (taking a photo with the phone's camera during a test), a scanned Arabic or Dhivehi paper, the live site, a full class at once.
  **Do a practice test with two or three students first.**
