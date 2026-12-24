# v0.8.87: Meeting room: hold meetings and orientations in the portal

Asked: a section in the portal, called Meeting room, where we can hold meetings and orientations, present things and talk freely.

Builds on v0.8.86.

**Database change: additive only.** Five new tables (`meetings`, `meeting_hosts`, `meeting_people`, `meeting_messages`, `meeting_signals`) are added when the
new version starts. No existing row changes.

## Meeting room (new tab, for everyone)
- Everyone sees the meetings meant for them and presses **Join the meeting**. They get a notification when a meeting is set up, when it opens, and when its
  time changes or it is cancelled.
- **Set up a meeting:** title, who it is for (one batch, staff, all students or everyone), now or at a date and time, its length, and other hosts.
- People can come in 15 minutes before the start, or as soon as a host is in.

| | Admin | Teacher | Student | Invigilator |
|---|---|---|---|---|
| Set up a meeting | for anyone | for staff or a batch they teach | | |
| Be a host | every meeting | their own, or when chosen | | when chosen |
| Join, talk, write, raise a hand | ✓ | ✓ | ✓ | ✓ |

## In the room
- **Talk:** everyone joins with the microphone and camera off and turns them on with one press. No permission is needed to speak.
- **Present:**
  - **Slides or pictures** (PDF, JPG, PNG), with next and previous page. It also works from a phone. Nothing is uploaded, so the size of the file does not matter. PowerPoint: save it as PDF first.
  - **Your screen**, a window or a tab, on a computer. For a video, share its tab and tick the sound.
  - One person presents at a time. A host can take over. Hosts choose if only hosts present or everyone.
- **Messages, raised hands**, and a list of people.
- **Hosts:** mute one person or everyone, lower a hand, remove a person and let them back in, end the meeting for all.
- **After the meeting:** hosts see who came, when, for how long, and which students of the batch did not come.

## How many people: connect the video service for a class
- **Without anything more, a meeting holds up to 8 people.** Their devices connect straight to each other, which is too heavy for more. On some mobile networks a
  person may not connect; the picture then says "Cannot connect".
- **For a whole class, connect LiveKit**, a video service. Its free plan was listed in December 2026 as 5,000 minutes a month, counted for each person (25 people
  for 45 minutes is 1,125), and 100 people at once, without a card. When the minutes are used up, it stops until the next month. Check livekit.com/pricing.

Steps, once:
1. Make an account at cloud.livekit.io and a project in it.
2. In the project, open Settings, API keys, and make a key. It shows three values.
3. In Vercel, open the portal's project, Settings, Environment Variables, and add `LIVEKIT_URL` (starts with wss://), `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET`.
4. Redeploy. The yellow note in the Meeting room is then gone.

Never send the secret in a chat or put it in the code: the code is public.

## Good to know
- **Nothing is recorded.** Messages and attendance are kept.
- A meeting nobody ends closes by itself 2 hours after its planned end.
- **Limited accounts:** a limited admin or teacher needs "Meeting room (set up and host meetings)" ticked in People to set meetings up. Joining needs nothing.
- Classes stay on Google Meet. Nothing changes there.

## For the next session
- **`meetings.py`:** all routes (`/api/meetings/...`), area `hold_meetings`, tab `meeting_room` (every role). `find()` decides who sees a meeting, `is_host()` who is a host.
  `beat` is the heartbeat: it answers with the people inside, the presenter, messages and notes. `meetings.mode` (direct or livekit) is chosen when the room is empty.
- **`static/meeting.js`:** `MR` is the room (in `#ftroom`, outside `#root`). `mrDirect` and `mrLive` have the same functions; the room does not know which one it uses.
  A page plays only people on the portal's list and shows the screen only of the presenter the portal names.
- `static/vendor/livekit-client.js` is livekit-client 2.26.3 (Apache-2.0), loaded only when a LiveKit meeting is opened. `ftLib()` in finaltest.js loads pdf.js for both.
- Notification link `meeting_room:<id>`. `turn_url` in Settings, Final test also helps direct meetings.

## Checks run
- **Unit tests:** whole suite, **708, all pass**. New `tests/test_v0887.py` (6 tests) also passes on **PostgreSQL 16**, where a v0.8.86 database was upgraded too.
- **Browser: new `tests/e2e_v0887.py`**, all pass: an admin, a teacher and a student (390 px) in one meeting over real direct connections, with Chrome's pretend camera
  and microphone: sound, cameras, slides, a shared screen, messages, hands, muting, removing, a reload in the middle, the end and who came.
- `e2e_v0885` (one check changed: an invigilator now has two tabs), `e2e_v0886`, `e2e_navigation` and `e2e_permissions` pass.
- **LiveKit:** LiveKit's own server library accepts the portal's pass and commands, and the room was tested with a stand-in for the browser library.
- **Not tested:** a real LiveKit server, real phones, mobile networks, the live site, a whole class at once.
  **After connecting LiveKit, hold a practice meeting with a few people, some on phones, before the orientation.**
