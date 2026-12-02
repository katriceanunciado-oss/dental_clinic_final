"""Check Gmail SMTP authentication without sending a real OTP."""
import os, smtplib, ssl, sys
host=os.getenv('SMTP_HOST','smtp.gmail.com')
port=int(os.getenv('SMTP_PORT','587'))
user=os.getenv('SMTP_USER','').strip()
password=os.getenv('SMTP_PASSWORD','').replace(' ','').strip()
if not user or not password:
    sys.exit('[SMTP ERROR] Missing SMTP_USER or SMTP_PASSWORD. Run START_WITH_GMAIL_OTP.bat first.')
try:
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ssl.create_default_context(),timeout=20) as smtp:
            smtp.login(user,password)
    else:
        with smtplib.SMTP(host,port,timeout=20) as smtp:
            smtp.ehlo();smtp.starttls(context=ssl.create_default_context());smtp.ehlo();smtp.login(user,password)
    print('[SMTP OK] Gmail accepted your credentials. Registration OTP delivery is configured.')
except smtplib.SMTPAuthenticationError:
    sys.exit('[SMTP ERROR] Gmail rejected the login. Use a Google 16-character App Password (not your normal Gmail password). School accounts may prohibit App Passwords.')
except Exception as exc:
    sys.exit(f'[SMTP ERROR] {type(exc).__name__}: {exc}')
