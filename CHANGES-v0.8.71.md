# v0.8.71: Office chats work like WhatsApp and Messenger, made for phones

Asked: "Make the chat more like WhatsApp and Messenger, more user friendly and better for mobile phones."

This version builds on v0.8.70. **No database change.** Only the Office → Chats screen changes; tasks, files, approvals, urgent alerts and
phone pop-ups work as before.

## The chat list
- **Search chats** at the top.
- **Each chat shows:**
  - a round picture with the person's initials, or a group icon;
  - the name;
  - the last message, with "You:" for your own and the sender's first name in groups;
  - the time: "Yesterday", the weekday, or the date;
  - the number of unread messages, in a green circle.

  A chat with unread messages is shown in bold. A muted chat shows a muted speaker.
- **On a phone:** a round **+** button at the bottom starts a new chat. The notifications box is now one short line, and it disappears once
  pop-ups are on for that phone; the full switch is still in the bell. The description line under "Office" is hidden on phones.
- **On a computer:** the list and the open chat sit side by side, at a fixed height. The list scrolls on its own.

## An open chat
- **On a phone it fills the whole screen,** over the bottom menu, like WhatsApp.
  - The phone's **Back** button, or the ← arrow, returns to the list.
  - When the keyboard opens, the message box stays just above it.
- **Header:** the group or person, the members' first names (or "teacher" / "admin" in a direct chat), and **⋮**:
  - Group info / Members;
  - Add people, and Rename group (admins in the group);
  - Mute / Unmute;
  - **Documents in this chat** (Files, showing only that chat's documents);
  - New task here (admins);
  - Close / Reopen group;
  - Leave group.

  Tapping the name shows the members.
- **Bubbles:**
  - Your messages are on the right, in green; others' are on the left, in white.
  - In groups, the sender's name is in colour.
  - Messages in a row from the same person are grouped.
  - The time sits inside the bubble.
  - A line shows **Today**, **Yesterday** or the date for each day.
  - A line marks **"Unread messages"** where you stopped reading.
- **Ticks on your messages:**
  - 🕓 while sending;
  - ✓ when it has been sent;
  - **blue ✓✓** when everyone else in the chat has read it.

  They turn blue without needing a new message.
- **Message options:** long-press a message on a phone, or right-click it (or use the small ⌄ button) on a computer:
  - Reply;
  - Copy;
  - View document and Download;
  - Edit and Delete (your own messages; the superadmin can remove anyone's).
- **Replies:**
  - **Swipe a message to the right** to reply.
  - The quoted message shows above the box, with ✕ to cancel.
  - In the chat, tapping a quote jumps to the original message and highlights it.
- **Documents:** a card with a coloured type label (PDF, DOC, XLS, PPT, IMG, AUD, VID), the name, the DOC number and the size. Tap it to view;
  the arrow downloads it.
- **New messages while you are scrolled up:** a round **↓** button with the number of new messages.
- **Older messages:** they load by themselves as you scroll to the top.
- **Deleted messages** show "🚫 This message was deleted".
- **Notes** (group made, people added, task approved) are small yellow notes in the middle. A task number opens the task.

## Writing
- **The box:**
  - It is rounded and grows as you type, up to about 6 lines.
  - **📎** attaches a document.
  - **⚠** turns on an urgent alert. Only people allowed to send them see it, and it is red while on.
  - The round **send** button sends.
- **Enter:** on a computer, Enter sends and Shift+Enter starts a new line. On a phone, Enter makes a new line and the button sends.
- **A text message appears at once** with 🕓, then gets its ✓. If it fails, the text goes back into the box and the reason is shown.
- **Attaching a document:** a card above the box shows the file's type, name and size, with the **Document name** box filled in from the
  file name. You can change the name. The name is still required, and the card has ✕ to remove the file.
- **Messages about the chat** ("Copied", "Saved in Office → Files as DOC-2026-0003", an error) show as a short note above the box.

## For the next session
- **`static/office.js`, the chats section:**
  - `ofChats` is the list.
  - `ofChatPane` is the open chat.
  - `ofWire` handles scrolling, long-press, swipe, the composer and the keyboard (`visualViewport`).
  - `ofSheet` is the options sheet: a `<dialog>`, at the bottom on phones.
- **`S.ofc`** is the open chat, a detail key: `NAV_KEYS`, `DETAIL_KEY.office` and `TAB_RESET` in `index.html`. `OF.thread` is gone.
- **`office.py`, messages:**
  - The reply adds `my_last_read` (taken before this visit marks the chat read), `seen_upto` (the lowest read mark of the other members) and
    `me`.
  - The signature includes the read marks.
  - The thread list adds `other_role`, and the preview says "You:".
- **Files:** `OF.fthread` limits the list to one chat (the API's `thread_id`).
- **`sw.js`:** VERSION v0.8.71, so installed phones fetch the new script.

## Checks run
- **Unit tests:** whole suite, **643, all pass**. `tests/test_v0870.py` has a new test:
  - ticks: grey until every other member has read, then blue, and the signature changes when someone reads;
  - the unread line's position;
  - "You:" and first-name previews;
  - a direct chat's preview and `other_role`.
- **Browser:** `tests/e2e_v0870.py` was updated for the new screen, at 390 px and 1280 px, two people at once. **All pass**:
  - on a phone, the chat fills the screen and covers the bottom menu;
  - Enter sends on a computer; the box empties and the message gets a tick;
  - the urgent switch turns off after sending;
  - right-click → Reply; the quote shows; ✕ cancels it;
  - Back closes the chat;
  - the teacher's list shows the unread count, and the unread line is shown;
  - **blue ticks appear on the admin's screen after the teacher reads**;
  - a task from ⋮ → New task here;
  - plus all the earlier Office checks.
- `e2e_v0869`, `e2e_v0859`, `e2e_navigation` and `e2e_permissions` still pass.
- **Not tested on real phones:** long-press and swipe (checked by reading the code; the browser test uses right-click), the keyboard on a
  real iPhone and Android phone, and the live site.
