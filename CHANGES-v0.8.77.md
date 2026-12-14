# v0.8.77: Deletions and voids: a clear trail, approval of money removals, and a PDF void report

Asked: "create a clear audit trail in the logs section, where if anything is deleted/canceled can be seen by the super admin and have to be
approved to be removed from the portal, this should be a trail where it is exportable as a pdf file or a void report."

Choices made with you:
- **What needs approval:** money only. That is voiding or waiving an invoice, voiding a dropped student's open invoices, reversing a
  payment, deleting an expense and voiding a teacher payment.
- **Who approves:** every full admin, meaning an admin not limited to certain areas.
- **While it waits:** the item stays unchanged and still counted, tagged "Waiting for approval". If it is rejected, nothing changes.
- **A full admin's own removals** go straight through and show in the trail as "Done by a full admin".

Builds on v0.8.76 (Office Notes). Version v0.8.75 (registration fee on the Record payment grid) is separate: pull request #43.

## Database change (added on its own when the new version starts)
One new empty table, `removal_requests`. Nothing existing changes.

## For an admin limited to certain areas (for example Fees and Finance)
- **Pressing Void, Waive, Reverse or Delete** on one of the money items above changes nothing yet. The page says "Sent to a full admin for
  approval. Nothing changes until it is approved."
- The item shows **Waiting for approval**. Bulk Waive / Void on ticked invoices says how many were sent for approval.
- **Fees and Finance** show a **Waiting for a full admin** panel with your requests, each with **Cancel the request**.
- You get a notification when it is approved, rejected or could not be done. Tapping it opens Fees or Finance.
- Asking twice for the same item is refused while the first request waits.

## For a full admin
- Every full admin gets a notification for each request. Fees and Finance say how many are waiting, with **Open**.
- **Activity log** has two tabs: **Activity log** (as before) and **Deletions and voids**.
- **Waiting for your approval:** each request shows what it is, the amount, the reason, who asked and when.
  - **Approve** (with an optional note) makes the change. The original request is run again at that moment, so every check is made on
    today's data. For example, if the invoice was paid meanwhile, the void is refused and the request is marked "Could not be done".
  - **Reject** needs a reason. Nothing changes.
- **The trail** lists everything deleted, voided, waived, reversed or cancelled in the portal:
  - the money requests, with who asked and who approved or rejected them, and when;
  - every other removal from the activity log: deleted people, courses, batches, enrollments, assignments, materials, recordings,
    tutorials, ID copies, expense categories, monthly expenses, family members, ended discounts, interest list entries, Office documents,
    chat messages and shared notes, Notice board posts and comments, Teachers' room files, folders and messages, test papers, substitutes,
    cancelled classes and cleared portal data.

  Each line shows the time (Maldives), what it was, the details and reason, the amount for money, who did or asked for it, and the status.
- **Filters:** from and to dates; Everything or Money only; status; and a search by name, invoice or reason.
- **Totals:** entries, money voided, waived, reversed or deleted (approved or done by a full admin), waiting, and rejected.
- **Download void report (PDF):** the trail as filtered, with the totals and the money removed by kind. Every download is logged.
- Only full admins see this tab and the report. The server refuses everyone else.

## Server
New `removals.py`:
- `gate()` is called by the six money routes after their own checks and just before they change anything. For a limited admin it saves a
  request and answers 202 `{pending: true}`.
- `GET /api/removals`, `GET /api/removals/pending-ids`, `POST /api/removals/<id>/approve|reject|cancel`, `GET /api/removals/trail`,
  `GET /api/removals/trail.pdf`.

The activity log keeps everything as before, plus `removal_requested`, `removal_approved`, `removal_rejected`, `removal_cancelled` and
`removal_failed`. Removing a person keeps their requests without the name; Settings → Clear data clears requests too.

## For the next session
- To make another removal need approval, call `c.removal_gate(action, entity, entity_id, summary, amount)` in its route after the checks,
  and add the action to `LABELS` (and to `MONEY` if it is money).
- On the page: `rmLoad()`, `rmTag(entity, id)`, `rmPanel()`, `rmView()`. In `api()`, a 202 with `pending` throws an error with
  `.pending`; buttons and forms show it as a green notice.

## Checks run
- **Unit tests:** whole suite, **657 pass**. The two phone-notification tests from v0.8.70 still fail only on the test machine, because
  `pywebpush` is not installed there.
- **New `tests/test_v0877.py`** (4 tests):
  - a limited admin's void waits, cannot be asked twice, is approved and done, and appears once in the trail;
  - reject (a reason is needed) and cancel (only by the person who asked);
  - a full admin's delete goes through and is "Done by a full admin";
  - approval runs the checks again: already reversed, so "Could not be done";
  - who sees the trail and the PDF.
- `test_session32` (security map) lists the new routes.
- **Browser: new `tests/e2e_v0877.py`**, **all pass**:
  - an office admin at 390 px voids an invoice: green notice, tag, waiting panel with Cancel, invoice unchanged;
  - a full admin at 1280 px sees the notice in Fees, opens Deletions and voids, approves with a note;
  - the trail shows it approved and asked by the office admin, and the void report PDF downloads.
- Also re-run and passing: `e2e_mark_paid`.
- **Not tested:** PostgreSQL and the live site.
