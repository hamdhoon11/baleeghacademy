# v0.8.69: "Correct details" saves for adult applicants again

Reported: Admissions → Review → Correct details → **Save changes** showed "Cannot read properties of null (reading 'value')" (adult
applicant, 18/05/1998). Nothing was saved.

No database change.

## Cause
The guardian boxes (name, relationship, phone) are only on the form when the applicant is a minor. The Save code read them every time, so for
an adult the page tried to read a box that is not there and stopped before sending anything.

## Fix
- `static/admin.js`, `views.admissions`, the `fa` form: the guardian fields are sent only when `#fa_gn` is on the form. An adult's save no
  longer touches the guardian columns at all (before, had it worked, it would have sent them as empty).
- Minors are unchanged: the guardian boxes are shown and saved as before.

## Checks run
- **Unit tests:** whole suite, **630, all pass**.
- **New browser test `tests/e2e_v0869.py`**, at 390 px and 1280 px, **all pass**: an adult has no guardian boxes and the change saves with no
  error; a minor's guardian name saves. Run against the old `admin.js`, the adult checks fail with the reported error.
- **Not tested:** PostgreSQL and the live site.
