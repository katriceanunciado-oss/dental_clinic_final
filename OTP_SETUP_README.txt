DENTAL CLINIC - REGISTRATION OTP FIX / SETUP

1. Start MySQL in XAMPP.
2. Double-click START_WITH_GMAIL_OTP.bat in this project folder.
3. Enter the Gmail address that SENDS the OTP (it may differ from the registering client's email).
4. Enter a NEW 16-character Google App Password when prompted. Input is hidden.
5. Wait for [SMTP OK], then leave the terminal open.
6. Visit http://localhost:5000/register.html in Chrome.
7. Register using a real inbox you can access. Check Inbox and Spam for the OTP.
8. If the account was previously saved but not verified, register again with the SAME email and original password to resume verification, or use Resend OTP if your verification session is still active.

IMPORTANT: A previously shared App Password is compromised. Revoke it in Google Account settings and generate a new one. Do NOT put it in code or send it to anyone.

If [SMTP ERROR] appears, the Gmail provider rejected the credentials or network access failed. School-managed accounts may disable App Passwords. Use a personal Gmail as sender if permitted.

No database reset is required. The launcher does not save the password to a file.

TEST STATUS: Python syntax can be checked offline, but live email delivery must be verified with your own Gmail credentials and running MySQL.
