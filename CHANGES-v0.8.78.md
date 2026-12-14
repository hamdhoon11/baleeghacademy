# v0.8.78: Office → Updates (every portal update, and admins are told when a new one goes live)

Asked: "These updates should be regularly updated in the office section. If a new update is being done, it should be shown to the admins."

This version builds on v0.8.77 (open pull request #45, deletions and voids trail), v0.8.76 (Office Notes) and v0.8.75 (open pull request #43,
registration fee in Record payment). Merge #43 and #45 first.

**Database change: additive only.** Two new tables are added automatically when the new version starts: `office_updates` and
`office_update_reads`. No existing table or row changes.

## Office → Updates (admins only)
A new sub-tab after Activity. Admins need the Office area, as for the rest of the Office. Teachers and students do not see it.

- **Every version of the portal, newest first,** from v0.8.33 to the version running now. Each shows its number, its title and its date.
- **The version running now** is marked **Running now** and is open. Tap any other version to open it.
- **What each version says:**
  - what was asked;
  - what changed, section by section;
  - anything to do, for example a database change.

  The parts written for the developer (Server, For the next session, Checks run) are folded under **Technical details (for the
  developer)**.
- **Search** filters the list by number or title, for example "chat" or "0.8.72".

## When a new version goes live
- **Every admin with the Office area gets a notification:** "Portal updated: v0.8.NN". It appears in the bell, and on phones that have
  pop-ups turned on.
  - Tapping it opens Office → Updates at that version.
  - It is sent once per version. It goes out the first time an admin opens the portal after the new version goes live.
- **New versions are counted until the admin looks.**
  - Versions the admin has not seen yet are marked **New**.
  - The count shows on the Updates tab, for example **Updates (1)**, and is added to the Office badge.
  - Opening Updates clears the count. The **New** marks stay on screen until the admin leaves the tab.
  - On an admin's first visit, only the version running now counts as new, not all 40 earlier ones.

## It keeps itself up to date
Nothing has to be written or switched on for a new update to appear. Every version already adds its own `CHANGES-v0.8.NN.md` file to
the portal, and Office → Updates reads those files.

## Removing a person, and Clear portal data
- **Removing an admin** removes their "seen" mark.
- **Clear portal data** keeps the version history and the admins' "seen" marks, like the settings and the activity log.

## Server
New `portalupdates.py`, registered from `office.py`:
- `GET /api/office/updates` gives `{current, seen_before, new, items: [{version, title, date, new}]}` and marks everything seen.
- `GET /api/office/updates/<version>` gives `{version, title, date, intro, sections: [{heading, heading_html, html, technical}]}`.
- `GET /api/office/summary` adds `updates_new`, which is also counted in `badge`. For admins it also tells the admins about a new version,
  once.
- Notification kind `portal_update`, link `office:u<version>`, dedupe key `portal-update:<version>`.
- **Dates:** versions up to v0.8.77 use the dates in `portalupdates.DATES`. Later versions use the day they first ran on this portal
  (`office_updates.first_seen_at`).

## For the next session
- **Keep writing a `CHANGES-v0.8.NN.md` for every version.** Office → Updates shows it to the admins. Its first line, `# v0.8.NN: Title`,
  is the title. A `## Server`, `## For the next session` or `## Checks run` section is folded away as technical.
- **`portalupdates.md_html()`** turns the files' markdown into safe HTML. It handles headings, nested lists with wrapped lines, bold,
  `code`, https links and code blocks; everything else is escaped. `load()` reads the files once per server process.
- **`static/office.js`:**
  - `ofUpdates()` draws the list, and `ofUpBody()` loads a version when it is opened.
  - `OF.upHL` is the version to open, from the `office:u…` link. `OF.upNew` holds the New marks while on the tab.
- **`sw.js`:** VERSION v0.8.78, so installed phones fetch the new script.

## Checks run
- **Unit tests:** whole suite, **672 run**. The only failures are the two phone-notification tests from v0.8.70, which fail on the test
  machine only because `pywebpush` is not installed there.
- **New `tests/test_v0878.py`** (9 tests):
  - the markdown: lists, wrapped lines, paragraphs inside items, and nothing unsafe getting through;
  - every real CHANGES file reads, newest first;
  - a new version tells Office admins once, and not a Fees-only admin;
  - the list marks versions as seen, and the badge drops;
  - sections and technical details; an unknown version gives 404;
  - teachers and admins without the Office area are refused;
  - two later versions are both new and both get a date;
  - removing an admin removes their seen mark.
- **Every existing CHANGES file** (43) turns into well-formed HTML.
- `test_session32` (the security map) covers the new routes.
- **Browser: new `tests/e2e_v0878.py`**, at 390 px and 1280 px, **all pass**:
  - the bell shows "Portal updated", and tapping it opens Office → Updates;
  - the newest version is open and marked New and Running now;
  - the technical details are folded;
  - an older version opens with nested lists;
  - search filters the list;
  - the count goes once seen;
  - a teacher has no Updates tab.
- Also re-run and passing: `e2e_v0870` (Office), `e2e_navigation`, `e2e_permissions`.
- **Not tested:** PostgreSQL and the live site.
