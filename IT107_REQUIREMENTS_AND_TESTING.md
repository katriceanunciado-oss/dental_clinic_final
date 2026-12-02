# IT 107 — Dental Clinic Project: Requirements and testing

This project was extended from the user's supplied Python/MySQL Dental Clinic ZIP. The screenshot provided is only a table of contents; the detailed handout was not supplied. Therefore this is a best-effort implementation, **not a certification of rubric compliance or successful end-to-end testing**.

## Handout sections
1. AI honesty: document AI assistance in the submission; verify and understand all code.
2. System Proposal and Checkpoint 1 remain unchanged. Seed-table documentation is no longer required; fixed values below supersede seeded formulas.
3. Header/footer: review each page for the exact prescribed layout.
4. Registration: original name, DOB, phone, email and password plus privacy consent and three security questions. Check against detailed required fields.
5. Three security questions: newly implemented for new registrations. Password reset requires the answers when questions are configured. Existing users can reset via their emailed link until they configure questions.
6. Email OTP: existing email verification and login OTP (SMTP required).
7. CAPTCHA: existing server-side arithmetic CAPTCHA. **Not compliant if the handout requires reCAPTCHA v2 or distorted image.**
8. Login: existing OTP, tiered lockouts and forgot-password link.
9. Security alert emails: existing failed-login alerts (SMTP required).
10–11. Forgot/change password: emailed one-use reset link; reset checks questions for newly registered users; added authenticated change-password page with current password and password history.
12. Thirteen defenses: full list not visible; verify against the complete handout. Existing code includes password hashing, CSRF checks, role checks, session timeout, lockout and security headers, but requires auditing.
13. Monitoring dashboard: existing admin dashboard; verify handout-required charts/filters.
14. Monitoring script: `scripts/monitor_security.py`.
15. Project structure: Python backend, static frontend, schema and scripts.
16. Schedule/submission: student must follow handout deadlines and submission rules.
17. Live demo: not run in this environment (MySQL/SMTP unavailable).
18. Self-test: use the manual tests below.
19. Rubric: detailed rubric not provided.
A–C. Appendices: proposal/threat model/journal templates must follow the detailed handout.

## Windows setup
1. Make a backup of the existing `dental_clinic_db` database. Import `schema.sql` if setting up a new database.
2. Install `python -m pip install mysql-connector-python`.
3. Configure environment variables `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` as appropriate for your MySQL setup. Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` using an **app password** or authorized SMTP credential, not your normal email password.
4. From the project folder run `python app.py` and open `http://localhost:5000`.
5. New security tables are created by `security.setup()`; new registrations must supply three distinct security questions.
6. Security questions are stored as salted hashes, not readable answers. Do not store passwords or SMTP credentials in Git.

## Manual verification
- Register new client with three distinct questions and privacy consent; receive OTP by email; confirm OTP.
- Reject duplicate security questions and weak answers.
- Log in with password + emailed OTP; check role-specific dashboards.
- Use Forgot Password link, answer three questions and reset password. Check wrong answers are rejected.
- Log in, visit Change Password from profile, supply old password, and verify re-login required.
- Test wrong passwords for lockouts, email alerts, IP limits and monitoring events.
- Test admin, dentist, client authorization boundaries; verify clients cannot open admin API endpoints and admins cannot book appointments.
- Test session timeout, CSRF protection and logout; run `python scripts/monitor_security.py`.
- Test all appointment booking and other original clinic workflows after the upgrade.

## Known issues / limitations
- The detailed handout, exact thirteen defenses, CAPTCHA format, required registration fields, header/footer design, monitoring filters and submission requirements have not been supplied.
- In-memory sessions and OTP pending state are lost on server restart; production needs persistent storage, HTTPS and a full security audit.
- Existing accounts created before this upgrade have no security questions; password reset currently allows their emailed one-time link without questions.
- SMTP credentials are mandatory for OTP; the project was syntax-checked, but MySQL/SMTP/browser integration tests were not executed.

## Fixed requirements (November 17, 2026)
- Username: 6–20 characters (the current system authenticates by email and has no username field; implementing a username requires a database/UI migration).
- Password minimum: 8 characters. Each name field maximum: 50 characters (registration full name enforced; other name-entry paths require separate review).
- Forgot Password prompt appears after 2 failed logins for a known account.
- Account lockout: 3 failures = 15 seconds; 6 = 30 seconds; 9 = 60 seconds.
- OTP expiry: 5 minutes. Idle session timeout: 15 minutes.
- IP block: 10 failed login attempts from the same IP across accounts within 10 minutes.
- Registration requires choosing 3 different questions from the currently implemented six-question bank. Confirm that these match the full handout's section 5 before submission.
- No seed table is required in documentation. System Proposal and Checkpoint 1 are not altered.
- The application has not been end-to-end tested against a live MySQL server and SMTP service here.
