# IT107 handout screenshot review — November 19, 2026

The supplied screenshot lists sections 1–14 but **does not contain the full instructions**. This release is a targeted fix, not a claim of full compliance.

## Confirmed from code
- Registration: name, date of birth, contact number, email, password, consent, three security questions.
- Registration and login email OTP, five-minute OTP expiration, resend endpoint.
- Login lockout, forgot-password, change-password, security events, admin dashboard, monitoring script.
- Server-side arithmetic CAPTCHA on registration and login.
- **Updated here:** server-side arithmetic CAPTCHA on forgot-password form (third form), with refresh and error feedback.
- Registration OTP success redirects to login page; login OTP success redirects to role dashboard.

## Not confirmed / requires full handout
- Exact registration core fields and additional system fields; username 6–20 is not implemented (login uses email).
- Whether arithmetic CAPTCHA is acceptable; full handout may require a specific CAPTCHA type.
- Exact 13 required protections, header/footer requirements, monitoring dashboard specifics, academic honesty and submission sections.
- No live MySQL, browser or SMTP integration tests were possible here.

## Run
1. Back up existing database and project first.
2. Unzip and open PowerShell inside `dental_clinic_final`.
3. Start XAMPP MySQL and configure DB/SMTP environment variables as before.
4. Run `python app.py`; open `http://localhost:5000`.
5. Test registration → email OTP → login → login OTP, and Forgot Password CAPTCHA.

Never include real SMTP passwords in screenshots or ZIP files. Rotate any app password that was shared publicly.
