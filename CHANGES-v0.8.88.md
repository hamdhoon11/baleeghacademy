# v0.8.88: Meeting room: see your own shared screen

Asked: whoever shares their screen should see it in the room too.

- While you share your screen, a window or a tab, the big picture in the room now shows what everyone else sees. Before, it only said that you were sharing.
- If you share your **whole screen** and look at the meeting at the same time, the picture repeats inside itself, like two mirrors. That is normal. Share a
  window or a tab to avoid it.

No database change.

## Checks run
- **Browser:** `tests/e2e_v0887.py` with a new check for this, all pass. **Unit tests:** whole suite, 708, all pass.
- **Not tested:** the live site.
