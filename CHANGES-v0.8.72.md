# v0.8.72: Record payment shows every month that has invoices (January 2027 too)

Reported: Fees → Record payment → Fee status by batch did not show January 2027. Asked: show all the created invoices as a filter, not just
3 or 6 months.

No database change.

## Cause
The batch grid always ended at the current month (December 2026), so fees made ahead for January 2027 were outside it. The Fee month list
only offered months with open invoices or payments.

## Fees → Record payment
- **Show** has a new first choice, **All months with invoices** (the new default, on phone and computer): every month from the first to
  the last batch invoice, January 2027 included. **Last 3 / 6 / 12 months** are still there.
- **Last 3 / 6 / 12 months** now end at the latest month that has an invoice when that is after this month. With January's fees made,
  "Last 3 months" is Nov 2026, Dec 2026, Jan 2027.
- **Fee month** lists every month that has a batch invoice, paid ones and months made ahead included. Pick one to see that month alone.
- The Batch and Student filters narrow the months too.
- Each batch's summary line ("Dec 2026: Collected … / …") uses this month when it is shown, not a month billed ahead.
- **Download PDF** and **Download Excel** follow the choice. In the PDF a range longer than 12 months is split into tables of 12 months so
  it fits the page.

## Server
- `GET /api/fees/status-grid` (and `.pdf`, `.xlsx`): `months=all`, or 1 to 24 (before, 1 to 12). With no `end`, the end is this month or
  the latest invoice month, whichever is later. "All" shows at most 5 years. The answer also has `available`: every month with a batch
  invoice (same batch and name filters).
- Finance → Download the registry is unchanged (January to this month of the year).

## For the next session
- `fees.py` `grid_data()`: `available`, `months=all`. `static/fees.js`: `fxGridQ(f)` builds the grid query (used by the screen, the PDF
  and the Excel); `fxSpan()` reads the Show choice; `S.fxRec.span` is `"all"` or a number.

## Checks run
- **Unit tests:** whole suite, **646 pass**. Two older tests fail on the test machine only because the phone notification library
  (`pywebpush`) is not installed there; they fail the same way without this change.
- **New `tests/test_v0872.py`** (5 tests): the default reaches January 2027; "all" has every month with no gaps and lists `available`;
  last 3 months and one month; an empty batch; bad input; PDF and Excel with "all".
- **Browser: new `tests/e2e_v0872.py`**, at 390 px and 1280 px, **all pass**: "All months with invoices" is the default; the grid shows next
  month's paid fee; the Fee month list has every invoiced month; Last 3 months ends at next month; one month alone. Also re-run and
  passing: `e2e_v0852`, `e2e_v0864`, `e2e_mark_paid`.
- **Not tested:** PostgreSQL and the live site.
