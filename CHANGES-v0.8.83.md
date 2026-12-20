# v0.8.83: browsers always load the newest version after an update

Reported: after v0.8.82 went live, the batch editor in the browser still showed the old screen (no "Closed for applications", no
"End of the batch"). The live site was serving the new files, but the browser kept using its saved copy of `admin.js`.

**Cause:** scripts were sent without a caching rule, so browsers decided on their own how long to keep them, sometimes for days.

**No database change.**

## What changed
- **The page asks for its scripts with the release version in the address** (for example `admin.js?v=v0.8.83`). A new release is always a
  new address, so the browser downloads it fresh even if it holds an old copy. The version is read from `sw.js` when the portal starts, so
  bumping VERSION there (as every release already does) is all that is needed.
- **Pages, scripts, translation texts and styles are rechecked with the server on every open** (`Cache-Control: no-cache`). When nothing
  changed, the server answers "not changed" without sending the file again, so it stays fast.
- `/api/...` answers are untouched.

## For the next session
- **`app.py`:**
  - `ASSET_V` is taken from `static/sw.js`;
  - `index()` serves `/` and `/index.html` with `?v=` added to each `<script src="x.js">`;
  - `after_request` sets `no-cache` on `.html`, `.js`, `.json` and `.css` outside `/api/`.
- **`tests/test_session32.py`:** `/index.html` is in the list of public routes; it is the same page as `/`.
- **`sw.js`:** VERSION v0.8.83.

## Checks run
- **Unit tests:** whole suite, **681**. All pass except the two push-notification tests in `test_v0870` that already failed in this
  environment before.
- The new **`tests/test_v0883.py`** (2 tests) checks:
  - every script on `/` and `/index.html` carries `?v=<version>`;
  - pages, scripts, texts and `sw.js` are `no-cache`, and an unchanged script answers 304;
  - API answers are unaffected.
- **Browser:** `e2e_v0882` and `e2e_navigation` still pass.
- **Not tested:** the live site.
