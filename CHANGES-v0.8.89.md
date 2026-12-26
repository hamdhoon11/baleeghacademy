# v0.8.89: Results that follow the course

Asked: students should see their results from graded assignments, tutorials, class test and final test, depending on the course: Arabic Level 1 has a
class test and a final test, Dhivehi Level 1 is different. The Arabic class tests were held on Google Meet, and the teacher has the marks.

Builds on v0.8.88.

**Database change: additive only.** Two new empty tables (`course_result_parts`, `final_results`) and two columns (`assignments.result_part`,
`courses.pass_mark`) are added when the new version starts. No existing mark changes. A course without a setup looks as it did before.

## Setting up a course (admins): Courses → Edit → How results are counted
- Enter how many of the 100 marks each part is worth. Leave a part empty when the course does not have it. The marks must add up to 100.
- **Parts:** Class work and homework, Tutorials, Assignments, Class test, Final test. The **pass mark** is there too (50 to start with).
- **Dhivehi Level 1:** class work 10, tutorials 10, assignments 20, class test empty, final test 60, pass mark 50.
- **Arabic Level 1:** the academy enters its own marks.

## Entering marks (teachers): Classroom → Assignments
- **Type** now has four choices: Assignment, Class work or homework, Test / quiz (the class test) and Final test (one held outside the portal).
- **A test already held**, for example on Google Meet: choose Test / quiz, enter the date it was held and the total marks, then open it and enter each student's
  mark. With a past date, students are not told "New test"; each is told their result when the mark is saved.
- **Change type** moves work entered under the wrong type. Its marks stay.
- A test from the Final test tab counts as the final test by itself, after its grades are approved.

## What students see: Progress
- Only the parts of their own course, with each graded item, the teacher's comment and the marks, for example "Class test 22.5 / 30".
- **Marks so far** counts only graded work. A quiz in a course without a class test is shown apart and does not count.
- After publishing: the **final result** out of 100, and whether the pass mark is reached.

## Publishing (admins): Classroom → Gradebook → Results
- The list shows each student's marks, attendance, and what is missing.
- **Publish final results** gives a result to every student who is ready. Class work, tutorials and assignments not handed in count as **0**; the page says how many first.
- A student with work still to grade, or with no mark for a test, gets no final result yet.
- A published result stays as it is when a mark changes later. The list then says "Marks changed since": press **Publish again**. **Take results back** hides them.
- Teachers see the list but cannot publish. The gradebook Excel and PDF have the new columns.

## Good to know
- **Attendance is not part of the result.** A student below 80% can still show "Pass mark reached": check attendance before giving certificates.
- **Tutorials** count when they are posted for the course (not "general") with "Marks out of", between the batch's start date and its test date. Set the start date on the batch.
- A student who joined late has 0 for earlier work without a mark. Teachers can enter a mark for assignments and class work.

## For the next session
- **`results.py`**: header explains the rules; `scheme`, `work`, `result`, `for_student`, `batch_results`. Registered from `learning.py`.
- **Front end:** `resStat`, `resPanel`, `resBatch` in learning.js; `rsPanel`, `rsWire` in admin.js.
- Home, to-do and reminders no longer ask for work that already has a mark.

## Checks run
- **Unit tests:** whole suite, 716, all pass. New `tests/test_v0889.py` (8 tests).
- **PostgreSQL 16:** upgrade from the v0.8.88 layout, setup, marks, publishing and taking back.
- **Browser:** new `tests/e2e_v0889.py` at 390 px and 1280 px, all pass.
- **Not tested:** the live site.
