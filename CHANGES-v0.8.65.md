# v0.8.65: Admissions by course and batch, a seat-offer WhatsApp message, and moving waitlisted applicants

Asked: "In the admissions, show course-wise and batch-wise how many students have applied and who, like a table with status. Also include a
WhatsApp contact message for waitlisted students, where we can contact them with the course info and ask for the registration fee and the
course fee. Also we should be able to change the batch of the waitlisted students and save it."

This version builds on v0.8.64. Merge that pull request first.

**Database change: additive only.** It is made automatically when the new version starts; there is no script to run.
- `applications` gets three columns: `contacted_at`, `contacted_by` and `contact_count`.

## New: Admissions → "By course and batch"
At the top of Admissions you can switch between **Review list**, which is the same screen as before, and **By course and batch**.

- **Show:** Pending and waitlist (the default), All, or one status. You can also choose one course, or all courses.
- **For each course:**
  - how many have applied, with a count for each status (Pending, Waitlist, Approved, Rejected);
  - the registration fee and the monthly fee.
- **For each batch:**
  - its days, time and start date;
  - **seats taken out of the capacity**, and seats left, or **Full**;
  - its own counts by status;
  - a table of the applicants: name, ref and phone, status, the date they applied, their batch, Contact, and Review.
- People who chose no batch are listed under **No batch chosen yet**. Every open batch of the course shows, even one with no applicants, so
  you can see where there are free seats.
- **Download Excel** gives the same rows: course, batch, days, time, seats left, status, applicant, phone, guardian phone, dates, and when they
  were last contacted.

## WhatsApp seat offer (pending and waitlisted applicants)
- **WhatsApp** opens your own WhatsApp to the applicant with the message ready. You press Send. For an applicant under 18, a **Guardian** button
  opens it to the guardian's number too.
- **The standard message has:**
  - the applicant's name and ref;
  - the course and batch, with its days, time and start date;
  - the **registration fee and the first month's course fee**, with their total;
  - your **bank details** (Settings → Fees);
  - a request to send the transfer slip.

  A course with no registration fee only asks for the course fee.
- **Message** shows the text on the page before you open WhatsApp.
- **Your own wording:** Settings → Admissions → "Seat offer message to waitlisted applicants". Placeholders: `{name} {ref} {academy} {course}
  {batch} {days} {time} {start_date} {registration_fee} {monthly_fee} {total} {bank_name} {account_name} {account_number} {seats_left}`.
- Each time WhatsApp is opened it is recorded on the application, and the table shows "WhatsApp opened 5 Dec (2×) · by whom". It is also in the
  activity log as `application_contacted`.

## Changing the batch of a waitlisted (or pending) applicant
- Each pending or waitlisted row has a **batch picker** (each batch shows its seats left) and **Save changes**. The applicant moves to that batch
  at once. The WhatsApp message then uses the new batch's days, time and fees.
- You can choose a batch of **another course**: the course changes with it.
- It uses the same rules as "Correct details": approved and rejected applications cannot be moved. It is in the activity log as
  `edit_application`.
- **Review** opens the usual review panel, where you can approve, reject or delete the ID copies. **Back** returns to the table.

## Checks run
- **Unit tests:** whole suite, **618, all pass**.
- **New `tests/test_v0865.py`** (7 tests):
  - counts and seats;
  - the standard message and your own template;
  - the WhatsApp links, including the guardian's;
  - the contact log;
  - moving to another batch, and to another course's batch;
  - refusals;
  - Excel and permissions;
  - removing the admin who made the contact;
  - the upgrade of an older database.
- **Browser: new `tests/e2e_v0865.py`**, at 390 px and 1280 px, **all pass**:
  - the counts and seats;
  - WhatsApp opens wa.me with the message and records the contact;
  - change the batch and save;
  - the Excel download;
  - Review and Back;
  - no sideways scrolling on a phone.
- Also re-run and passing: `e2e_permissions`, `e2e_navigation`, `e2e_browser`.
- **Not tested:** PostgreSQL, the live Vercel site, and WhatsApp itself. The test machine has no internet; the exact wa.me address and the text
  are checked.
