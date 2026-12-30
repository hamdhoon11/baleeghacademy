# v0.8.90: All classes: the chairman sees every teacher's classes and test papers

Asked: a special permission for a teacher who can see all course information from the other teachers too. The academy's chairman is also a teacher;
he should be able to check the test papers other teachers upload and comment on them.

Builds on v0.8.89. **No database change.** Nobody has the permission until an admin gives it.

## Giving it (a full admin)
1. People → the chairman → Edit → Teacher permissions → **Limited to the areas ticked below**.
2. Tick **All classes**. Keep **Classroom** and **Teachers' room** ticked: it needs both.
3. Save. It works at once; unticking it takes it away at once.

When a teacher has "Everything a teacher has" and you choose Limited, the boxes now start ticked with what that teacher has today (they used to start empty).

## What he gets
- **New tab All classes:** every batch by course, with its teacher, days and number of students. Search, choose a teacher, or show closed classes.
- **Opening a class:** attendance, assignments with students' work and marks, gradebook and results, outline and rules, materials, recordings, tutorials with
  answers, schedule with the class link, and final tests. All of it is **view only**; the server refuses changes too.
- **Test papers** (Teachers' room): every teacher's papers, every version, and a comment box. The teacher is notified of his comment, and he is notified of the
  teacher's reply.
- His own classes, Home, to-do list and Classroom are as before.

## What he does not get
- **Approve** or **Needs changes** on test papers: that stays with head teachers and admins. To give him that too: Teachers' room → Head teachers.
- Fees, finance, other teachers' earnings, the student and teacher information directories, or People.
- The question paper of a final test before the test is over. This is the same rule as for the class's own teacher.
- A notification for each new test paper. Those go to the head teachers.

## Teachers are told
The Test papers page now says that a teacher with the "All classes" permission, such as the chairman, can also see their papers.

## For the next session
- Area and tab `all_classes`, in `OPT_IN` (`settings_schema.py`). `learning.reads_all()` is true only for a GET, so `manage()` refuses every change.
  `teacher_batches()` still means "my own batches". A new class route that uses `manage()` or `viewable()` follows the rule by itself.
- `views.all_classes` gives the `CT.*` screens a batch with `ro: true`: a new form or button there must be left out when `b.ro` is set.
- `testpapers.py`: `watcher()`, `sees_all()`.

## Checks run
- **Unit tests:** whole suite, 721, all pass. New `tests/test_v0890.py` (5 tests): 22 reads allowed for him and refused to another teacher; 19 kinds of change
  and a grade import refused with nothing changed; his own work; test papers; taking the permission back.
- **Browser:** new `tests/e2e_v0890.py` at 390 px and 1280 px, all pass. Also re-run and passing: `e2e_v0858`, `v0873`, `v0884`, `v0886`, `v0889`, `permissions`,
  `navigation`, `tutorials`.
- `e2e_ui` fails, and fails at the same place without this change.
- **Not tested:** PostgreSQL (no SQL of a new kind), real phones, the live site.
