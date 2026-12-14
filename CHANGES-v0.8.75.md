# v0.8.75: Record payment shows the registration fee next to the monthly fees

Asked: "The record payment section should show all the types of fees paid, with the reg and monthly fee", then: "Just the reg fee and
monthly fee would be fine for now to show on the grid."

No database change.

## Fees → Record payment → Fee status by batch
- Each batch's table has a **Registration fee** column after the months. It shows the student's registration fee with the same marks as a
  month: paid, part paid, slip sent, not paid, overdue or waived. Tap a red or yellow registration fee to fill in the payment form below,
  as with a month.
- The **Paid / not paid**, **Collected** and **To pay** rows have a Registration fee total too.
- A registration fee is shown:
  - for every student who is in the table for the months shown;
  - or when it is still to pay, so an unpaid registration fee is never hidden;
  - or when it fell due in the months shown.
- **Month columns hold monthly fees only.** That includes hand-made invoices of the type "Monthly fees". Before, a hand-made invoice of
  another type with a batch (for example books) was added into that month's cell. Now it stays off the grid, like the other fee types; all
  of these are still listed under **Other invoices** and in Fees → Invoices.
- **Download PDF** and **Download Excel** have the Registration fee column. Finance → Download the registry does too, in its payment history
  sheets.

## Server
- `GET /api/fees/status-grid` (and `.pdf`, `.xlsx`): each batch has `extras` (now one item: `{"key": "reg", "label": "Registration fee"}`).
  Each student's `cells`, and the batch's `months` and `counts`, have a `"reg"` entry like a month.
- The column comes from invoices of the kind `registration`, and from hand-made invoices whose type is Registration fee.

## For the next session
- `fees.py` `grid_data()`: `col(r)` decides the column of each invoice. Other fee types return no column. To show them later, return
  `f"rt:{rt_id}"` with the type's name, and they become extra columns.
- `static/fees.js` `fxGrid()`: `cols` = the months plus `b.extras`; `colName()` gives the heading.

## Checks run
- **Unit tests:** whole suite, **654 pass**. The two phone-notification tests from v0.8.70 still fail only on the test machine, because
  `pywebpush` is not installed there.
- **New `tests/test_v0875.py`** (4 tests):
  - the Registration fee column, paid and unpaid, with its totals and counts;
  - books stay off the grid and out of the month;
  - invoices with no batch are not shown;
  - an unpaid registration fee shows outside the months shown;
  - the Excel has the column, and the PDF works.
- **Browser: new `tests/e2e_v0875.py`**, at 390 px and 1280 px, **all pass**:
  - the Registration fee column comes after the months, with no Books column;
  - the unpaid 150 is shown;
  - tapping it fills in the payment form.
- Also re-run and passing: `e2e_v0872`, `e2e_v0864`, `e2e_mark_paid`.
- **Not tested:** PostgreSQL and the live site.
