# v0.8.74: Teachers' room chat works like WhatsApp (the same style as the Office chats)

Asked: "Teachers chatroom also make like that WhatsApp chat style."

This version builds on v0.8.73. **No database change and no server change.** Only the Chat tab of the Teachers' room changes; the Teachers'
guide, Test papers and Head teachers tabs are as before.

## On a phone
- **The Chat tab shows the room as one row,** like a chat list: the group picture, "Teachers' room", the last message ("You:" or the
  sender's first name), the time, and a **green unread count**. A line underneath says how many messages are pinned.
- **Tapping the row opens the chat full screen,** over the bottom menu. The phone's **Back** or the ← arrow closes it. When the keyboard
  opens, the message box stays just above it.

## On a computer
The chat is shown straight away in the Chat tab, at a fixed height, with its own scroll. There is no extra tap.

## In the chat
- **Header:** "Teachers' room", the number of members, and **⋮**:
  - Members (with admin / head teacher);
  - Pinned (n);
  - Teachers' guide;
  - Test papers.

  Tapping the title shows the members.
- **Pinned messages:** a bar under the header shows the latest one. Tap it to jump to the message; with several, each tap shows the next
  ("2/3"). A pinned message has a gold edge and 📌 by its time. The separate "Pinned" panel above the chat is gone.
- **Bubbles:**
  - Your messages are on the right, in green; others' are on the left, in white.
  - Names are in colour, with "Admin" or "Head teacher" next to them.
  - Messages in a row from the same person are grouped.
  - The time sits inside the bubble.
  - A line shows Today, Yesterday or the date for each day.
  - A line marks **"Unread messages"** where you stopped reading.
- **Message options:** long-press on a phone, or right-click or ⌄ on a computer:
  - Reply;
  - Copy;
  - Open the file, and Download;
  - **Pin / Unpin** (head teachers and admins only);
  - Edit and Delete (your own messages; head teachers and admins can remove anyone's).

  The always-visible buttons under each message are gone.
- **Replies:** swipe a message to the right to reply. The quote shows above the box, with ✕ to cancel. In the chat, tapping a quote jumps to
  the original.
- **Files:** a card with the file type (PDF, DOC, IMG…), its name and a download arrow. Tap it to open.
- **New messages while scrolled up:** a round ↓ button with the count. Older messages load by themselves as you scroll to the top.
- **The box at the bottom:**
  - It is rounded and grows as you type.
  - **📎** attaches a file, which shows above the box with its type and size and an ✕.
  - The round send button sends.
  - Enter sends on a computer; on a phone the button does.
  - A text message appears at once with 🕓.
- New messages are checked every **5 seconds** while the chat is open (was 8).

## Read marks
The Teachers' room has no read receipts, so it shows no ✓✓ ticks. **What each person has read is remembered on their own device.** That
drives the unread count on the room row and the "Unread messages" line.

On a new phone or browser, the room row first counts the recent messages as unread, and the first opening shows no unread line. From then
on it is exact for that device.

## For the next session
- **`static/staffroom.js`, the chat section, rewritten:**
  - `srChat(room)` draws the row on a phone, or the chat.
  - `srWire` handles the composer, scrolling and gestures.
  - `srMsgMenu` is the message options; `srPinBar` is the pinned bar.
  - `SR.unreadFrom` marks the unread line; `localStorage["sr_seen_<user id>"]` holds what was read.
- **`S.src`** is the chat open full screen on a phone, a detail key: `NAV_KEYS`, `DETAIL_KEY.staff_room` and `TAB_RESET` in `index.html`.
- **`static/office.js`:**
  - `wFit` (keeping the chat above the keyboard), `wGestures` (long-press, swipe, right-click) and `wGrow` (the growing box) are now
    shared by both chats.
  - The Teachers' room uses the Office chat styles (`.wchat`, `.wm`, …), plus `.wpin` and `.srapp`.
- **`sw.js`:** VERSION v0.8.74, so installed phones fetch the new scripts.

## Checks run
- **Unit tests:** whole suite, **652, all pass**.
- **Browser, `tests/e2e_v0858.py`** (the Teachers' room test), updated for the new screen. **All pass**:
  - admin at 390 px: the chat opens full screen;
  - admin at 1280 px: no extra tap, and Enter sends;
  - teacher at 390 px:
    - the room row shows the unread count;
    - the message options have Reply and no Pin;
    - a reply with an attachment quotes the message;
    - a half-typed message survives the checks for new messages;
    - a new message appears by itself;
    - Back returns to the row with nothing unread;
  - head teacher: pins from the message options; the pinned bar shows it; ⋮ lists the pinned messages.
- **Browser, also passing:**
  - `e2e_v0870` (Office chats, after moving the shared helpers);
  - `e2e_v0873` (Test papers);
  - `e2e_v0859`, `e2e_navigation` and `e2e_permissions`.
- **Not tested on real phones:** long-press and swipe (the browser test uses right-click), and the keyboard on a real iPhone and Android
  phone.
