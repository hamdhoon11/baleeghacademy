# v0.8.93: Final test for several batches and papers; who can see test papers

Asked: students of different batches in the same test area; different test papers for them when needed; students can only look at the paper, not
download it; and test papers in the Teachers' room only for the teacher, the head teacher and the admins, a head teacher's own paper only for that head
teacher and the admins.

Builds on v0.8.92.

**Database change: additive only.** Two new tables (`final_test_papers`, `final_test_batches`) and three empty columns are added when the new version
starts. No existing row changes. A test that is already set up, or running, goes on as it was.

## Several batches in one test (admins)
- **Set up a final test:** choose the first batch, then tick the **Other batches that take the same test**. For a test you already have: Change the setup.
- Everyone has the same start, the same time and the same test room. The invigilator sees the batch of each student.
- **Who may enter** shows the students batch by batch.
- A batch can be taken out only when none of its students has access.

## Different papers (admins)
1. On the test, **Question papers** → **Add another question paper**. Give it a name, for example "Paper B". Students do not see the name.
2. Under **Who may enter**, choose the paper for a whole batch, or for one student.
- Everyone else keeps the main paper. A student who gets access later has the paper of their batch.
- You can change it until the writing time is over; the student's page then opens the other paper. It is written in the test's log.
- A paper that someone still has cannot be removed.
- For online tests, the other paper is another link. All papers of a test have the same times and the same total marks.

## Each teacher, their own students
- In a test with several batches a teacher sees, hears, writes to and grades only the students of their own batches. "Everyone" in a teacher's message is their own
  class. The grade goes to the gradebook of the student's own batch.

## Students can only look at the paper
- The paper is drawn on the page: there is no download button, no link and no picture to save. The right-click menu, saving, copying and printing are off.
- **What no website can stop:** a screenshot, or a photo with another phone. The camera and the rules are for that. A person with technical skill could also still
  get the file from their own browser. A Google Form is Google's page, so its printing and copying cannot be blocked here.

## Teachers' room → Test papers
- **A teacher's paper:** that teacher, the head teachers and the admins.
- **A head teacher's paper:** that head teacher and the admins. Another head teacher does not see it, and an admin reviews it.
- **Changed for the chairman:** "All classes" no longer opens other teachers' test papers (it did since v0.8.90). He still sees the classes. To let him see the
  papers again: Teachers' room → Head teachers → make him a head teacher. He can then also approve them.
- The teacher, head teachers and admins can still download these files, as they need them to review and print.

## For the next session
- `finaltest.py`: `batches(T)`, `batch_of(T, st)`, `teaches(T)`, `own(T, st)`, `seat(tid, sid)`, `paper_of(T, st)`. Never use `T["batch_id"]` alone for a student: it is only the first batch.
- Gradebook entries: `final_tests.assignment_id` for the first batch, `final_test_batches.assignment_id` for the others. `learning.py` and `results.py` read both.
- `final_test_students.paper_id`: NULL = the batch's paper, 0 = the main paper. `testpapers.may_see()` is the one rule for test papers.

## Checks run
- **Unit tests:** whole suite, all pass. New `tests/test_v0893.py` (5 tests); `test_v0873` and `test_v0890` follow the new rule for test papers.
- **PostgreSQL 16:** the final test tests, and an upgrade of a v0.8.92 database with a test running.
- **Browser:** new `tests/e2e_v0893.py`; `e2e_v0886`, `v0890`, `v0891` and `v0892` again. All pass.
- **Not tested:** real phones, the live site, a full class at once.
