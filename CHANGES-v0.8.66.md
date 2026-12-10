# v0.8.66: Payment report over a range of months

Asked: "A filter-based report in the Fees section, in the Payment report, where we can filter all the months and month-wise; a range should
be there."

No database change.

## Fees → Payment report → Period
- **Period** has three choices:
  - **One month**, as before;
  - **From – to (range)**: any range of fee months, up to 36;
  - **All months**: from the first month with an invoice to this month.
- Months are **fee months**: the month each fee is for, the same as the one-month report. A range is the one-month reports of those months
  added together, so the figures always match.
- The other filters work the same with every period: course, batch, type and status.

With a range or All months, the report shows:
- **The totals.** Students counts each person once, even if they appear in several months.
- **Month by month:** a chart (collected and outstanding) and a table. For each month: students, due, paid, balance, paid in full, not fully
  paid, and other invoices. A Total line is at the bottom. **Tap a month** to see it on its own.
- **By student over these months:** due, paid and balance for each person across the period, with the months not fully paid. The ones who
  owe most come first. **History** opens the student's own record.
- **Every fee, month by month:** the detailed rows, now with a Month column. Hand-made invoices are listed below them, as before.

## Downloads
- **CSV:** every row, with its month.
- **Excel:** a range has three sheets: **Payments**, **By month** (with a Total line) and **By student**. One month stays one sheet, as before.
- **PDF:** month by month first, then the rows, then who still owes over the period.
- File names show the period, for example `payments-2026-09_to_2026-12.xlsx`.

## For the next session
- `payreports.py`: `period_of(args)` reads `?month=`, `?from=&to=` or `?range=all` (`MAX_MONTHS = 36`). `build()` adds up `build_month()` for each
  month and returns `by_month` and `by_student` too.
- Each month's payments are now read in one query instead of one per invoice, so long ranges stay quick.
- `to_xlsx_sheets()` builds a workbook with several sheets.
- Front end: in `fees.js`, `fxPrPeriod()` and `fxPrName()`. `DO.fxPrOne` opens one month. `fxCols(list, label)` takes a label for screen
  readers.

## Checks run
- **Unit tests:** whole suite, **622, all pass**.
- **New `tests/test_v0866.py`** (4 tests):
  - a range adds up to its single months;
  - by month and by student;
  - the filters with a range;
  - All months;
  - the limits and wrong input;
  - one month unchanged;
  - CSV, Excel with 3 sheets, and PDF;
  - permissions.
- **Browser: new `tests/e2e_v0866.py`**, at 390 px and 1280 px, **all pass**:
  - one month is the default;
  - a range with its table, chart and by-student list;
  - the Excel name;
  - tapping a month;
  - All months;
  - no sideways scrolling on a phone.
- Also passing: `e2e_manual_invoice` (which opens the Payment report) and `e2e_permissions`.
- **Not tested:** PostgreSQL and the live site.
