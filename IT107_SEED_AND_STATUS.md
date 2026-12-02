# IT 107 — Dental Clinic seed and implementation status

Student number: 241-01140. D1=4, D2=0.

| Setting | Value |
|---|---|
| Username min/max | 7 / 16 |
| Password min/max | 8 / 64 |
| Name maximum | 20 |
| Show Forgot Password after failures | 2 |
| Lockout tiers (3,6,9 failures) | 19 / 38 / 76 seconds |
| OTP expiry | 3 minutes |
| Idle timeout | 9 minutes |
| IP threshold (10 minutes) | 8 |
| Required security questions | Q1, Q4, Q6 |

## Important limitations (not ready to submit as fully compliant)

The source is Python + JavaScript + HTML + CSS + MySQL, whereas handout page 2 requires PHP + JavaScript + HTML + CSS + MySQL. This package retains the original language at the user's request. It does not implement all handout requirements.

In particular, registration does not yet implement the handout's ID-number primary key, split names, six address fields, 18+ age rule, and four proposal-specific fields. The current CAPTCHA is arithmetic rather than reCAPTCHA v2/image CAPTCHA. The current password reset is email-link plus questions, not question -> reset OTP -> password. The question bank is not the mandated eight-question bank. The three seeded questions are not yet enforced. The dashboard and monitor have partial coverage. Sessions and challenges are in memory and are lost on restart. CSRF is incomplete for public POST forms. The required AES-256 sensitive-field encryption is not implemented. No end-to-end MySQL/SMTP/browser tests have been run.

## Setup

1. Install XAMPP or MySQL and start the MySQL service. Import `schema.sql` into `dental_clinic_db`.
2. In the project folder run `python -m pip install -r requirements.txt`.
3. Configure SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM as environment variables (use an app password, never your normal account password).
4. Run `python app.py` and open `http://localhost:5000`.
5. To scan logs run `python scripts/monitor_security.py`.

Never commit real passwords or credentials. Change any seeded admin credentials before testing.
