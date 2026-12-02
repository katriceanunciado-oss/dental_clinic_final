# Dental Clinic Python security upgrade (seed D1=4, D2=0)

## Added in this ZIP
- Six-digit, 3-minute registration and login OTP; secure random generation, salted PBKDF2 hashing, single use and 3 failed-attempt limit.
- Server-checked arithmetic CAPTCHA on login and registration.
- Progressive lockout at 3/6/9 failures for 19/38/76 seconds, and IP threshold 8 failures per 10 minutes.
- New-account email verification and privacy consent checkbox.
- Server-side cookie sessions with 9-minute idle timeout; HttpOnly/SameSite cookies, CSRF token checks for authenticated API changes, admin-only dashboard access, security headers, event logs.
- Monitoring dashboard and Python CLI script.
- Legacy plaintext passwords are rehashed after the account's first successful password check.

## Setup (Windows PowerShell)
1. BACK UP the existing MySQL database before starting. Existing tables are retained.
2. Install dependency: `python -m pip install mysql-connector-python`
3. Set database and SMTP environment variables in the same PowerShell session:
   `$env:DB_PASSWORD="your-mysql-password"`
   `$env:SMTP_HOST="smtp.gmail.com"`
   `$env:SMTP_PORT="465"`
   `$env:SMTP_USER="your-email@gmail.com"`
   `$env:SMTP_FROM="your-email@gmail.com"`
   `$env:SMTP_PASSWORD="your-gmail-app-password"`
4. Run `python app.py` from the project folder. It creates security tables automatically.
5. Open http://localhost:5000. Register and enter the email OTP. Login and enter a new OTP.
6. Admin: http://localhost:5000/admin-security.html. Monitoring: `python scripts/monitor_security.py`.

## Known limitations: not a complete IT 107 implementation
- CAPTCHA is an arithmetic challenge, not one of the two CAPTCHA formats explicitly permitted by the handout (reCAPTCHA v2 or distorted-image CAPTCHA).
- No resend OTP/cooldown; no forgot-password/security-question flow or password-history table.
- Registration keeps original six fields rather than the handout's expanded required fields and seed-specific questions.
- Security log dashboard is read-only, but lacks date/event/IP filtering and bar chart.
- Existing endpoints and templates require additional authorization and CSRF testing; some legacy frontend pages may still trust browser-supplied IDs or be impacted by session changes.
- SMTP errors are returned without exposing secrets; however, a registration with failed email delivery remains pending and needs admin intervention.
- The app uses an in-memory session store; restarting the server logs users out. Production deployment needs persistent session storage, HTTPS, rate limiting and privacy review.
- This is a development/test upgrade; do not use with real patient records until fully audited.

## Security notes
Never commit SMTP passwords or real patient data to Git. Database password previously hardcoded in models.py has been removed. Use test accounts. Existing user passwords may have been stored in plaintext before this upgrade; reset compromised passwords.
