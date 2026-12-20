# v0.8.82: a batch's last class date and test date, and "closed for applications"

Asked: "There should be a way to select the batch last class dates and classes should not be shown after that, it should show the test date
after that, and it should generate any invoices for students after the date. And in the apply for it is showing the batches that are running,
but there should be an option to select running but closed for applications in batch settings."

Read as: **no** invoices are made for months after the last class (the opposite would bill students for months with no classes).

This version builds on v0.8.81.

**Database change: additive only.** It is made automatically when the new version starts:
- four new columns on `batches`: `last_class_date`, `test_date`, `test_time` (empty) and `apply_closed` (0) for every existing batch;
- no existing row changes, so nothing behaves differently until a date is set or the box is ticked.

## Batches → Edit
- **Closed for applications** (tick box under Status). The batch keeps its status (open or running) and its students, classes and invoices,
  but it is not offered on the apply form.
- **End of the batch:** **Last class date**, **Test date** and **Test time** (the time is optional; empty = the batch's class time).
  The last class date cannot be before the start date; a test time needs a test date.
- **Saving a last class date when invoices already exist for later months:** they are not changed. The message says how many are unpaid,
  so they can be voided in Fees.
- **The batch list** tags each batch: "Closed for applications", "Last class <date>" (or "Classes ended <date>" once it has passed) and
  "Test <date>".

## Classes after the last class date
- **Not shown** anywhere: Timetable, Home ("Next class", "This week", today's classes), the batch's schedule in Classroom, the teacher's
  attendance to-do and the dashboard's upcoming-class counts. Extra classes added for later dates are hidden too; a class that already has
  attendance is still shown.
- **The test is shown instead**, on its date, with a "Test" tag and no Join or Cancel button:
  - Timetable and the batch's schedule list it;
  - Home: when the test is the next thing, the card says **"Next: test"** with the date and time and "classes ended on <date>";
  - Home after the test: "classes ended on <date> · test was on <date>".
- The Classroom schedule shows "Last class: <date>" (or "classes ended on") and the test date above the list.

## Invoices
- **No monthly invoice is made for a month after the month of the last class.** The month of the last class is still billed in full.
- This covers: Generate (the skip list shows the reason "The batch's last class was before this month"), the daily automatic generation,
  the first invoice on enrolment, back-billing a student added late, and **Pay for months**, where later months are greyed out as
  "After the last class" and refused by the server.
- **Fees → New invoice** (manual) is not limited, for the rare case it is needed. The registration fee is unchanged.

## Apply form
- Batches that are **closed for applications**, **closed**, or whose **last class date has passed** are not listed under "Preferred batch".
- Sending one of them anyway is refused: "This batch is not taking applications. Choose another batch or No preference."
- Admissions can still assign an applicant to any batch.

## For the next session
- **`app.py`:**
  - `mv_today()`;
  - `batch_fields_problem` checks the four fields;
  - create and PATCH `/api/batches` accept them;
  - PATCH answers `warning: open_invoices_after_end`, `open_after_end` and `message`;
  - `/api/public/batches` and `/api/public/apply` check `apply_closed` and `last_class_date`.
- **`learning.py`:**
  - `BQ` has the new columns;
  - `occurrences()` gives each item `kind` ("class" or "test") and `last_class_date`;
  - the attendance to-do and the class counts use `kind == "class"` only;
  - `/api/my/home` gives `classes_ended`.
- **`fees.py`:**
  - `after_end(e, period)`, used by `generate`, `first_invoice_result`, `back_bill` and `invoice_for_month`;
  - the skip reason is `batch_ended`;
  - pay-months months carry `after_end`, and each enrolment carries `last_class_date`.
- **Front end:**
  - `static/admin.js`: batch editor (`be_ac`, `be_ld`, `be_td`, `be_tt`) and the tags in the batch list;
  - `static/learning.js`: `testWhen`, `testRow`, `endedHtml`;
  - `static/fees.js`: `.pmm.end`;
  - CSS in `index.html`: `.tt-i.test`, `.cl.test`, `.pmm.end`.
- **Not done:** the batches Excel import and export do not have the new columns yet.
- **`sw.js`:** VERSION v0.8.82.

## Checks run
- **Unit tests:** whole suite, **679**. All pass except the same two push-notification tests in `test_v0870` that already failed before this
  change in this environment.
- The new **`tests/test_v0882.py`** (4 tests) checks:
  - **validation:** a bad date, a last class date before the start date, a bad test time, a test time without a test date;
  - **invoices:**
    - the warning about the existing December invoice;
    - Generate skips December with `batch_ended` and still bills November;
    - Pay for months marks and refuses later months;
    - a late-added student is back-billed only up to the last class month;
  - **classes:**
    - the timetable stops at the last class date, and extra classes after it are hidden;
    - the test is shown at its time, with no link;
    - Home for the student and the teacher shows the test next, then "test done";
    - with no test time, the class time is used;
  - **applications:**
    - a closed batch stays running but leaves the public list, and applying to it is refused;
    - a batch whose last class has passed is treated the same;
    - creating a batch with the box ticked.
- **Browser** (`tests/e2e_v0882.py`, at 390 px and 1280 px), **all pass**:
  - the editor saves the fields and the list tags the batch;
  - the apply form drops the batch;
  - the student's Home shows "Next: test" and "classes ended";
  - the timetable shows the test and no classes after the last date.
- `e2e_navigation`, `e2e_permissions`, `e2e_v0867` and `e2e_round3` still pass.
- **Not tested:** PostgreSQL and the live site.
