# v0.8.81: payments without a slip are listed in Record payment, and a slip can be attached later

Asked: "After marking a payment as paid and if payment slip is not uploaded, in record payment it should show as not uploaded payment slip, it
should be possible to attach it later too if we want, but keep the ones not attached as a list in record payment so we know which ones do not
have one."

This version builds on v0.8.80.

**Database change: additive only.** It is made automatically when the new version starts:
- three new columns on `payments`: `no_slip_reason`, `no_slip_by` and `no_slip_at`, empty for every existing payment;
- no existing row changes.

## Fees → Record payment → "📎 Payments without a slip (n)"
A list at the top of Record payment.

- **What is listed:** every payment that was marked paid with no slip uploaded. Reversed payments are left out, and so are payments
  marked "No slip needed".
- **Which kinds of payment:**
  - bank transfers and "other" payments are listed;
  - **cash** has no bank slip, so it is listed only when **Include cash payments** is ticked; the box shows how many there are.
- **Each row:** the student and their ID, the amount, how it was paid, the fee month, the course and batch, the date paid, the receipt
  number, the reference, and who recorded it.
- The Batch and Student filters at the top of Record payment apply to the list too.
- The list is open when something is missing; "0" in green when nothing is.

**Attaching a slip later**
- **Attach slip** on a row opens a box to choose the file (PDF, JPG or PNG).
- **Tick several** payments and press **Attach one slip to the ticked payments** when one transfer paid several months. The file is stored
  once and shown on each payment.
- An attached slip counts as checked, like a slip attached while marking paid. It never goes to "Slips to verify", and **Open slip**
  appears on the payment.
- If the same file was already accepted for another payment, it is still attached, with a warning naming the other payment.

**No slip needed**
- **No slip needed** asks for a reason (for example "paid by cheque" or "slip lost") and takes the payment off the list.
- The payment then shows "No slip needed: <reason>" with **Undo**, which puts it back on the list.

## Everywhere else in Record payment
- **After marking paid with no slip:**
  - the message says the payment was recorded without a slip and is listed under "Payments without a slip";
  - this applies to the Record a payment form and Invoices → Mark paid. Payments from Pay for months show no message, but they are listed
    the same way.
- **Fee status by batch:** a paid month whose payment has no slip shows a small 📎 next to the amount. Its tooltip says "Slip not uploaded",
  and the legend explains the mark.
- **Recent payments:**
  - a payment without a slip shows **"Slip not uploaded"** and an **Attach slip** button;
  - a payment with a slip shows **Open slip** as before.

## Activity log
Each step is recorded with who did it and when:
- a slip attached later (`payment_slip_attach`);
- "No slip needed", with the reason (`payment_no_slip`);
- undoing it (`payment_no_slip_undo`).

## For the next session
- **`fees.py`:**
  - `GET /api/payments/missing-slips` (`include_cash`, `batch_id`, `q`);
  - `POST /api/payments/slip` (multipart: `file` and `payment_ids`, at most 24; one stored file, one verified `payment_slips` row per
    payment);
  - `POST /api/payments/<id>/no-slip` (`{reason}`, or `{undo: true}`).
  - `needs_slip` on `/api/payments` rows, and `noslip` on fee-grid cells.
  - The methods that need a slip are `SLIP_METHODS`.
  - All of these need Fees.
- **`static/fees.js`:** `fxNsPanel`, `fxNsWire`, `fxAttachSlip`, `DO.fxSlipLater`, `DO.fxSlipLaterBulk`, `DO.fxNoSlip` and
  `DO.fxNoSlipUndo`.
- **`removeperson.py`:** `payments.no_slip_by` is set to nobody when that admin is removed.
- **`sw.js`:** VERSION v0.8.81.

## Checks run
- **Unit tests:** whole suite, **675, all pass**. The new **`tests/test_v0881.py`** (3 tests) checks:
  - **the list:** payments with a slip and cash payments are not listed (cash only with `include_cash`), and the row details are right;
  - **markers:** the payment list says which need a slip, and the grid marks paid months without a slip;
  - **attaching later:**
    - the payment leaves the list;
    - the slip is verified and not in the queue to check;
    - it can be opened;
    - a second slip is refused;
  - **No slip needed:** a reason is required; it leaves the list; undo puts it back;
  - **one slip for three payments:** the file is stored once; the same file again gives a warning;
  - **refused:** no file, a wrong file type, a reversed payment, an unknown payment, and admins without Fees;
  - the activity-log rows;
  - the batch and name filters.
- **Browser** (`tests/e2e_v0881.py`, at 390 px and 1280 px), **all pass**:
  - three payments without a slip are listed;
  - the grid shows 📎 and the payment list shows "Slip not uploaded";
  - attaching one leaves two;
  - ticking two shows "(2)" on the button, and one slip for both empties the list;
  - the payments show Open slip;
  - "No slip needed" with a reason takes the last one off and shows why.
- `e2e_v0864` (fees), `e2e_v0870`, `e2e_navigation` and `e2e_permissions` still pass.
- **Not tested:** PostgreSQL and the live site.
