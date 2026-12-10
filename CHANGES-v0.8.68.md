# v0.8.68: the income statement counts a fee in the month it is for

Reported: "In the income statement, it shows like that because it was collected in November. It should change: even if April's payment
was paid in November, it should show for April."

No database change.

## Finance → Income statement → "Count money in"
- **The month the fee is for** (the new default). A monthly fee counts in its fee month: April's fee paid in November is in April.
  - Hand-made invoices count in their invoice month.
  - Registration fees have no fee month, so they count in the month they were paid.
- **The month it was paid**: the earlier way, a cash view by date received.
- The total for the year is the same either way; only the months differ.
- **Download Excel**, **Download PDF** and **Download the registry** follow the choice. The sheet title and the PDF subtitle say which way it was
  counted.
- The **accrued** rows (fees still to pay) and the expenses are unchanged.
- In fee-month mode, an advance payment for a month after this one makes that month appear in the table.

The Payment report already counts by fee month (v0.8.66). The Finance dashboard's "this month" figures still count by the date money was
received.

## For the next session
- `registry.py`: `statement(year, basis)`. `FEE_MONTH` is `i.period` when it is a month, otherwise the month of `p.paid_on`. `basis_arg()` reads
  `?basis=fee_month|paid`.
- `admin.js`: `S.fis.basis`, select `#fis_b`.

## Checks run
- **Unit tests:** whole suite, **630, all pass**.
- **New `tests/test_v0868.py`** (3 tests): an April fee paid in November is in April; a registration fee is in the month paid; `basis=paid`
  gives the old months with the same total; Excel, PDF and the registry follow the choice.
- **Browser:** `e2e_v0864` (now also switching the choice), at 390 px and 1280 px, **all pass**.
- **Not tested:** PostgreSQL and the live site.
