# v0.8.79: Every Office tab is visible on a phone (Updates was hidden off the screen)

Reported: "Updates section is not in the office section."

No database change and no server change.

## Cause
On a phone, the tabs at the top of a screen sit in one row that scrolls sideways. The superadmin's Office has eight tabs: Chats, Tasks,
Notes, Approvals, Files, Activity, Updates and Urgent alerts. Only the first four fitted on a phone's screen, and nothing showed that
more were hidden to the right. Updates, the seventh, could not be seen.

The v0.8.78 browser test used an ordinary admin. An ordinary admin has six tabs, and Updates was visible at the end of the row.

## Office, on a phone
- **The Office tabs now wrap onto a second (and third) line** instead of scrolling sideways, so every tab is always on screen.
- The tabs are a little more compact on phones.
- On a computer, nothing changes.
- Other screens keep their single sideways-scrolling row of tabs.

## For the next session
- **`static/office.js`, `ofCss`:** the rule `.subtabs[data-tabs=of]` under `max-width:880px`.
- **`sw.js`:** VERSION v0.8.79, so installed phones fetch the new script.

## Checks run
- **`tests/e2e_v0878.py`** has a new check: the superadmin, on a 390 px phone, sees all eight Office tabs on screen. **All pass.**
- Also re-run and passing:
  - `e2e_v0870` (Office);
  - `e2e_navigation`;
  - `test_v0878` and `test_session32`.
- **Not tested:** the live site, and a real phone.
