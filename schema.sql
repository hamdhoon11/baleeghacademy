-- Baleegh Academy Portal schema. Written in SQLite style; dbx.py translates it for PostgreSQL automatically
-- (AUTOINCREMENT -> identity column, datetime('now') -> UTC text, REAL -> DOUBLE PRECISION). Dates and times are TEXT on both.
-- Keep new tables in this file with `CREATE TABLE IF NOT EXISTS`; a table whose first column is `id INTEGER PRIMARY KEY AUTOINCREMENT`
-- gets its new id back after INSERT on both engines. The tables are created again whenever this file changes.
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','teacher','student','invigilator')),
  phone TEXT,
  lang TEXT NOT NULL DEFAULT 'en' CHECK (lang IN ('en','dv')),
  is_active INTEGER NOT NULL DEFAULT 1,
  must_change_password INTEGER NOT NULL DEFAULT 0,
  login_id TEXT,               -- Session 11: ID used to sign in (student/teacher code, admins BAL/A/NNN); unique index made in dbx.init_schema
  permissions TEXT,            -- admins only: NULL = full admin, else comma list of allowed areas
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  -- v0.8.47: who is online, and account control by a full admin (presence.py). Times are UTC 'YYYY-MM-DD HH:MM:SS'.
  last_seen_at TEXT,           -- last signed-in request (written at most every 30 seconds)
  last_login_at TEXT,
  signed_out_at TEXT,          -- pressed Sign out, or was signed out by an admin; offline until the next request
  last_ip TEXT,
  last_agent TEXT,             -- browser user-agent, cut to 200 characters
  token_version INTEGER NOT NULL DEFAULT 0,   -- raised to sign the person out everywhere; tokens carry it as "tv"
  suspended_at TEXT,           -- set = cannot sign in until a full admin restores the account
  suspend_reason TEXT,
  paused_until TEXT,           -- set and in the future = cannot sign in until then; lifts by itself
  pause_reason TEXT,
  account_changed_by INTEGER,  -- the full admin who last suspended, paused or restored
  account_message TEXT,        -- optional message shown to a paused or suspended person when they try to sign in
  is_super INTEGER NOT NULL DEFAULT 0   -- v0.8.48: superadmin (see app.is_super); only a full admin can hold it
);
CREATE TABLE IF NOT EXISTS students (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  date_of_birth TEXT,
  grade TEXT,
  island TEXT,
  guardian_name TEXT,
  guardian_relationship TEXT,
  guardian_phone TEXT,
  student_code TEXT            -- permanent ID, BAL/<COURSE CODE>/<NNN> (Session 10); unique index made in dbx.init_schema
);
CREATE TABLE IF NOT EXISTS teachers (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  bio TEXT,
  teacher_code TEXT,           -- BAL/T/<NNN>
  is_head INTEGER NOT NULL DEFAULT 0   -- v0.8.58: head teacher (moderates the Teachers' room)
);
CREATE TABLE IF NOT EXISTS courses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  level TEXT,
  description TEXT,
  textbook TEXT,
  monthly_fee_mvr INTEGER NOT NULL DEFAULT 0 CHECK (monthly_fee_mvr >= 0),
  registration_fee_mvr INTEGER NOT NULL DEFAULT 0 CHECK (registration_fee_mvr >= 0),   -- Session 31: one-time, charged at first enrolment in the course
  days_per_week INTEGER,
  minutes_per_class INTEGER,
  status TEXT NOT NULL DEFAULT 'upcoming' CHECK (status IN ('open','upcoming','closed')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  kind TEXT NOT NULL DEFAULT 'course' CHECK (kind IN ('course','tuition')),   -- Session 10
  code TEXT,                                                                   -- e.g. AL1, G8M; unique
  is_active INTEGER NOT NULL DEFAULT 1,
  pass_mark INTEGER NOT NULL DEFAULT 50   -- v0.8.89: out of 100, used with course_result_parts
);
CREATE TABLE IF NOT EXISTS batches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  course_id INTEGER NOT NULL REFERENCES courses(id),
  code TEXT NOT NULL,
  days TEXT,                 -- e.g. 'Sun,Tue,Thu'
  start_time TEXT,           -- 'HH:MM' 24h, Maldives time
  end_time TEXT,             -- v0.8.58: 'HH:MM', after start_time; NULL = the course's minutes per class decide the length
  last_class_date TEXT,      -- v0.8.82: 'YYYY-MM-DD'; no classes are shown after it and no monthly invoices are made for later months
  test_date TEXT,            -- v0.8.82: 'YYYY-MM-DD'; shown in the timetable and on Home (the next thing after the last class)
  test_time TEXT,            -- v0.8.82: 'HH:MM'; NULL = the batch's class time
  apply_closed INTEGER NOT NULL DEFAULT 0,   -- v0.8.82: 1 = not offered on the apply form (the batch can still be open or running)
  start_date TEXT,
  capacity INTEGER NOT NULL DEFAULT 20,
  teacher_id INTEGER REFERENCES users(id),
  meet_link TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','running','closed')),
  UNIQUE (course_id, code)
);
CREATE TABLE IF NOT EXISTS enrollments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES users(id),
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','waitlist','dropped','completed')),
  enrolled_at TEXT NOT NULL DEFAULT (datetime('now')),
  enrol_code TEXT,             -- BAL/<COURSE CODE>/E<NNN> (Session 10)
  UNIQUE (student_id, batch_id)
);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  action TEXT NOT NULL,
  entity TEXT,
  entity_id INTEGER,
  detail TEXT,
  at TEXT NOT NULL DEFAULT (datetime('now')),
  user_role TEXT,
  login_id TEXT,
  course_id INTEGER,
  batch_id INTEGER,
  old_value TEXT,
  new_value TEXT,
  ip TEXT
);
-- Session 21: empty except for the moment the one-off backfill runs; the audit_log triggers read it
CREATE TABLE IF NOT EXISTS audit_unlock (flag INTEGER NOT NULL);
-- Session 22: a substitute teacher for one class or a date range. batches.teacher_id never changes.
-- Access runs from class_date to COALESCE(ends_on, class_date), both inclusive (Maldives dates); removed_at ends it early.
CREATE INDEX IF NOT EXISTS idx_batches_teacher ON batches(teacher_id);
CREATE INDEX IF NOT EXISTS idx_enroll_student ON enrollments(student_id);
CREATE INDEX IF NOT EXISTS idx_enroll_batch ON enrollments(batch_id);

-- Phase 2: admissions
CREATE TABLE IF NOT EXISTS applications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ref TEXT NOT NULL UNIQUE,
  full_name TEXT NOT NULL,
  date_of_birth TEXT NOT NULL,
  is_minor INTEGER NOT NULL DEFAULT 0,
  grade TEXT,
  phone TEXT NOT NULL,
  email TEXT NOT NULL,
  island TEXT,
  course_id INTEGER NOT NULL REFERENCES courses(id),
  batch_id INTEGER REFERENCES batches(id),
  id_file TEXT,
  guardian_name TEXT,
  guardian_relationship TEXT,
  guardian_phone TEXT,
  guardian_id_file TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','waitlist')),
  reject_reason TEXT,
  student_user_id INTEGER REFERENCES users(id),
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  contacted_at TEXT,                          -- v0.8.65: the last time the office opened WhatsApp to this applicant (Maldives time, ISO)
  contacted_by INTEGER REFERENCES users(id),
  contact_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_app_status ON applications(status);

-- Phase 3: learning tools
-- sessions: one row per dated class that is held, cancelled or added as an extra. The normal weekly pattern comes from batches.days + start_time.
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  session_date TEXT NOT NULL,          -- YYYY-MM-DD, Maldives date
  start_time TEXT NOT NULL,            -- HH:MM, Maldives time
  status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled','held','cancelled')),
  topic TEXT,
  note TEXT,
  meet_link TEXT,                      -- one-off link for this class only (Session 4); NULL = use the batch's link
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (batch_id, session_date, start_time)
);
-- v0.8.45: moved below sessions (it refers to sessions; PostgreSQL needs that table to exist first)
CREATE TABLE IF NOT EXISTS substitutions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  class_date TEXT NOT NULL,
  session_id INTEGER REFERENCES sessions(id),
  original_teacher_id INTEGER REFERENCES users(id),
  substitute_teacher_id INTEGER NOT NULL REFERENCES users(id),
  reason TEXT,
  created_by INTEGER REFERENCES users(id),
  ends_on TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  removed_at TEXT,
  removed_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_subs_teacher ON substitutions(substitute_teacher_id);
CREATE INDEX IF NOT EXISTS idx_subs_batch ON substitutions(batch_id);
CREATE TABLE IF NOT EXISTS attendance (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL CHECK (status IN ('present','late','absent','excused')),
  note TEXT,
  marked_by INTEGER REFERENCES users(id),
  marked_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (session_id, student_id)
);
CREATE TABLE IF NOT EXISTS assignments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  title TEXT NOT NULL,
  description TEXT,
  kind TEXT NOT NULL DEFAULT 'assignment' CHECK (kind IN ('assignment','test')),  -- tests have no student submission; teacher enters marks
  due_date TEXT,
  max_points INTEGER NOT NULL DEFAULT 100 CHECK (max_points > 0),
  attachment TEXT,        -- optional file from the teacher (worksheet, instructions); stored name
  attachment_name TEXT,   -- the name the teacher gave it, shown on download
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  result_part TEXT        -- v0.8.89: 'classwork' or 'final_test'; NULL = the usual part for its kind (results.py)
);
-- submissions doubles as the grade record: a row with grade but no submitted_at is a mark entered by the teacher.
CREATE TABLE IF NOT EXISTS submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id),
  text_answer TEXT,
  file TEXT,
  file_name TEXT,
  submitted_at TEXT,
  is_late INTEGER NOT NULL DEFAULT 0,
  grade REAL,
  feedback TEXT,
  graded_by INTEGER REFERENCES users(id),
  graded_at TEXT,
  UNIQUE (assignment_id, student_id)
);
CREATE TABLE IF NOT EXISTS materials (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  title TEXT NOT NULL,
  description TEXT,
  kind TEXT NOT NULL CHECK (kind IN ('file','link')),
  file TEXT,
  file_name TEXT,
  url TEXT,
  uploaded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_sessions_batch ON sessions(batch_id, session_date);
CREATE INDEX IF NOT EXISTS idx_att_student ON attendance(student_id);
CREATE INDEX IF NOT EXISTS idx_assign_batch ON assignments(batch_id);
CREATE INDEX IF NOT EXISTS idx_sub_student ON submissions(student_id);
CREATE INDEX IF NOT EXISTS idx_mat_batch ON materials(batch_id);

-- Session 5: class recordings. A teacher adds a Google Drive link with a title and the class date, per batch. The video stays in Drive.
CREATE TABLE IF NOT EXISTS recordings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  recorded_on TEXT NOT NULL,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_rec_batch ON recordings(batch_id, recorded_on);

-- Phase 5 (started): tutorials library. Anyone signed in can read and post; each post can have written text, a file, a link, or any mix.
-- Admins can delete any post; everyone else only their own. Every post and delete is written to audit_log.
CREATE TABLE IF NOT EXISTS tutorials (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  body TEXT,
  course_id INTEGER REFERENCES courses(id),
  file TEXT,
  file_name TEXT,
  url TEXT,
  uploaded_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  max_points INTEGER DEFAULT 100,               -- v0.8.37: marks out of; NULL = comments only
  CHECK (body IS NOT NULL OR file IS NOT NULL OR url IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_tut_course ON tutorials(course_id);

-- Session 2: only teachers and admins post tutorials (older student posts stay, read-only). Students send one answer per tutorial:
-- written text, a file, or both. Sending again replaces the earlier answer.
CREATE TABLE IF NOT EXISTS tutorial_submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tutorial_id INTEGER NOT NULL REFERENCES tutorials(id),
  student_id INTEGER NOT NULL REFERENCES users(id),
  text_answer TEXT,
  file TEXT,
  file_name TEXT,
  submitted_at TEXT NOT NULL DEFAULT (datetime('now')),
  grade REAL,                                   -- v0.8.37: tutorial grading (same rules as assignments)
  feedback TEXT,
  graded_by INTEGER REFERENCES users(id),
  graded_at TEXT,
  UNIQUE (tutorial_id, student_id),
  CHECK (text_answer IS NOT NULL OR file IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_tutsub_student ON tutorial_submissions(student_id);

-- Phase 4: fees and payments. All money is whole MVR in INTEGER columns (never floats).
-- Postgres: the only SQLite-specific part is AUTOINCREMENT (see the note at the top of this file); these tables get created_at from the app, so they have no datetime('now') defaults.
-- The invoice number is derived, not stored: INV-<YYYYMM>-<id padded to 4>.
CREATE TABLE IF NOT EXISTS families (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  concession_kind TEXT CHECK (concession_kind IN ('fixed','percent')),
  concession_value INTEGER NOT NULL DEFAULT 0 CHECK (concession_value >= 0),   -- entered by the admin; no default rate is assumed
  concession_reason TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS family_members (
  student_id INTEGER PRIMARY KEY REFERENCES users(id),        -- a student belongs to at most one family
  family_id INTEGER NOT NULL REFERENCES families(id) ON DELETE CASCADE,
  concession_applies INTEGER NOT NULL DEFAULT 1                -- admin chooses which children get the concession
);
-- v0.8.45: revenue types (what an invoice is for). Built-in: monthly and registration (code = the invoice kind they stand for); the office can add more.
CREATE TABLE IF NOT EXISTS revenue_types (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  code TEXT UNIQUE,                                            -- 'monthly' / 'registration' for the built-in two, NULL for types added later
  ledger_code TEXT,                                            -- v0.8.64: the registry's Revenue Code (1001 registration, 1002 monthly, ...), used by the registry import and the income statement
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  enrollment_id INTEGER REFERENCES enrollments(id),            -- v0.8.45: NULL on a manual invoice not tied to an enrolment
  student_id INTEGER REFERENCES users(id),                     -- v0.8.45: NULL for a customer who is not in the portal (customer_name)
  course_id INTEGER REFERENCES courses(id),           -- snapshot, for reports
  batch_id INTEGER REFERENCES batches(id),
  period TEXT NOT NULL CHECK (length(period) = 7),             -- 'YYYY-MM'
  description TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'monthly',                         -- Session 31: monthly or registration (period is then 'REG-FEE'; never part of teacher earnings)
  amount_mvr INTEGER NOT NULL CHECK (amount_mvr >= 0),         -- course fee at generation time
  discount_mvr INTEGER NOT NULL DEFAULT 0 CHECK (discount_mvr >= 0),
  amount_due_mvr INTEGER NOT NULL CHECK (amount_due_mvr >= 0),
  paid_mvr INTEGER NOT NULL DEFAULT 0 CHECK (paid_mvr >= 0),   -- sum of payments not reversed (kept in step by payments.recompute)
  waived_mvr INTEGER NOT NULL DEFAULT 0 CHECK (waived_mvr >= 0),
  due_date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid','slip_submitted','paid','void','waived')),  -- 'overdue' is derived, never stored
  status_reason TEXT,                                          -- why it was voided or waived
  discount_note TEXT,
  notes TEXT,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  customer_name TEXT,                                          -- v0.8.45: manual invoice for someone not in the portal (walk-in / cash customer)
  customer_phone TEXT,
  revenue_type_id INTEGER REFERENCES revenue_types(id),        -- v0.8.45: NULL = the built-in type whose code is `kind`
  UNIQUE (enrollment_id, period),
  CHECK (discount_mvr <= amount_mvr),
  CHECK (amount_due_mvr = amount_mvr - discount_mvr)
);
CREATE TABLE IF NOT EXISTS discounts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  scope TEXT NOT NULL CHECK (scope IN ('enrollment','invoice')),   -- enrollment = recurring, invoice = one-off
  enrollment_id INTEGER REFERENCES enrollments(id),
  invoice_id INTEGER REFERENCES invoices(id),
  kind TEXT NOT NULL CHECK (kind IN ('fixed','percent')),
  value INTEGER NOT NULL CHECK (value > 0),
  amount_mvr INTEGER,                                          -- invoice scope: MVR actually taken off
  reason TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  ended_by INTEGER REFERENCES users(id),
  ended_at TEXT,
  CHECK ((scope = 'enrollment' AND enrollment_id IS NOT NULL) OR (scope = 'invoice' AND invoice_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS payment_slips (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  student_id INTEGER REFERENCES users(id),                     -- v0.8.45: NULL for a slip the office attached for a customer not in the portal
  file TEXT NOT NULL,                                          -- private storage name, never a public URL
  file_name TEXT,
  file_hash TEXT NOT NULL,                                     -- sha256, to warn when the same slip is used twice
  amount_mvr INTEGER NOT NULL CHECK (amount_mvr > 0),          -- what the student says they transferred
  transfer_date TEXT NOT NULL,
  reference TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','verified','rejected','reversed')),
  reject_reason TEXT,
  reviewed_by INTEGER REFERENCES users(id),
  reviewed_at TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  student_id INTEGER REFERENCES users(id),                     -- v0.8.45: NULL when the invoice is for a customer not in the portal
  amount_mvr INTEGER NOT NULL CHECK (amount_mvr > 0),
  method TEXT NOT NULL CHECK (method IN ('bank_transfer','cash','other','gateway')),   -- 'gateway' is reserved for a future online gateway
  paid_on TEXT NOT NULL,
  reference TEXT,
  note TEXT,
  slip_id INTEGER REFERENCES payment_slips(id),
  receipt_seq INTEGER NOT NULL UNIQUE,                         -- never reused, even if the payment is reversed
  receipt_no TEXT NOT NULL UNIQUE,
  recorded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  reversed_at TEXT,
  reversed_by INTEGER REFERENCES users(id),
  reverse_reason TEXT
  -- v0.8.81 (added by dbx.init_schema): no_slip_reason, no_slip_by, no_slip_at: the office said this payment needs no slip (lost, paid by
  -- cheque...), so it leaves the "Payments without a slip" list in Fees -> Record payment
);
CREATE TABLE IF NOT EXISTS reminders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  channel TEXT NOT NULL CHECK (channel IN ('whatsapp','viber','email')),
  recipient TEXT NOT NULL CHECK (recipient IN ('student','guardian')),
  sent_by INTEGER REFERENCES users(id),
  sent_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS counters (
  name TEXT PRIMARY KEY,
  value INTEGER NOT NULL
);
INSERT INTO counters(name, value) VALUES ('receipt', 0) ON CONFLICT (name) DO NOTHING;
CREATE INDEX IF NOT EXISTS idx_inv_student ON invoices(student_id);
CREATE INDEX IF NOT EXISTS idx_inv_period ON invoices(period, status);
CREATE INDEX IF NOT EXISTS idx_inv_due ON invoices(due_date);
CREATE INDEX IF NOT EXISTS idx_pay_invoice ON payments(invoice_id);
CREATE INDEX IF NOT EXISTS idx_pay_paid_on ON payments(paid_on);
CREATE INDEX IF NOT EXISTS idx_slip_status ON payment_slips(status);
CREATE INDEX IF NOT EXISTS idx_slip_invoice ON payment_slips(invoice_id);
CREATE INDEX IF NOT EXISTS idx_slip_hash ON payment_slips(file_hash);
CREATE INDEX IF NOT EXISTS idx_rem_invoice ON reminders(invoice_id);
CREATE INDEX IF NOT EXISTS idx_disc_enroll ON discounts(enrollment_id);

-- Session 13: one row for every transfer between batches and every withdrawal (enrolment set to 'dropped').
-- History only: attendance, submissions and grades are never touched. Nothing in the app updates or deletes these rows.
CREATE TABLE IF NOT EXISTS enrollment_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES users(id),
  from_batch_id INTEGER REFERENCES batches(id),
  to_batch_id INTEGER REFERENCES batches(id),
  kind TEXT NOT NULL CHECK (kind IN ('transfer','withdrawal')),
  effective_date TEXT,          -- YYYY-MM-DD; NULL only for old rows whose date is unknown
  reason TEXT,
  by_user INTEGER REFERENCES users(id),
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_enrol_events_student ON enrollment_events(student_id);
CREATE INDEX IF NOT EXISTS idx_enrol_events_date ON enrollment_events(effective_date);

-- Session 23: expenses. Whole MVR amounts (same as payments). Receipt files live in the private "receipts" storage area.
CREATE TABLE IF NOT EXISTS expense_categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  code TEXT,                                                   -- v0.8.64: the registry's Expense Code (5001 marketing, ...)
  kind TEXT NOT NULL DEFAULT 'operating' CHECK (kind IN ('operating','capital')),   -- v0.8.64: capital spending (Cap-EX) is shown apart in the income statement
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS expenses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  expense_date TEXT NOT NULL,
  amount_mvr INTEGER NOT NULL CHECK (amount_mvr > 0),
  category_id INTEGER NOT NULL REFERENCES expense_categories(id),
  description TEXT,
  receipt_file TEXT,
  receipt_name TEXT,
  entered_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_by INTEGER REFERENCES users(id),
  updated_at TEXT,
  recurring_id INTEGER,          -- v0.8.37: written by a recurring rule (NULL = entered by hand)
  recurring_month TEXT,
  teacher_id INTEGER REFERENCES users(id),  -- v0.8.51: a salary paid to this teacher (also a row in teacher_payments, linked by expense_id)
  supplier TEXT,                 -- v0.8.64: registry columns. Who was paid,
  supplier_gst_no TEXT,          --   their GST number,
  invoice_no TEXT,               --   their invoice number,
  gst_mvr REAL,                  --   the GST in it (information only; amount_mvr already includes it),
  usd_amount REAL,               --   the part paid in US dollars and
  fx_rate REAL,                  --   the MVR rate used for it,
  amount_exact REAL              --   and the exact amount before rounding to whole MVR
);
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date);
-- v0.8.37: monthly expenses. recurring_done records each month written, so a month deleted by hand is not written again.
CREATE TABLE IF NOT EXISTS recurring_expenses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category_id INTEGER NOT NULL REFERENCES expense_categories(id),
  amount_mvr INTEGER NOT NULL CHECK (amount_mvr > 0),
  day_of_month INTEGER NOT NULL CHECK (day_of_month BETWEEN 1 AND 28),
  description TEXT,
  start_month TEXT NOT NULL,
  end_month TEXT,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS recurring_done (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recurring_id INTEGER NOT NULL,
  recurring_month TEXT NOT NULL,
  expense_id INTEGER,
  UNIQUE (recurring_id, recurring_month)
);
CREATE INDEX IF NOT EXISTS idx_expenses_cat ON expenses(category_id);

-- Session 28: in-app notifications. One row per person per message. dedupe_key (optional) makes a scheduled reminder fire once:
-- the unique index ignores the second insert for the same person and key. Rows with no key (events) are never deduplicated.
CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT,
  link TEXT,
  dedupe_key TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  read_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_notif_dedupe ON notifications(user_id, dedupe_key);

-- Session 29: WhatsApp click-to-chat log. One row each time an admin opened a prepared message for a person (so nobody is messaged twice by accident).
CREATE TABLE IF NOT EXISTS wa_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  to_kind TEXT NOT NULL,          -- student, teacher or guardian
  phone TEXT,
  preview TEXT,                   -- first 80 characters of the message
  sent_by INTEGER REFERENCES users(id),
  sent_at TEXT NOT NULL           -- Maldives time, ISO
);
CREATE INDEX IF NOT EXISTS idx_wa_log_user ON wa_log(user_id, sent_at);

-- Session 30: teacher earnings, one row per batch and month, worked out from real payments (never from invoices).
-- status 'draft' can be recalculated; 'approved' (Session 31) is locked and never touched by a re-run.
CREATE TABLE IF NOT EXISTS teacher_earnings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  teacher_id INTEGER REFERENCES users(id),     -- the batch's teacher when it was calculated (NULL = batch had no teacher)
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  period TEXT NOT NULL,                         -- YYYY-MM
  collected_mvr INTEGER NOT NULL DEFAULT 0,     -- v0.8.51: fees FOR this month (invoice month) collected; a late row: collected after approval (can be negative)
  share_percent INTEGER NOT NULL DEFAULT 50,    -- teacher's percent used for this row
  teacher_share_mvr INTEGER NOT NULL DEFAULT 0,
  academy_share_mvr INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'draft',         -- draft | approved
  calculated_at TEXT,
  calculated_by INTEGER REFERENCES users(id),
  approved_at TEXT,
  approved_by INTEGER REFERENCES users(id),
  seq INTEGER NOT NULL DEFAULT 0,               -- v0.8.51: 0 = the month's own row; 1, 2, ... = fees for the month collected after it was approved (accrued)
  booked_month TEXT                             -- v0.8.51: for a late row, the month it was found (YYYY-MM)
);
-- v0.8.51: unique per (batch, month, seq); created in dbx.init_schema after the seq column exists (it replaces ux_earn_batch_period)
CREATE INDEX IF NOT EXISTS idx_earn_teacher ON teacher_earnings(teacher_id, period);

-- Session 31: payments made to teachers out of approved earnings.
CREATE TABLE IF NOT EXISTS teacher_payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  teacher_id INTEGER NOT NULL REFERENCES users(id),
  amount_mvr INTEGER NOT NULL CHECK (amount_mvr > 0),
  paid_on TEXT NOT NULL,
  method TEXT NOT NULL,
  reference TEXT,
  note TEXT,
  recorded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  voided_at TEXT,
  voided_by INTEGER REFERENCES users(id),
  void_reason TEXT,
  expense_id INTEGER              -- v0.8.51: the matching expense (salary); one payment = one expense, kept in step
);
CREATE INDEX IF NOT EXISTS idx_tpay_teacher ON teacher_payments(teacher_id, paid_on);

-- v0.8.34: uploaded files kept inside the database. Used on Vercel when no bucket is set (its disk loses files) or with FILE_STORAGE=db.
-- area: ids | learning | slips | receipts; name: the generated stored name the other tables point to. BLOB becomes BYTEA on PostgreSQL.
CREATE TABLE IF NOT EXISTS stored_files (
  area TEXT NOT NULL,
  name TEXT NOT NULL,
  content_type TEXT,
  size INTEGER NOT NULL DEFAULT 0,
  data BLOB NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (area, name)
);

-- v0.8.35: "Forgot password" requests. The portal sends no email, so the request goes to admins with the People area, who reset the
-- password and send it by WhatsApp. user_id is NULL when nothing matched what was typed (shown to admins, never to the requester).
CREATE TABLE IF NOT EXISTS password_help (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER REFERENCES users(id),
  login_text TEXT NOT NULL,
  contact TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','done','dismissed')),
  ip TEXT,
  created_at TEXT NOT NULL,
  handled_by INTEGER REFERENCES users(id),
  handled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_password_help_status ON password_help(status, user_id);

-- v0.8.47: every sign-in attempt (presence.py). user_id is NULL when the typed ID matched nobody. Kept 180 days.
CREATE TABLE IF NOT EXISTS login_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  login_text TEXT,
  ok INTEGER NOT NULL DEFAULT 0,
  reason TEXT,                 -- wrong password, unknown ID, account disabled, account_paused, account_suspended
  ip TEXT,
  agent TEXT,
  at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_login_events_user ON login_events(user_id, at);
CREATE INDEX IF NOT EXISTS idx_login_events_at ON login_events(at);

-- v0.8.57: attempt counters (sign-in, applications, Forgot password, slip uploads), shared by every server instance. See ratelimit.py.
CREATE TABLE IF NOT EXISTS rate_hits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bucket TEXT NOT NULL,
  k TEXT NOT NULL,
  at BIGINT NOT NULL           -- seconds since 1970
);
CREATE INDEX IF NOT EXISTS idx_rate_hits ON rate_hits(bucket, k, at);

-- v0.8.49: unexpected server errors ("Something went wrong on the server"), so the cause can be found without the hosting logs.
-- Kept 90 days / last 500. Never holds passwords or request bodies: only where, who, the error's type and message and the code lines.
CREATE TABLE IF NOT EXISTS server_errors (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ref TEXT NOT NULL,
  at TEXT NOT NULL,
  method TEXT,
  path TEXT,
  user_id INTEGER,
  error_type TEXT,
  message TEXT,
  trace TEXT
);

-- v0.8.58: Teachers' room (staffroom.py). Staff only: a group chat and a shared teachers' guide. Files sit in the private "learning" area.
CREATE TABLE IF NOT EXISTS staff_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT,
  file TEXT,
  file_name TEXT,
  reply_to INTEGER,                    -- another staff_messages.id (no reference, so a removed message never blocks anything)
  pinned_at TEXT,
  pinned_by INTEGER REFERENCES users(id),
  edited_at TEXT,
  deleted_at TEXT,                     -- soft delete: text and file are cleared, the row stays so replies still make sense
  deleted_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_staff_messages_pinned ON staff_messages(pinned_at);
CREATE TABLE IF NOT EXISTS staff_folders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  description TEXT,
  locked INTEGER NOT NULL DEFAULT 0,   -- 1 = only head teachers and admins add files
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS staff_files (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  folder_id INTEGER REFERENCES staff_folders(id),   -- NULL = not in a folder
  title TEXT NOT NULL,
  description TEXT,
  kind TEXT NOT NULL CHECK (kind IN ('file','link')),
  file TEXT,
  file_name TEXT,
  url TEXT,
  uploaded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT,
  updated_by INTEGER REFERENCES users(id)
);
-- v0.8.73: Teachers' room -> Test papers (testpapers.py). Seen only by the teacher who uploaded it, the head teachers and the admins.
CREATE TABLE IF NOT EXISTS test_papers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  teacher_id INTEGER NOT NULL REFERENCES users(id),   -- who uploaded it (the owner)
  title TEXT NOT NULL,
  batch_id INTEGER,                    -- optional; no reference, so deleting a batch never blocks on a paper
  test_date TEXT,
  notes TEXT,
  status TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted','changes','approved')),
  version INTEGER NOT NULL DEFAULT 1,  -- the latest version number
  reviewed_by INTEGER REFERENCES users(id),
  reviewed_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_test_papers_teacher ON test_papers(teacher_id);
CREATE TABLE IF NOT EXISTS test_paper_files (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  paper_id INTEGER NOT NULL REFERENCES test_papers(id),
  version INTEGER NOT NULL,
  file TEXT NOT NULL,
  file_name TEXT,
  note TEXT,
  uploaded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_test_paper_files_paper ON test_paper_files(paper_id);
CREATE TABLE IF NOT EXISTS test_paper_comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  paper_id INTEGER NOT NULL REFERENCES test_papers(id),
  user_id INTEGER REFERENCES users(id),   -- empty when the writer was removed from the portal
  body TEXT,
  decision TEXT CHECK (decision IS NULL OR decision IN ('approved','changes')),
  version INTEGER,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_test_paper_comments_paper ON test_paper_comments(paper_id);

-- v0.8.84: Classroom -> Outline and rules (classdocs.py). Uploaded by the office; read by the teachers and active students of the batches it is for.
CREATE TABLE IF NOT EXISTS class_docs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK (kind IN ('outline','rules')),
  scope TEXT NOT NULL CHECK (scope IN ('batch','course','all')),
  batch_id INTEGER REFERENCES batches(id),    -- only for scope 'batch'
  course_id INTEGER REFERENCES courses(id),   -- only for scope 'course'
  title TEXT NOT NULL,
  note TEXT,
  file TEXT NOT NULL,
  file_name TEXT,
  uploaded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- v0.8.60: Interest list (interest.py). People who want to join a batch, noted before they apply or are enrolled. A reference only.
CREATE TABLE IF NOT EXISTS interest_list (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),   -- a batch with names on its interest list cannot be deleted (close it instead)
  full_name TEXT NOT NULL,
  id_card TEXT NOT NULL,               -- upper case, no spaces (A123456 or a passport number)
  phone TEXT NOT NULL,
  email TEXT,
  notes TEXT,
  status TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting','contacted','joined','not_joining')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_interest_list_batch ON interest_list(batch_id);

-- v0.8.63: Notice board (posts.py). Posts for everyone, all students, all teachers or one batch. Files sit in the private "learning" area.
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  author_id INTEGER REFERENCES users(id),   -- moved to the removing admin when the author is removed (v0.8.61 rule)
  title TEXT NOT NULL,
  body TEXT,
  video_url TEXT,                      -- YouTube / Google Drive / Vimeo plays in the post; other https links show as a link
  audience TEXT NOT NULL DEFAULT 'everyone' CHECK (audience IN ('everyone','students','teachers','batch')),
  batch_id INTEGER REFERENCES batches(id),   -- only for audience 'batch'; a batch with posts cannot be deleted (close it instead)
  allow_comments INTEGER NOT NULL DEFAULT 1,
  pinned_at TEXT,
  pinned_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  edited_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_posts_batch ON posts(batch_id);
CREATE TABLE IF NOT EXISTS post_files (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL REFERENCES posts(id),
  file TEXT NOT NULL,
  file_name TEXT,
  kind TEXT NOT NULL DEFAULT 'file' CHECK (kind IN ('image','file')),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_post_files_post ON post_files(post_id);
CREATE TABLE IF NOT EXISTS post_reads (
  post_id INTEGER NOT NULL REFERENCES posts(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  read_at TEXT NOT NULL,
  PRIMARY KEY (post_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_post_reads_user ON post_reads(user_id);
CREATE TABLE IF NOT EXISTS post_comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL REFERENCES posts(id),
  user_id INTEGER REFERENCES users(id),
  body TEXT,                           -- emptied when the comment is deleted (soft delete)
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  deleted_at TEXT,
  deleted_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_post_comments_post ON post_comments(post_id);

-- v0.8.64: the office's comment on a student's fees in one batch (the "Comments" column of the registry's payment history sheets)
CREATE TABLE IF NOT EXISTS fee_notes (
  student_id INTEGER NOT NULL REFERENCES users(id),
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  note TEXT NOT NULL,
  updated_by INTEGER REFERENCES users(id),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (student_id, batch_id)
);

-- v0.8.70: Office (office.py). Admin chats (teachers can be added), tasks with superadmin approval, and the office documents library.
CREATE TABLE IF NOT EXISTS office_threads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK (kind IN ('admins','group','direct')),   -- admins = every admin with the Office area, no member rows needed
  title TEXT,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  last_message_at TEXT,
  archived_at TEXT
);
CREATE TABLE IF NOT EXISTS office_members (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  thread_id INTEGER NOT NULL REFERENCES office_threads(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  added_by INTEGER REFERENCES users(id),
  added_at TEXT NOT NULL DEFAULT (datetime('now')),
  removed_at TEXT,                     -- a removed member keeps nothing: they stop seeing the conversation
  UNIQUE (thread_id, user_id)
);
-- read marks and mute per person, also for the Admins conversation (which has no member rows)
CREATE TABLE IF NOT EXISTS office_reads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  thread_id INTEGER NOT NULL REFERENCES office_threads(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  last_read_id INTEGER NOT NULL DEFAULT 0,
  muted INTEGER NOT NULL DEFAULT 0,
  UNIQUE (thread_id, user_id)
);
CREATE TABLE IF NOT EXISTS office_docs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  doc_no TEXT NOT NULL UNIQUE,         -- DOC-2026-0001: the number to quote when asking about a document
  title TEXT NOT NULL,                 -- the name the sender gave it (required)
  file TEXT,                           -- stored file key, private area "learning"; NULL once deleted
  file_name TEXT NOT NULL,             -- the original file name
  size_bytes INTEGER,
  thread_id INTEGER REFERENCES office_threads(id),
  task_id INTEGER,                     -- office_tasks.id when sent on a task
  uploaded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  renamed_at TEXT,
  deleted_at TEXT,
  deleted_by INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS office_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  thread_id INTEGER NOT NULL REFERENCES office_threads(id),
  user_id INTEGER REFERENCES users(id),
  kind TEXT NOT NULL DEFAULT 'text' CHECK (kind IN ('text','system')),
  body TEXT,
  doc_id INTEGER REFERENCES office_docs(id),
  task_id INTEGER,                     -- a message that points at a task
  urgent INTEGER NOT NULL DEFAULT 0,   -- sent as an urgent alert (stays on screen; goes through Do Not Disturb where the person allowed the portal)
  reply_to INTEGER,
  edited_at TEXT,
  deleted_at TEXT,
  deleted_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_office_messages_thread ON office_messages(thread_id, id);
CREATE TABLE IF NOT EXISTS office_tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_no TEXT NOT NULL UNIQUE,        -- TSK-0001
  kind TEXT NOT NULL DEFAULT 'task' CHECK (kind IN ('task','request')),   -- request = asking the superadmin to approve something
  title TEXT NOT NULL,
  description TEXT,
  assigned_to INTEGER REFERENCES users(id),
  created_by INTEGER NOT NULL REFERENCES users(id),
  priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('low','normal','high','urgent')),
  due_date TEXT,
  needs_approval INTEGER NOT NULL DEFAULT 1,
  urgent INTEGER NOT NULL DEFAULT 0,   -- given with an urgent alert
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','submitted','approved','returned','done','cancelled','rejected')),
  thread_id INTEGER REFERENCES office_threads(id),
  submitted_at TEXT,
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  decision_note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS office_task_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id INTEGER NOT NULL REFERENCES office_tasks(id),
  user_id INTEGER REFERENCES users(id),
  kind TEXT NOT NULL,                  -- created, comment, status, assigned, edited, submitted, approved, returned, rejected, cancelled, document
  note TEXT,
  doc_id INTEGER REFERENCES office_docs(id),
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_office_task_events ON office_task_events(task_id, id);

-- v0.8.70: users.can_send_urgent (0/1, added by dbx.init_schema): the superadmin lets this admin or teacher send urgent alerts in the Office.
-- v0.8.70: phone and computer pop-up notifications (push.py). One row per device that said yes.
CREATE TABLE IF NOT EXISTS push_subs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  endpoint TEXT NOT NULL UNIQUE,
  p256dh TEXT NOT NULL,
  auth TEXT NOT NULL,
  device TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  last_ok_at TEXT,
  fails INTEGER NOT NULL DEFAULT 0
);

-- v0.8.76: Office -> Notes (office.py). Admins' notes: private (only the writer) or shared with every admin who has the Office.
CREATE TABLE IF NOT EXISTS office_notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT,
  body TEXT,                              -- lines "[ ] ..." and "[x] ..." are a checklist, ticked on the card
  shared INTEGER NOT NULL DEFAULT 0,      -- 0 = only the writer; 1 = every admin with the Office area can read and edit it
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','done')),
  pinned INTEGER NOT NULL DEFAULT 0,      -- pinned by the writer (private) or for everyone (shared)
  color TEXT NOT NULL DEFAULT 'plain',
  due_date TEXT,                          -- YYYY-MM-DD; the daily reminder run notifies the writer on that day if still open
  remind INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_by INTEGER REFERENCES users(id),
  updated_at TEXT,
  done_by INTEGER REFERENCES users(id),
  done_at TEXT,
  deleted_at TEXT,
  deleted_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_office_notes_owner ON office_notes(created_by, deleted_at);

-- v0.8.77: money removals asked for by an admin limited to certain areas wait here for a full admin (removals.py)
CREATE TABLE IF NOT EXISTS removal_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  action TEXT NOT NULL,                -- invoice_void, invoice_waive, invoices_void_open, payment_reverse, expense_delete, teacher_payment_void
  entity TEXT NOT NULL,
  entity_id INTEGER NOT NULL,
  summary TEXT,
  amount_mvr INTEGER,
  reason TEXT,
  method TEXT NOT NULL,                -- the original request, run again when a full admin approves
  path TEXT NOT NULL,
  payload TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','cancelled','failed')),
  requested_by INTEGER REFERENCES users(id),
  requested_at TEXT NOT NULL,
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  decision_note TEXT,
  result TEXT,
  audit_ids TEXT                       -- the activity-log rows the approved change wrote
);
CREATE INDEX IF NOT EXISTS idx_removal_requests_status ON removal_requests(status);
-- v0.8.78: Office -> Updates (portalupdates.py). The list of changes itself is read from the CHANGES-v*.md files shipped with the portal.
-- office_updates: one row per version this portal has run. first_seen_at = when it first went live here; notified_at = when the admins were told.
CREATE TABLE IF NOT EXISTS office_updates (
  version TEXT PRIMARY KEY,               -- "0.8.78"
  first_seen_at TEXT NOT NULL,
  notified_at TEXT
);
-- office_update_reads: the newest version each admin has looked at in Office -> Updates (drives the "New" marks and the badge).
CREATE TABLE IF NOT EXISTS office_update_reads (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  seen_version TEXT NOT NULL,
  seen_at TEXT NOT NULL
);
-- v0.8.85: final tests (finaltest.py). The admin sets the test up, chooses the invigilators and gives students access; the invigilator watches.
CREATE TABLE IF NOT EXISTS final_tests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  title TEXT NOT NULL,
  test_url TEXT,                            -- the link to the test (Google Form or other); students get it only while the test runs
  embed INTEGER NOT NULL DEFAULT 1,         -- 1 = shown inside the test area, 0 = opened in a new tab
  starts_at TEXT NOT NULL,                  -- UTC, like every other time in the portal
  duration_min INTEGER NOT NULL,
  early_min INTEGER NOT NULL DEFAULT 15,    -- the test area opens this long before the start
  late_min INTEGER NOT NULL DEFAULT 15,     -- after this nobody new may enter (0 = no limit)
  handin_min INTEGER NOT NULL DEFAULT 2,    -- time to press Submit after the time is up
  extra_min INTEGER NOT NULL DEFAULT 0,     -- time added for everyone during the test
  camera TEXT NOT NULL DEFAULT 'required' CHECK (camera IN ('required','optional','off')),
  mic INTEGER NOT NULL DEFAULT 0,           -- 1 = the invigilator can listen
  rules TEXT,                               -- empty = the rules in Settings
  ended_at TEXT,
  ended_by INTEGER REFERENCES users(id),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT,
  paper_file TEXT,                          -- v0.8.86: the question paper (PDF, JPG or PNG)
  paper_name TEXT,
  reading_min INTEGER NOT NULL DEFAULT 0,   -- time to read the paper before the writing time starts (used only when there is a paper)
  uploads INTEGER NOT NULL DEFAULT 0,       -- 1 = students upload scans of their written work in the hand-in time
  max_points INTEGER NOT NULL DEFAULT 100,
  assignment_id INTEGER REFERENCES assignments(id)   -- the gradebook entry, made when the first grade is approved
);
CREATE INDEX IF NOT EXISTS idx_final_tests_batch ON final_tests(batch_id);
CREATE TABLE IF NOT EXISTS final_test_invigilators (
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  PRIMARY KEY (test_id, user_id)
);
-- v0.8.93: further question papers of a test. The test's own paper (final_tests.paper_file, test_url) is paper 0, for everyone who is given no other
CREATE TABLE IF NOT EXISTS final_test_papers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  label TEXT NOT NULL,
  file TEXT,
  file_name TEXT,
  test_url TEXT,
  created_at TEXT NOT NULL
);
-- v0.8.93: the other batches that take the same test (final_tests.batch_id is the first one). The first batch has a row only when it was given another paper
CREATE TABLE IF NOT EXISTS final_test_batches (
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  paper_id INTEGER REFERENCES final_test_papers(id),   -- NULL = the test's own paper
  assignment_id INTEGER REFERENCES assignments(id),    -- this batch's gradebook entry (the first batch's is final_tests.assignment_id)
  PRIMARY KEY (test_id, batch_id)
);
CREATE INDEX IF NOT EXISTS idx_final_test_batches ON final_test_batches(batch_id);
-- one row = this student was given access to this test by an admin
CREATE TABLE IF NOT EXISTS final_test_students (
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  student_id INTEGER NOT NULL REFERENCES users(id),
  granted_by INTEGER REFERENCES users(id),
  granted_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'allowed' CHECK (status IN ('allowed','in','finished','removed')),
  client_id TEXT,                           -- the one device or tab that is in the test area now
  entered_at TEXT,
  finished_at TEXT,
  last_seen_at TEXT,
  late_ok INTEGER NOT NULL DEFAULT 0,
  extra_min INTEGER NOT NULL DEFAULT 0,
  cam INTEGER NOT NULL DEFAULT 0,
  mic INTEGER NOT NULL DEFAULT 0,
  away INTEGER NOT NULL DEFAULT 0,
  away_count INTEGER NOT NULL DEFAULT 0,
  hand INTEGER NOT NULL DEFAULT 0,
  frame TEXT,                               -- latest still picture only (base64 JPEG); emptied when the student finishes. No video is ever stored
  frame_at TEXT,
  wrote_at TEXT,                            -- v0.8.86: pressed "Stop writing" before the time was up; the hand-in time runs from here
  handin_extra INTEGER NOT NULL DEFAULT 0,
  work TEXT,                                -- where the work is: submitted, sent, released, graded, published (finalpapers.py)
  handed_in_at TEXT,
  grade REAL,                               -- not shown to the student before an admin approves it
  feedback TEXT,
  graded_by INTEGER REFERENCES users(id),
  graded_at TEXT,
  work_note TEXT,                           -- why it was sent back
  check_state TEXT,                         -- v0.8.92: handed in, still in the test area: waiting, ok (may press Finish), back (hand in again)
  check_note TEXT,
  batch_id INTEGER REFERENCES batches(id),  -- v0.8.93: the batch they take it with (NULL = the test's first batch): its teacher grades, its gradebook gets the grade
  paper_id INTEGER,                         -- their own question paper: NULL = the batch's, 0 = the test's own, else final_test_papers.id
  PRIMARY KEY (test_id, student_id)
);
CREATE TABLE IF NOT EXISTS final_test_files (   -- v0.8.86: the students' scanned pages
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  student_id INTEGER NOT NULL REFERENCES users(id),
  file TEXT NOT NULL,
  file_name TEXT,
  uploaded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_final_test_files ON final_test_files(test_id, student_id);
CREATE TABLE IF NOT EXISTS final_test_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  student_id INTEGER REFERENCES users(id),
  kind TEXT NOT NULL,
  detail TEXT,
  by_user INTEGER REFERENCES users(id),
  at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_final_test_events ON final_test_events(test_id, id);
CREATE TABLE IF NOT EXISTS final_test_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  student_id INTEGER REFERENCES users(id),  -- the student it is from or to; NULL = to everyone in the test
  from_staff INTEGER NOT NULL DEFAULT 0,
  user_id INTEGER REFERENCES users(id),
  body TEXT NOT NULL,
  at TEXT NOT NULL,
  batch_id INTEGER REFERENCES batches(id)   -- v0.8.93: to everyone of one batch (a teacher writes only to their own class)
);
CREATE INDEX IF NOT EXISTS idx_final_test_messages ON final_test_messages(test_id, id);
-- short notes the two browsers exchange to connect the camera directly; read once and deleted
CREATE TABLE IF NOT EXISTS final_test_signals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  to_peer TEXT NOT NULL,
  from_peer TEXT NOT NULL,
  kind TEXT NOT NULL,
  data TEXT,
  at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_final_test_signals ON final_test_signals(test_id, to_peer);
-- v0.8.94: the pages of staff that are in the test room now, so that teacher, invigilator and admin can talk to each other
CREATE TABLE IF NOT EXISTS final_test_staff (
  test_id INTEGER NOT NULL REFERENCES final_tests(id),
  peer TEXT NOT NULL,
  user_id INTEGER NOT NULL REFERENCES users(id),
  seen_at TEXT NOT NULL,
  PRIMARY KEY (test_id, peer)
);

-- v0.8.87: Meeting room (meetings.py): meetings and orientations held inside the portal. Nothing said or shown is stored; messages and attendance are.
CREATE TABLE IF NOT EXISTS meetings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  note TEXT,
  audience TEXT NOT NULL CHECK (audience IN ('everyone','staff','students','batch')),
  batch_id INTEGER REFERENCES batches(id),
  starts_at TEXT NOT NULL,                  -- UTC
  duration_min INTEGER NOT NULL DEFAULT 60,
  present TEXT NOT NULL DEFAULT 'hosts' CHECK (present IN ('hosts','everyone')),   -- who may present
  presenter_id INTEGER REFERENCES users(id),
  mode TEXT,                                -- how the people inside are connected now: direct or livekit
  opened_at TEXT,                           -- when the first host came in (people are told once)
  ended_at TEXT,
  ended_by INTEGER REFERENCES users(id),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meetings_start ON meetings(starts_at);
CREATE TABLE IF NOT EXISTS meeting_hosts (
  meeting_id INTEGER NOT NULL REFERENCES meetings(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  PRIMARY KEY (meeting_id, user_id)
);
CREATE TABLE IF NOT EXISTS meeting_people (   -- one row for each person who came
  meeting_id INTEGER NOT NULL REFERENCES meetings(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'in' CHECK (status IN ('in','left','removed')),
  client_id TEXT,                           -- the one device or tab that is in the room now
  first_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  seconds INTEGER NOT NULL DEFAULT 0,       -- time spent in the room
  mic INTEGER NOT NULL DEFAULT 0,
  cam INTEGER NOT NULL DEFAULT 0,
  hand INTEGER NOT NULL DEFAULT 0,
  mute_req INTEGER NOT NULL DEFAULT 0,      -- a host asked this page to turn its microphone off
  PRIMARY KEY (meeting_id, user_id)
);
CREATE TABLE IF NOT EXISTS meeting_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL REFERENCES meetings(id),
  user_id INTEGER REFERENCES users(id),
  body TEXT NOT NULL,
  at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meeting_messages ON meeting_messages(meeting_id, id);
-- short notes two browsers exchange to connect directly; read once and deleted
CREATE TABLE IF NOT EXISTS meeting_signals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id INTEGER NOT NULL REFERENCES meetings(id),
  to_user INTEGER NOT NULL,                 -- user ids; the rows live for seconds
  to_client TEXT NOT NULL,
  from_user INTEGER NOT NULL,
  from_client TEXT NOT NULL,
  kind TEXT NOT NULL,
  data TEXT,
  at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meeting_signals ON meeting_signals(meeting_id, to_user);

-- v0.8.89: results per course (results.py). Which parts make the final mark of a course, and the marks of each (they add up to 100). No rows = not set up.
CREATE TABLE IF NOT EXISTS course_result_parts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  course_id INTEGER NOT NULL REFERENCES courses(id),
  part TEXT NOT NULL CHECK (part IN ('classwork','tutorials','assignments','class_test','final_test')),
  weight INTEGER NOT NULL CHECK (weight BETWEEN 1 AND 100),
  UNIQUE (course_id, part)
);
-- The final result as it was published; later changes of marks or setup do not touch it until an admin publishes again.
CREATE TABLE IF NOT EXISTS final_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  student_id INTEGER NOT NULL REFERENCES users(id),
  total REAL NOT NULL,
  passed INTEGER NOT NULL,
  pass_mark INTEGER NOT NULL,
  parts TEXT NOT NULL,              -- JSON: [{part, weight, marks}]
  published_at TEXT NOT NULL,
  published_by INTEGER REFERENCES users(id),
  UNIQUE (batch_id, student_id)
);
