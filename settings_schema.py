"""Single source of truth for portal settings (what the admin Settings screen shows) and admin permission areas.
Each setting: key, type (text|longtext|email|url|number|bool|select), default (used when the admin leaves it empty), label and hint (English; shown in the UI).
Empty value always means 'use the default'. Validation is generic by type; fees.py adds its own checks for the fee keys."""
import re


def S(key, type="text", default="", label=None, hint="", min=None, max=None, options=None):
    return dict(key=key, type=type, default=default, label=label or key.replace("_", " ").capitalize(), hint=hint, min=min, max=max, options=options)


FINAL_TEST_RULES = """Sit alone in a quiet, well-lit room.
Keep your camera on, with your face in the picture, until you finish.
Do not leave the test page or open any other app, tab or website.
Do not use a phone, books, notes or help from anyone, unless the academy has allowed it. You may use a phone to scan your pages in the hand-in time.
Use the reading time only to read the paper. Do not write until the writing time starts.
Do not take screenshots or share the questions.
The time ends at the same moment for everyone. Entering late does not give you more time.
When the time is up, stop writing at once. If the test is a form, press Submit in it.
If you write on paper, take a clear photo or scan of every page and upload them all before the hand-in time ends. Then press Hand in, and wait: when the invigilator has checked your pages you can press Finish.
If something goes wrong, press Raise hand or send the invigilator a message.
The invigilator may remove you from the test if you break these rules."""

GROUPS = [
    ("academy", "Academy details", "Shown on the public pages and in messages to students.", [
        S("academy_name", "text", "Baleegh Academy", "Academy name"),
        S("tagline", "text", "", "Tagline", "One short line under the name (optional)."),
        S("contact_phone", "text", "", "Contact phone / WhatsApp", "7-digit Maldives numbers get the 960 prefix automatically for WhatsApp links."),
        S("contact_email", "email", "", "Contact email"),
        S("address", "longtext", "", "Address / how to reach us"),
        S("website_url", "url", "", "Website link", "Must start with https://"),
        S("facebook_url", "url", "", "Facebook page link", "Must start with https://"),
        S("portal_banner", "longtext", "", "Notice on the login page", "For example: holiday dates or a new batch. Leave empty to show nothing."),
    ]),
    ("admissions", "Admissions", "Controls the public application form and approval messages.", [
        S("applications_open", "bool", "1", "Accept new applications", "Turn off to close the public form (for example when all batches are full)."),
        S("applications_closed_message", "longtext", "", "Message when applications are closed", "Shown to people who try to apply."),
        S("minor_age", "number", "18", "Age below which a guardian is required", min=10, max=21),
        S("default_capacity", "number", "20", "Default seats for a new batch", "You can still change the seats on each batch.", min=1, max=500),
        S("welcome_message_template", "longtext", "", "Approval message (WhatsApp)",
          "Placeholders: {name} {ref} {academy} {email} {password}. Leave empty for the standard message."),
        # v0.8.65: Admissions -> By course and batch -> WhatsApp, for waitlisted (and pending) applicants
        S("waitlist_message_template", "longtext", "", "Seat offer message to waitlisted applicants (WhatsApp)",
          "Placeholders: {name} {ref} {academy} {course} {batch} {days} {time} {start_date} {registration_fee} {monthly_fee} {total} "
          "{bank_name} {account_name} {account_number} {seats_left}. Leave empty for the standard message, which asks for the registration fee and the first month's fee."),
    ]),
    ("classes", "Classes and attendance", "", [
        S("join_early_min", "number", "15", "Join class button appears (minutes before start)", min=0, max=120),
        S("low_attendance_pct", "number", "75", "Low attendance warning below (%)", min=0, max=100),
    ]),
    # v0.8.85: final tests (finaltest.py)
    ("final_test", "Final test", "Used in every final test. The date, time, link and invigilator are set on each test (Classroom, Final test).", [
        S("final_test_rules", "longtext", FINAL_TEST_RULES, "Test rules", "One rule on each line. Students must accept them before they enter. A single test can have its own rules instead."),
        S("turn_url", "text", "", "Video relay address (optional)", "A TURN server address such as turn:relay.example.com:3478. Helps the live camera connect on strict mobile networks. "
          "Without it, students whose network blocks live video show a still picture every few seconds."),
        S("turn_username", "text", "", "Video relay user name (optional)"),
        S("turn_credential", "text", "", "Video relay password (optional)", "Browsers in a test need it to connect, so use one made only for this."),
    ]),
    ("security", "Security", "Changes apply to new sign-ins and new passwords.", [
        S("min_password_length", "number", "8", "Minimum password length", min=6, max=64),
        S("session_hours", "number", "8", "Stay signed in for (hours)", "People are asked to sign in again after this long.", min=1, max=72),
        # v0.8.59: "Keep me signed in on this device" at sign-in (for the installed app). 0 hides the option.
        S("remember_days", "number", "30", "Keep me signed in on this device (days)",
          "Used when someone ticks \"Keep me signed in\" at sign-in. Changing a password or Sign out still ends it. 0 turns the option off.", min=0, max=90),
    ]),
    ("fees", "Fees and bank details", "Students see the bank details when paying.", [
        S("bank_name", "text", "", "Bank name"),
        S("bank_account_name", "text", "", "Account name"),
        S("bank_account_number", "text", "", "Account number"),
        S("invoice_due_day", "number", "10", "Invoice due day of the month", min=1, max=28),
        S("first_invoice_mode", "select", "full", "First invoice for a new student", "full = charge the whole month; skip = start billing next month.", options=["full", "skip"]),
        S("first_invoice_grace_days", "number", "7", "Grace days before the first invoice is due", min=0, max=60),
        S("receipt_prefix", "text", "BA-R-", "Receipt number prefix", "Up to 12 letters, digits, - _ or /"),
        # v0.8.64: expenses paid in US dollars (Meta ads, Google) are turned into MVR at this rate, as the registry does (15.42)
        S("usd_rate", "text", "15.42", "US dollar rate (MVR for 1 USD)", "Used when an expense is entered or imported in US dollars. A number like 15.42.",),
        S("reminder_template_en", "longtext", "", "Overdue reminder for one invoice (email)"),
        # v0.8.48: one WhatsApp message per person with the total and the months (Fees -> Reminders)
        S("wa_overdue_template", "longtext", "Assalaamu alaikum {name}. This is a reminder from {academy}: your fees of MVR {amount} for {months} are overdue "
          "({count} unpaid {month_word}). Please settle the payment as soon as possible and send us the slip. If you have already paid, please ignore this message. Thank you.\n\n{details}",
          "Overdue fees message (WhatsApp)", "One message per student with everything overdue. You can use {name} {amount} {months} {count} {month_word} {days_overdue} {details} {academy} {guardian}."),
        S("wa_due_soon_template", "longtext", "Assalaamu alaikum {name}. A friendly reminder from {academy}: MVR {amount} for {months} is due on {due_date}. "
          "Please settle the payment before the due date. Thank you.\n\n{details}",
          "Fee due soon message (WhatsApp)", "Sent in the days before the due date. You can use {name} {amount} {months} {count} {due_date} {days_left} {details} {academy} {guardian}."),
    ]),
    ("notifications", "Notifications and reminders", "In-app messages for students, teachers and admins. A daily run (07:30 Maldives time) sends the fee and assignment reminders; 0 turns a reminder off.", [
        S("notify_enabled", "bool", "1", "Notifications on", "Turn off to stop creating any new notification (existing ones stay visible)."),
        # v0.8.70: phone pop-ups (Web Push). Each person still turns them on per device.
        S("push_enabled", "bool", "1", "Pop-up notifications on phones", "When on, anyone can turn on pop-ups on their phone or computer (Office -> Phone notifications). iPhone needs the portal added to the Home Screen first."),
        S("remind_fee_days_before", "number", "5", "Fee due soon: remind students this many days before the due date",
          "v0.8.48: also how long the 'settle before the due date' banner shows on the student's Home and in Fees -> Reminders (WhatsApp).", min=0, max=14),
        S("remind_overdue_every_days", "number", "7", "Overdue fee: remind students every this many days", "The first reminder is sent the day after the due date.", min=0, max=60),
        S("remind_assignment_days_before", "number", "1", "Assignment due: remind students this many days before", "Only students who have not handed in yet are reminded.", min=0, max=14),
    ]),
    ("earnings", "Teacher earnings", "How each month's collected fees are split between the teacher and the academy (Finance, Teacher earnings).", [
        S("revenue_share_percent", "number", "50", "Teacher's share of fees collected (percent)", "50 means half of what a batch collected in the month goes to its teacher. A month that is already approved is never changed.", min=0, max=100),
        S("teachers_see_earnings", "bool", "1", "Teachers can see their own approved earnings", "Only approved months are shown, and only to that teacher. Registration fees are never part of teacher earnings."),
    ]),
]

SETTINGS = {s["key"]: s for _, _, _, items in GROUPS for s in items}
SETTING_KEYS = tuple(SETTINGS)

# Permission areas. Every user has a role (admin, teacher, student) and the role decides which areas exist for that person.
# permissions = NULL on a user means "everything their role has" (a full admin for admins). A list means only those areas.
# The server uses this list to decide which tabs a person sees AND to refuse every request outside it.
AREAS = ("admissions", "courses", "batches", "classroom", "people", "enrollments", "fees", "settings", "audit", "tutorials",
         "assignments", "progress", "materials", "create_tutorials", "submit_tutorial_work", "class_links", "recordings", "add_recordings", "student_information", "teacher_information", "edit_grades", "cancel_class", "finance", "staff_room", "write_posts", "office", "final_test", "hold_meetings", "all_classes")
ROLE_AREAS = {
    "admin": ("admissions", "courses", "batches", "classroom", "people", "enrollments", "fees", "settings", "audit", "tutorials", "create_tutorials", "class_links", "add_recordings", "student_information", "teacher_information", "finance", "staff_room", "write_posts", "office", "final_test", "hold_meetings"),
    "teacher": ("classroom", "tutorials", "create_tutorials", "class_links", "add_recordings", "edit_grades", "cancel_class", "all_classes", "staff_room", "write_posts", "hold_meetings"),
    "student": ("assignments", "progress", "materials", "recordings", "fees", "tutorials", "submit_tutorial_work"),
    "invigilator": (),   # v0.8.85: nothing to tick; an invigilator sees only the final tests an admin gives them (finaltest.py)
}
# "tutorials" lets a person open the Tutorials tab and read. "create_tutorials" (teachers, admins) lets them post tutorials and see the
# answers; "submit_tutorial_work" (students) lets them send an answer. These two are abilities, not tabs.
# "class_links" (teachers, admins) lets a person set the Meet link of a batch they manage and add a one-off link for a single class.
# "recordings" (students) opens the Recordings tab and lets them open the Drive links of their own batches. "add_recordings" (teachers, admins)
# lets a person add and delete recordings of a batch they manage; they see them in Classroom.
# "student_information" (admins) opens the Student information directory: one student's profile, batches, attendance, grades and fees together.
# The fees part is shown only to an admin who also has "fees". Nobody has it until a full admin ticks it (no automatic grant).
# "teacher_information" (admins) opens the Teacher information directory: one teacher's profile, batches taught, students and workload. Not granted automatically.
# "edit_grades" (teachers) lets a teacher CHANGE a grade that is already saved. Giving a first grade needs only "classroom". It is opt-in:
# a teacher with "everything a teacher has" (permissions NULL) does NOT get it; an admin must tick it for that teacher. Admins can always change grades.
# "cancel_class" (teachers) lets a teacher mark a class of their batch as cancelled. Opt-in in the same way; reinstating a class needs only "classroom".
# "finance" (admins) opens the Finance tab: expenses, categories and receipts (Session 23; later revenue and the financial dashboard).
# It is part of a full admin's "everything" (otherwise nobody could ever grant it); a limited admin has it only when ticked.
# "staff_room" (teachers, admins; v0.8.58) opens the Teachers' room: the staff chat and the teachers' guide. Part of "everything" for both roles.
# Who moderates it is not an area: an admin marks a teacher as head teacher there (teachers.is_head).
# "write_posts" (teachers, admins; v0.8.63) lets a person post on the Notice board: admins to anyone, teachers to batches they teach.
# "office" (admins; v0.8.70) opens the Office: admin chats, tasks and the office documents library. Part of a full admin's "everything"; a
# limited admin needs it ticked. Teachers need no area: every teacher has the Office tab and sees only the chats they were added to and the
# tasks given to them, so an admin can always reach any teacher there. Only the superadmin approves tasks.
# "final_test" (admins; v0.8.85) sets up final tests, gives students access and lets the admin watch any test. Part of a full admin's
# "everything". Students have the tab without an area: what opens a test is the access an admin gives for that test.
# "hold_meetings" (admins, teachers; v0.8.87) sets up meetings. Everyone has the "meeting_room" tab and sees the meetings meant for them.
# "all_classes" (teachers; v0.8.90) opens the All classes tab: every teacher's classes, to look at only (learning.reads_all). Since
# v0.8.93 not the test papers of the Teachers' room (testpapers.may_see). Made for the chairman, who also teaches. Opt-in like "edit_grades". It needs
# "classroom" too, and never gives student or teacher records, fees, finance or earnings.
# READING the Notice board needs no area: the "posts" tab is open to everyone, like Home.
OPT_IN = {"teacher": ("edit_grades", "cancel_class", "all_classes")}
# Tabs in the order they are shown. Home, Dashboard and my_information (Session 16, read-only, own data only) need no permission.
ROLE_TABS = {
    "admin": ("dashboard", "office", "posts", "meeting_room", "admissions", "interest", "courses", "batches", "timetable", "classroom", "final_test", "tutorials", "staff_room", "people", "student_information", "teacher_information", "enrollments", "online", "fees", "finance", "settings", "audit"),
    "teacher": ("home", "office", "posts", "meeting_room", "timetable", "classroom", "all_classes", "tutorials", "staff_room", "my_files", "my_earnings", "my_information"),
    "student": ("home", "posts", "meeting_room", "timetable", "assignments", "progress", "materials", "recordings", "final_test", "fees", "tutorials", "my_files", "my_information"),
    "invigilator": ("final_test", "meeting_room"),
}
TAB_AREA = {a: a for a in AREAS}   # every tab that is not home/dashboard is guarded by the area of the same name
TAB_AREA["interest"] = "admissions"   # v0.8.60: the Interest list goes with Admissions


# v0.8.37: tabs shown when the person has ANY of these areas (a limited account without them does not get an empty page)
TAB_ANY = {("admin", "timetable"): ("batches", "classroom"), ("student", "my_files"): ("materials", "assignments", "tutorials", "fees"),
           ("teacher", "my_files"): ("classroom", "tutorials")}


# v0.8.47: tabs only a full admin (no permission limit) ever gets; there is no area to tick for them.
# v0.8.48: empty. Every admin may see "Who's online"; only the superadmin may act on it (checked by the server on every action).
FULL_ONLY = set()
# v0.8.70: tabs a role always has, whatever its permission list
ALWAYS = {("teacher", "office"), ("student", "final_test"), ("invigilator", "final_test")}


def tabs_for(role, perms):
    """Tabs a person may see. perms is None (everything their role has) or a list of areas."""
    def ok(t):
        if perms is None: return TAB_AREA.get(t) not in OPT_IN.get(role, ())   # v0.8.90: an opt-in tab is not part of "everything"
        if t == "all_classes" and "classroom" not in perms: return False
        if (role, t) in FULL_ONLY: return False
        if (role, t) in ALWAYS: return True
        if (role, t) in TAB_ANY: return any(a in perms for a in TAB_ANY[(role, t)])
        return t not in TAB_AREA or TAB_AREA[t] in perms
    return [t for t in ROLE_TABS.get(role, ()) if ok(t)]


_URL = re.compile(r"^https://\S+$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def default_of(key):
    return SETTINGS[key]["default"]


def validate(key, v):
    """Error message or None. Empty means 'use the default'."""
    s = SETTINGS.get(key)
    if not s: return "Unknown setting"
    v = "" if v is None else str(v).strip()
    if not v: return None
    t, label = s["type"], s["label"]
    if t == "number":
        if not re.fullmatch(r"\d{1,6}", v): return f"{label}: enter a whole number"
        if s["min"] is not None and int(v) < s["min"] or s["max"] is not None and int(v) > s["max"]:
            return f"{label}: must be between {s['min']} and {s['max']}"
    elif t == "bool":
        if v not in ("0", "1"): return f"{label}: must be on or off"
    elif t == "select":
        if v not in s["options"]: return f"{label}: choose one of {', '.join(s['options'])}"
    elif t == "url":
        if not _URL.match(v): return f"{label}: must start with https://"
    elif t == "email":
        if not _EMAIL.match(v): return f"{label}: enter a valid email"
    if len(v) > (2000 if t == "longtext" else 300): return f"{label}: too long"
    return None
