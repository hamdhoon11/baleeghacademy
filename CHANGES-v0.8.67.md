# v0.8.67: payments for other months (Pay for months, Move a payment)

Reported: "The payments collected in November were for other months. When recording them, they should not go to November only."

Cause: a payment can only go on an invoice. Months from before students were added to the portal had no invoice, so the only month to choose
was the current one (November).

No database change.

## New: Fees → Record payment → "Pay for months"
1. Choose the **student**, and the course and batch if they have more than one.
2. **Tick the months the money was for.** Each month shows its state: *No invoice yet*, *To pay* (with what is left), *Paid* or *Waived*. Paid
   and waived months cannot be ticked.
   - You can tick any month from 2 years back to 3 months ahead, including months before the student's start date in the portal.
3. The **total** adds up as you tick.
4. Fill in the method, **the date it was really paid**, the reference and the note. You can attach the slip, and tick "Tell the student".
5. Press **Record payment for these months**.

What happens:
- A month with no invoice gets one, at the course fee less any discount. The student gets **no "new invoice to pay"** message for it.
- **Each ticked month is paid in full**, with its own receipt number.
- **One slip** is attached to every payment it covers.
- It is **all or nothing**: if one month cannot be paid (already paid, for example), nothing is saved and the reason is shown.
- With **one month ticked**, you can enter a smaller amount for a part payment.

After that, the payment report (by fee month), the fee grid, the student's statement and teacher earnings all show each month on its own
month.

## New: "Move to another month" on a payment (for the November payments already recorded)
- In Record payment → Payments, every monthly-fee payment has **Move to another month**. Choose the fee month it was really for and write a
  reason.
- **What moves and what stays:**
  - the payment goes to that month's invoice; it is made if missing, without a message to the student;
  - the **receipt number, amount and date paid stay the same**;
  - an attached slip moves with it;
  - the month it moved from is **owed again**. Void that invoice if the student did not attend that month.
- **Refused, with the reason:**
  - a reversed payment;
  - a registration fee or a hand-made invoice;
  - a month already paid;
  - a month with less left to pay than the payment.
- It is in the activity log as `payment_move` (from month → to month, and the reason).

**To fix November:**
1. Fees → Record payment.
2. Set Fee month to November.
3. On each payment that was for another month, press **Move to another month**.

## For the next session
- `fees.py`:
  - `invoice_for_month(eid, month, user_id)` returns the enrolment's invoice for a month, or makes one with `make_invoice(..., tell=False)`.
  - `GET /api/fees/pay-months?student_id=` gives the month states.
  - `POST /api/fees/pay-months` uses `record_paid`, as Mark paid does.
  - `POST /api/payments/<id>/move`.
  - `GET /api/payments` now returns `invoice_kind` and `enrollment_id`.
- `fees.js`: `fxPmPanel`, `fxPmWire` and `DO.fxMove`; CSS `.pm` and `.pmg`.

## Checks run
- **Unit tests:** whole suite, **627, all pass**.
- **New `tests/test_v0867.py`** (5 tests):
  - the month states, and the window of months;
  - several months paid in one step, with no "new invoice" messages;
  - the payment report and the grid follow;
  - all or nothing;
  - a part payment, and the refusals;
  - a slip shared by several months;
  - moving a payment, and the refusals;
  - permissions.
- **Browser: new `tests/e2e_v0867.py`**, at 390 px and 1280 px, **all pass**:
  - tick months with no invoice; the total adds up;
  - recorded on the ticked months, not this month;
  - paid months are locked;
  - moving a payment, and this month owed again;
  - no sideways scrolling on a phone.
- Also passing: `e2e_mark_paid` and `e2e_v0864`.
- **Already failing before this change:** `e2e_v0852`, which expects September to show in the grid's last 3 months. It fails the same way on
  main, because the test date has moved on. Nothing in this version changes it.
- **Not tested:** PostgreSQL and the live site.
