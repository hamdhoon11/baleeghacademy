# v0.8.70: Office (admin chats, tasks with superadmin approval, office documents) and pop-up notifications on phones

Asked: "Include a section where admins can chat, assign tasks and keep track of administration work, should be able to message teachers in the
portal, approve tasks, superadmin will approve tasks, where communication should be held mostly there, we can include teachers in the chat if
we want to, and be able to track everything there, pop up notifications in the phone should be available."
And: "Every document sent there will be saved in the admin files where we can see the documents, documents sent should be named so it will be
trackable, downloadable and viewable."
And: "Is it possible to put a permission based one where it shows pop ups of the notifications from the app, this should bypass the dnd mode."
Agreed: (1) urgent alerts that only allowed people can send, and (2) a guide that helps each person let the portal through Do Not Disturb.

This version builds on v0.8.69 (Correct details fix, PR #36).

**Database change: additive only.** It is made automatically when the new version starts; there is no script to run.
- Eight new tables: `office_threads`, `office_members`, `office_reads`, `office_messages`, `office_docs`, `office_tasks`,
  `office_task_events`, `push_subs`.
- One new column, `users.can_send_urgent`, which is 0 for everyone.

No existing row changes.

## New tab: Office
Admins find it under Overview, right after Dashboard. Teachers have it after Home. On a phone it is in the bottom bar. The menu badge counts
unread messages, your unfinished tasks and (for the superadmin) what is waiting for approval.

### Chats
- **Admins**: one conversation with every admin. It is there from the start.
- **Group chats**: an admin makes one, names it, and ticks the admins and teachers to add. You can add people later, rename it, or close it.
  A closed group keeps its messages and documents, but nobody can write in it until it is reopened. Anyone can leave a group.
- **Direct chats**: one person to one person. Admins can start one with any admin or teacher. A teacher can start one with an admin, but
  not with another teacher.
- **Teachers** see only the conversations they were added to. They never see the Admins conversation.
- **The superadmin** can tick "Show every conversation" to read any conversation, for oversight. To write in one, they must be a member.
- In a chat you can reply to a message, edit or delete your own, and **mute** a conversation (no pop-ups from it).
- The superadmin can remove anyone's message. The removal and the removed text are kept in the activity log.
- An open chat checks for new messages every 5 seconds.

### Documents: Office → Files
- **Every file sent in a chat or on a task must be given a name.** The name box opens when a file is chosen, filled from the file name so you
  can correct it. A file without a name is refused.
- **Each document gets a number:** DOC-2026-0001, DOC-2026-0002 and so on, counted per year. Quote it to find the document again.
- **Files** lists every Office document with its number, name, the original file name and size, where it was sent (the chat or the task),
  who sent it and when, and how many times it was opened.
  - Search by number, name or file name, and by date.
  - **View** opens it on the page; **Download** saves it as "DOC-2026-0001 Exam timetable.pdf".
  - **Details** shows who viewed or downloaded it and when, plus every rename.
- **Who sees what:**
  - Every admin with the Office area sees all Office documents, including those from direct chats.
  - A teacher sees the documents of their own chats and tasks.
- **Add a document** (admins) puts a file straight into Files, without a chat.
- **Rename:** the person who sent it, or the superadmin. Old and new names are logged.
- **Delete:** the superadmin only. The file is removed, but the number, name, sender and history stay, marked "deleted". The superadmin can
  tick "Show deleted" to see these.
- Deleting a chat message does **not** delete its document; it stays in Files.
- File types: PDF, JPG, PNG, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), MP3, M4A, MP4. Size limit: the same as class materials
  (4 MB on Vercel).
- Settings → Files and storage → "Check for missing files" now also checks Office documents.

### Tasks
- **New task** (admins): title, details, who will do it (any admin or teacher), priority (low, normal, high, urgent), due date, and
  "Needs the superadmin's approval when finished" (ticked by default). Each task gets a number: TSK-0001.
  - **New task here** in a chat makes the task and posts a note about it in that chat. The chat also notes when the task is sent for
    approval, approved, sent back or declined.
- **The person doing it** taps **Start**, then **Finished: send for approval** (with an optional note). A task without approval has
  **Mark done** instead.
- **The superadmin** approves on the **Approvals** sub-tab, or on the task itself:
  - **Approve**;
  - **Send back**, with a note: the task opens again for the same person, who sends it again when fixed;
  - **Decline**, with a note.

  Only the superadmin can approve, send back or decline.
- **Ask the superadmin to approve something** (admins): an approval request, for example a purchase. It goes straight to Approvals and is
  approved or declined.
- **On every task:** comments and documents (named and numbered, as above), plus the full history: who did what and when.
- **Who can change a task:**
  - The person who made it, or the superadmin, can edit, reassign or cancel it while it is open. Cancelling needs a reason.
  - They can also reopen it after it is finished.
- **The task list:**
  - Admins choose All tasks, Given to me, Given by me, or Waiting for approval.
  - Everyone can filter by status and search.
  - An overdue task has a red edge.
  - Teachers see only the tasks given to them.
- **Bell notifications** go to:
  - the person given a task, or a task that is reassigned to them;
  - the superadmin, when a task is sent for approval or a request arrives;
  - the person doing it and the person who made it, when it is approved, sent back, declined or cancelled;
  - the people on a task, when someone comments;
  - anyone added to a group.

### Activity (admins)
One list of everything done in the Office:
- tasks given, started, sent for approval, approved, sent back, declined and cancelled;
- comments;
- documents added, opened (viewed or downloaded), renamed and deleted;
- groups made, renamed and closed, and people added and removed;
- removed messages.

The same rows are in the main Activity log.

## Pop-up notifications on phones and computers
- **Turn on phone notifications** is in the Office and in the bell, for everyone, students included. Each person turns it on once on each
  device, and the browser asks them to allow it. **Send a test** checks that it works.
- **What pops up:**
  - everything that appears in the bell: tasks, approvals, fees, assignments, announcements and the rest;
  - every new Office chat message, except from muted conversations.

  Tapping a pop-up opens the portal at that chat, task or item.
- **Android** (Chrome, Edge, Samsung Internet) and **computers** work in the browser or the installed app.
- **iPhone and iPad** need iOS 16.4 or later and the portal **added to the Home Screen**: Share → Add to Home Screen, open it from the new
  icon, and turn notifications on there. Apple allows nothing else, and the switch says so on an iPhone.
- **Signing out** turns pop-ups off for that person on that device, so the next person on a shared phone does not get them.
- **Settings → Notifications → "Pop-up notifications on phones"** turns them off for the whole portal. "Notifications on" turned off also
  stops them.
- **Privacy:** the words of a pop-up travel encrypted through Google's or Apple's push service. Fees, grades and files are never stored on
  the phone, as before.

## Urgent alerts and Do Not Disturb
**No website can override Do Not Disturb by itself.** Only a phone's owner can let an app through, and the portal now walks each person
through that. A true override needs a store app (Android "override Do Not Disturb"; iPhone "Time Sensitive", or Critical Alerts, which Apple
gives only for health, safety and security apps). That is for later, if the portal becomes an app.

- **Who can send:** the superadmin always can. The superadmin can allow other admins or teachers in **Office → Urgent alerts** (Allow / Stop).
  Others never see the option.
- **Sending:** tick **Urgent alert** under a chat message, or "Send as an urgent alert" on a new task. A message asks for confirmation first.
- **What the person gets:**
  - a pop-up headed "URGENT ·" that stays on screen until it is tapped;
  - a strong vibration;
  - it never replaces an earlier pop-up;
  - it is sent with "high urgency", so the phone delivers it at once even when saving battery;
  - it is also kept in the bell.
- **Reach:** it goes to everyone in the conversation, **even people who muted it**. In the chat and on the task it is marked **URGENT**.
- **Through Do Not Disturb:** **"Let urgent alerts through Do Not Disturb"** sits next to the phone switch, in the Office and the bell.
  - It shows the steps for that phone: iPhone (Focus), Samsung, other Android, Mac or Windows.
  - **Send me an urgent test** lets the person check it with Do Not Disturb on.
  - Once a person allows the portal, all its pop-ups reach them during Do Not Disturb, and urgent ones also stay on screen.
- **Recorded:** sending an urgent message or task, and allowing or stopping a sender, are in the Office Activity and the activity log.

## What you need to do
1. Merge and deploy. `requirements.txt` adds `pywebpush`; Vercel installs it automatically.
2. Nothing else is required. The push keys are made once and kept in the database.
   - If you prefer to set them yourself, put `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` in Vercel's Environment Variables.
   - If you change the keys later, everyone must turn phone notifications on again.
3. Removing a person (People): their Office messages, documents and task history stay as office records without their name. Tasks they gave
   move to you; tasks given to them stay with nobody assigned, so reassign those in Office → Tasks.
4. Limited accounts:
   - **A limited admin** (permissions not "everything") needs **Office** ticked in People.
   - **Teachers** always have the Office, even limited ones, so you can always reach them.
5. On each phone: open the portal (on iPhone, from the Home Screen icon), then Office → **Turn on phone notifications**.
6. For urgent alerts:
   - The superadmin allows the senders in Office → Urgent alerts.
   - Each staff member taps **Let urgent alerts through Do Not Disturb** once and does the steps it shows.

## For the next session
- **`office.py`:** all Office routes (`/api/office/...`).
  - `new_doc()` is the only way a file enters the library: a name is required, `DOC-<year>-NNNN` comes from the counter `office_doc_<year>`.
  - Tasks use the counter `office_task`.
  - Approval is `c.is_super`.
  - A teacher's access is checked by membership and assignment inside the module.
  - Opens of a document are `audit_log` rows `office_doc_open` (entity `office_doc`).
- **`push.py`:**
  - `ns.push_now(user_ids, title, body, link, tag)` queues a pop-up.
  - `notify.push()` calls it for every new bell notification.
  - The queue is sent in `after_request`, only for answers below 400.
  - Keys come from `VAPID_*`, or from the hidden setting `_vapid_keys`.
  - Tests set `app.extensions["push_sender"]` and `["push_sent"]`.
- **`settings_schema.py`:**
  - new area `office`, admins only;
  - `ALWAYS = {("teacher", "office")}` gives every teacher the tab.
- **`static/office.js`:**
  - `PUSH` handles the device subscription, `forget()` at sign-out and `refresh()` at sign-in;
  - `views.office` holds the sub-tabs.
- **`sw.js` (version v0.8.70):** the `push` and `notificationclick` handlers. A tap opens `/?n=<link>#<tab>`, or sends the link to an open
  window.
- **`notify.js`:** `office:c<id>` and `office:t<id>` links, the phone switch in the bell, and `window.openNoteLink`.
- **Urgent alerts:**
  - `ns.notify(..., urgent=True)` → `push_now(..., urgent=True)`: the payload carries `urgent` and the header `Urgency: high`.
  - In `sw.js`, an urgent pop-up has `requireInteraction`, a vibration and a unique tag.
  - `office.py`: `can_urgent()`, and `/api/office/urgent-senders` (GET and POST, superadmin).
  - `office_messages.urgent` and `office_tasks.urgent` record what was sent urgently.
  - `PUSH_DND()` in `office.js` holds the per-device steps.

## Checks run
- **Unit tests:** the whole suite, **642, all pass**. It includes the new **`tests/test_v0870.py`** (12 tests):
  - who has the Office;
  - Admins chat, groups with teachers, members, leaving, superadmin oversight, editing and removing;
  - direct chats;
  - pop-ups that skip muted people and are not sent when a request is refused;
  - documents: a name is required, the number, view and download names, open counts and history, teacher visibility, rename and delete
    rights, deleted records, direct upload;
  - task approval: send back and approve, normal admins refused, the history order;
  - approval requests, tasks without approval, reopen, cancel, reassign;
  - a task posted into a chat;
  - push devices: the key, subscribe, test, a "gone" device removed, unsubscribe;
  - bell notifications popping up, and the portal-wide switch;
  - urgent alerts:
    - only the superadmin and allowed people can send them; the superadmin allows and stops senders;
    - they reach muted members, are urgent in the bell and in the pop-up, and are marked on the message and the task;
    - an ordinary message is not urgent;
    - the urgent self-test works, and the activity rows are written;
  - the "Urgency: high" header reaches the push service, and normal pop-ups carry "normal".
- **`tests/test_session32` security map:** all 30 new routes are covered (22 open to teachers or everyone by decision, 8 admin-only in the
  Office area); students and limited admins are refused.
- **Updated tests:**
  - `test_permissions`: the tab lists now include Office, and the People editor has the Office box;
  - `test_v0861`: the remove-a-person plan has a decision for every new table;
  - `test_session41` (Clear portal data) and `test_session50` (pyproject) are unchanged: they pass now that the new tables have labels
    and `pywebpush` is in `pyproject.toml`.
- **Push delivery checked offline:**
  - a message was encrypted with the portal's keys exactly as it is sent to Google;
  - decrypted with a phone's key, it gave back the same words;
  - the VAPID signature is valid.
- **Browser** (`tests/e2e_v0870.py`, at 390 px and 1280 px, two people at once), **all pass**:
  - the superadmin makes a group with a teacher;
  - a file without a name is refused; with a name it gets its number;
  - the teacher sees the chat and the document and replies, and has no Approvals or Activity;
  - a task is given in the chat; the teacher starts it and sends it for approval; the superadmin approves it;
  - Files lists the document, and the download is called "DOC-2026-0001 Exam timetable 390.pdf";
  - Activity shows who opened it;
  - the phone switch is shown;
  - the superadmin sends an urgent message (confirm, then it is marked URGENT, and the teacher sees it marked);
  - a teacher who is not allowed has no urgent tick box;
  - the Do Not Disturb guide opens with its steps and the test button;
  - the superadmin's Urgent alerts list lets a teacher be allowed.
- `e2e_v0869` (the Correct details fix from PR #36), `e2e_v0859` (the installable app and its service worker), `e2e_navigation` and
  `e2e_permissions` still pass.
- **Not tested:** a real phone receiving a pop-up from the live site, an iPhone Home Screen app, the Do Not Disturb steps on real
  phones (menu names differ a little between phone makers and versions), PostgreSQL, and the live Vercel site.
  After deploying, turn it on on one Android phone and one iPhone and press **Send a test**.
