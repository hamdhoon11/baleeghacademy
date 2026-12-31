# v0.8.94: Voice in the test room: teacher and invigilator talk privately, students can answer

Asked (31 Dec 2026): the teacher can talk to the invigilator, privately and when talking to everyone; a student could not talk to the invigilator even
after she pressed Talk, and should be able to.

Builds on v0.8.93. **Database change: additive only** (one small table, `final_test_staff`: who is in the room now). A running test goes on as it was.

**Status:** approved for merging and going live 31 Dec 2026.

## Teacher, invigilator and admin
- A new line under the top bar shows who else of the staff is in the room. **Talk privately** next to a name: only that person hears it, no student.
  The other person sees who is talking and presses **Answer privately**.
- **Talk to everyone** now also reaches the other staff in the room, not only the students.
- Changing from "everyone" to private takes the voice away from the students at once.

## Students can answer
| The invigilator or teacher presses | Microphone off in the setup | Microphone always on in the setup |
|---|---|---|
| **Talk** to one student | the student presses **Speak** | the student just speaks |
| **Talk to everyone** | the student presses **Speak** | the student presses **Speak** |

- Only the person who is talking hears the answer. Students never hear each other.
- When the staff member stops talking or leaves, the student's microphone goes off by itself. A student cannot start a talk: for that there is Raise hand.
- The first time, the phone may ask to allow the microphone. That question does not count as leaving the page.

## Good to know
- Talking to a student needs that student's **live** picture, as before. With a still picture or the camera off, use Messages.
- Messages have not changed: a message "to everyone" is also read by the students. Private talk is by voice only.
- On strict mobile networks staff may see "Cannot connect"; the video relay in Settings, Final test helps here too.

## For the next session
- `finaltest.py`: `staff_in()` keeps `final_test_staff`; `monitor` answers `staff`; `signal` takes `offer` and `answer` between two staff pages that are in the room.
- `static/finaltest.js`: `r.talk` is null, "all", a student's id or a staff page ("v:..."). `mates()`, `dial()`, `onMate()` = the staff connections; `mouth()` and `speak()` = the student's
  answer; `ears()` = which student is heard. Who talks to whom goes over a WebRTC data channel (`tell`, `heard`), not over the server.

## Checks run
- **Unit tests:** whole suite, 740, all pass. New `tests/test_v0894.py` (4 tests).
- **PostgreSQL 16:** the final test tests, and an upgrade of a v0.8.93 database.
- **Browser:** new `tests/e2e_v0894.py`: a teacher, an invigilator and two students at once, at 390 px and 1280 px, with the microphone off and always on. It measures the real
  sound arriving at each person: who hears, and who hears nothing. `e2e_v0885`, `v0886`, `v0891`, `v0892`, `v0893` again. All pass.
- **Not tested:** real phones (above all iPhone, where the microphone is opened while the camera is on), mobile networks, the live site, a full class at once.
  **Try it in a practice test with one iPhone and one Android phone first.**
