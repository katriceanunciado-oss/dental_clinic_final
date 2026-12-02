"""Security services for the existing Python/MySQL Dental Clinic app."""
import os, re, time, json, hmac, hashlib, secrets, smtplib, ssl
from email.message import EmailMessage
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from backend.models import Database

PHT = ZoneInfo('Asia/Manila')
# Fixed project requirements (supersede previously seeded formulas).
USERNAME_MIN=6
USERNAME_MAX=20
PASSWORD_MIN=8
NAME_MAX=50
OTP_TTL=5*60
IDLE_TIMEOUT=15*60
IP_THRESHOLD=10
LOCKS={3:15,6:30,9:60}
SESSIONS={}
CHALLENGES={}
PENDING={}
RESET_REQUESTS={}

def hash_secret(value):
    salt=secrets.token_bytes(16)
    return 'pbkdf2$'+salt.hex()+'$'+hashlib.pbkdf2_hmac('sha256',value.encode(),salt,260000).hex()

def check_secret(value, stored):
    if not stored: return False
    if stored.startswith('pbkdf2$'):
        try:
            _,s,d=stored.split('$'); return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',value.encode(),bytes.fromhex(s),260000).hex(),d)
        except (ValueError,TypeError): return False
    return hmac.compare_digest(str(value),str(stored))  # legacy migration at successful login

def setup():
    db=Database()
    for query in [
      "CREATE TABLE IF NOT EXISTS security_accounts (user_id INT PRIMARY KEY, verified TINYINT NOT NULL DEFAULT 0, failures INT NOT NULL DEFAULT 0, locked_until DATETIME NULL, FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE)",
      "CREATE TABLE IF NOT EXISTS security_otps (id BIGINT AUTO_INCREMENT PRIMARY KEY,user_id INT NOT NULL,purpose VARCHAR(20) NOT NULL,code_hash VARCHAR(200) NOT NULL,expires_at DATETIME NOT NULL,attempts INT NOT NULL DEFAULT 0,used TINYINT NOT NULL DEFAULT 0,created_at DATETIME NOT NULL,INDEX(user_id,purpose))",
      "CREATE TABLE IF NOT EXISTS security_events (id BIGINT AUTO_INCREMENT PRIMARY KEY,event_type VARCHAR(50) NOT NULL,username_typed VARCHAR(150),user_id INT NULL,ip_address VARCHAR(60),user_agent VARCHAR(255),details VARCHAR(500),created_at DATETIME NOT NULL,INDEX(created_at),INDEX(event_type))",
      "CREATE TABLE IF NOT EXISTS security_ip_failures (id BIGINT AUTO_INCREMENT PRIMARY KEY,ip_address VARCHAR(60),created_at DATETIME NOT NULL,INDEX(ip_address,created_at))",
      "CREATE TABLE IF NOT EXISTS security_flags (id BIGINT AUTO_INCREMENT PRIMARY KEY,pattern VARCHAR(50),target VARCHAR(150),severity VARCHAR(10),details VARCHAR(500),flag_date DATE,created_at DATETIME,UNIQUE KEY unique_flag(pattern,target,flag_date))"
    ]: db.execute(query)
    db.execute("CREATE TABLE IF NOT EXISTS security_password_resets (id BIGINT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL, token_hash CHAR(64) NOT NULL, expires_at DATETIME NOT NULL, used TINYINT NOT NULL DEFAULT 0, created_at DATETIME NOT NULL, INDEX(token_hash))")
    db.execute("CREATE TABLE IF NOT EXISTS security_password_history (id BIGINT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL, password_hash VARCHAR(255) NOT NULL, changed_at DATETIME NOT NULL, INDEX(user_id))")
    db.execute('CREATE TABLE IF NOT EXISTS security_questions (user_id INT NOT NULL, question_no TINYINT NOT NULL, question_text VARCHAR(200) NOT NULL, answer_hash VARCHAR(255) NOT NULL, PRIMARY KEY(user_id,question_no), FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)')
    # Existing accounts are trusted as previously registered; new accounts require OTP.
    db.execute('INSERT IGNORE INTO security_accounts(user_id,verified) SELECT id,1 FROM users')

def now(): return datetime.now(PHT).replace(tzinfo=None)

def log(event,ip='',ua='',username='',uid=None,details=''):
    try:
        Database().execute('INSERT INTO security_events(event_type,username_typed,user_id,ip_address,user_agent,details,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s)',(event,str(username)[:150],uid,str(ip)[:60],str(ua)[:255],str(details)[:500],now()))
    except Exception as exc: print('Security log failure:',type(exc).__name__)

def challenge():
    a=secrets.randbelow(9)+1;b=secrets.randbelow(9)+1
    token=secrets.token_urlsafe(32); CHALLENGES[token]=(str(a+b),time.time()+300)
    return {'challenge_id':token,'question':f'{a} + {b} = ?'}

def verify_challenge(data):
    key=data.get('challenge_id',''); entry=CHALLENGES.pop(key,None)
    return bool(entry and entry[1]>time.time() and hmac.compare_digest(str(data.get('captcha','')).strip(),entry[0]))

def send_email(address,subject,body):
    host=os.getenv('SMTP_HOST'); user=os.getenv('SMTP_USER'); password=os.getenv('SMTP_PASSWORD')
    if not all((host,user,password)):
        raise RuntimeError('SMTP_HOST, SMTP_USER and SMTP_PASSWORD must be configured before OTP email can be sent.')
    msg=EmailMessage();msg['From']=os.getenv('SMTP_FROM',user);msg['To']=address;msg['Subject']=subject;msg.set_content(body)
    port=int(os.getenv('SMTP_PORT','465'))
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ssl.create_default_context(),timeout=15) as smtp: smtp.login(user,password);smtp.send_message(msg)
    else:
        with smtplib.SMTP(host,port,timeout=15) as smtp: smtp.starttls(context=ssl.create_default_context());smtp.login(user,password);smtp.send_message(msg)

def issue_otp(user,purpose,ip='',ua=''):
    db=Database(); uid=user['id']; code=f'{secrets.randbelow(1000000):06d}'
    # New OTP invalidates previous codes.
    db.execute('UPDATE security_otps SET used=1 WHERE user_id=%s AND purpose=%s AND used=0',(uid,purpose))
    created=now();expires=created+timedelta(seconds=OTP_TTL)
    db.execute('INSERT INTO security_otps(user_id,purpose,code_hash,expires_at,created_at) VALUES(%s,%s,%s,%s,%s)',(uid,purpose,hash_secret(code),expires,created))
    subjects={'register':'Verify your account','login':'Your log-in code'}
    try:
        send_email(user['email'],'Dental Clinic - '+subjects[purpose],f'Dental Clinic {subjects[purpose]}: {code}\nExpires in 5 minutes.\nIf you did not request this code, ignore this email and consider changing your password.')
    except Exception:
        db.execute('UPDATE security_otps SET used=1 WHERE user_id=%s AND purpose=%s',(uid,purpose))
        raise
    log('OTP_SENT',ip,ua,user['email'],uid,purpose)

def verify_otp(uid,purpose,code,ip='',ua=''):
    db=Database();r=db.fetch_one('SELECT * FROM security_otps WHERE user_id=%s AND purpose=%s AND used=0 ORDER BY id DESC LIMIT 1',(uid,purpose))
    if not r or r['expires_at']<now() or r['attempts']>=3:
        log('OTP_FAILED',ip,ua,uid=uid,details='expired or unavailable');return False
    if not (re.fullmatch(r'\d{6}',str(code)) and check_secret(str(code),r['code_hash'])):
        db.execute('UPDATE security_otps SET attempts=attempts+1,used=IF(attempts+1>=3,1,used) WHERE id=%s',(r['id'],))
        log('OTP_FAILED',ip,ua,uid=uid);return False
    db.execute('UPDATE security_otps SET used=1 WHERE id=%s',(r['id'],))
    return True

def get_account(uid):
    return Database().fetch_one('SELECT * FROM security_accounts WHERE user_id=%s',(uid,))

def record_failure(user,ip,ua,email):
    db=Database();uid=user['id'] if user else None
    log('LOGIN_FAILED',ip,ua,email,uid)
    db.execute('INSERT INTO security_ip_failures(ip_address,created_at) VALUES(%s,%s)',(ip,now()))
    if uid:
        row=get_account(uid); count=int(row['failures'] if row else 0)+1
        duration=LOCKS.get(count,0)
        until=now()+timedelta(seconds=duration) if duration else None
        db.execute('UPDATE security_accounts SET failures=%s,locked_until=COALESCE(%s,locked_until) WHERE user_id=%s',(count,until,uid))
        if duration:
            tier={3:1,6:2,9:3}[count]
            log('LOCKOUT_TIER_'+str(tier),ip,ua,email,uid,f'{duration} seconds')
            try:
                send_email(user['email'],'Dental Clinic - Failed sign-in attempts on your account',f'{count} failed attempts. Time: {now()} PHT. IP: {ip}. Browser: {ua}. If this was not you, reset your password now.')
                log('ALERT_EMAIL_SENT',ip,ua,email,uid)
            except Exception: pass
        return duration
    return 0

def ip_blocked(ip):
    db=Database(); r=db.fetch_one('SELECT COUNT(*) AS n FROM security_ip_failures WHERE ip_address=%s AND created_at>%s',(ip,now()-timedelta(minutes=10)))
    return bool(r and r['n']>=IP_THRESHOLD)

def new_session(user):
    token=secrets.token_urlsafe(40);csrf=secrets.token_urlsafe(32)
    SESSIONS[token]={'uid':user['id'],'role':user['role'],'name':user['full_name'],'csrf':csrf,'last':time.time()}
    return token,csrf

def session(token):
    item=SESSIONS.get(token)
    if not item:return None
    if time.time()-item['last']>IDLE_TIMEOUT:
        SESSIONS.pop(token,None);return None
    item['last']=time.time();return item

def dashboard():
    db=Database();start=now().replace(hour=0,minute=0,second=0,microsecond=0)
    counts=db.fetch_all('SELECT event_type,COUNT(*) AS n FROM security_events WHERE created_at>=%s GROUP BY event_type',(start,))
    events=db.fetch_all('SELECT event_type,username_typed,ip_address,user_agent,details,created_at FROM security_events ORDER BY id DESC LIMIT 50')
    top=db.fetch_all("SELECT ip_address,COUNT(*) AS failures FROM security_events WHERE event_type='LOGIN_FAILED' AND created_at>%s GROUP BY ip_address ORDER BY failures DESC LIMIT 5",(now()-timedelta(hours=24),))
    flags=db.fetch_all('SELECT pattern,target,severity,details,created_at FROM security_flags ORDER BY id DESC LIMIT 30')
    hours=db.fetch_all("SELECT HOUR(created_at) AS hour,COUNT(*) AS failures FROM security_events WHERE event_type='LOGIN_FAILED' AND created_at>%s GROUP BY HOUR(created_at)",(now()-timedelta(hours=24),))
    locked=db.fetch_one('SELECT COUNT(*) AS n FROM security_accounts WHERE locked_until>%s',(now(),))
    return {'counts':{r['event_type']:r['n'] for r in counts},'locked_now':locked['n'],'blocked_ips':len([r for r in top if r['failures']>=IP_THRESHOLD]),'events':events,'top_ips':top,'flags':flags,'hours':hours}


def request_password_reset(email, ip='', ua=''):
    """Issue one-use, short-lived reset link without disclosing account existence."""
    db=Database()
    user=db.fetch_one('SELECT id,email FROM users WHERE email=%s',(email,))
    if not user:return
    key=f'reset:{user["id"]}'
    if time.time()-RESET_REQUESTS.get(key,0)<60:return
    RESET_REQUESTS[key]=time.time()
    token=secrets.token_urlsafe(32)
    digest=hashlib.sha256(token.encode()).hexdigest()
    db.execute('UPDATE security_password_resets SET used=1 WHERE user_id=%s AND used=0',(user['id'],))
    db.execute('INSERT INTO security_password_resets(user_id,token_hash,expires_at,created_at) VALUES(%s,%s,%s,%s)',(user['id'],digest,now()+timedelta(minutes=15),now()))
    try:
        send_email(user['email'],'Dental Clinic - Reset password', 'To reset your password, open this link within 15 minutes:\nhttp://localhost:5000/reset-password.html?token='+token+'\nIf you did not request this, ignore this email.')
    except Exception:
        db.execute('UPDATE security_password_resets SET used=1 WHERE token_hash=%s',(digest,))
        raise
    log('PASSWORD_RESET_REQUESTED',ip,ua,user['email'],user['id'])


def reset_password(token, new_password, ip='', ua=''):
    if len(new_password)<PASSWORD_MIN or len(new_password)>64:return False
    digest=hashlib.sha256(token.encode()).hexdigest()
    db=Database()
    row=db.fetch_one('SELECT * FROM security_password_resets WHERE token_hash=%s AND used=0',(digest,))
    if not row or row['expires_at']<now():return False
    old=db.fetch_one('SELECT password FROM users WHERE id=%s',(row['user_id'],))
    history=db.fetch_all('SELECT password_hash FROM security_password_history WHERE user_id=%s ORDER BY id DESC LIMIT 5',(row['user_id'],))
    if (old and check_secret(new_password,old['password'])) or any(check_secret(new_password,h['password_hash']) for h in history):return False
    if old:db.execute('INSERT INTO security_password_history(user_id,password_hash,changed_at) VALUES(%s,%s,%s)',(row['user_id'],old['password'],now()))
    db.execute('UPDATE users SET password=%s WHERE id=%s',(hash_secret(new_password),row['user_id']))
    db.execute('UPDATE security_password_resets SET used=1 WHERE user_id=%s',(row['user_id'],))
    for k,v in list(SESSIONS.items()):
        if v['uid']==row['user_id']:SESSIONS.pop(k,None)
    log('PASSWORD_RESET_SUCCESS',ip,ua,uid=row['user_id'])
    return True


QUESTION_BANK = [
    'What was the name of your first school?',
    'What is the name of a childhood friend?',
    'What was the name of your first pet?',
    'What is the name of the street where you grew up?',
    'What was your favorite childhood game?',
    'What is the name of your favorite childhood teacher?'
]

def save_questions(uid, entries):
    if not isinstance(entries,list) or len(entries)!=3:return False
    ids=[x.get('question') for x in entries if isinstance(x,dict)]
    if len(set(ids))!=3 or any(not isinstance(i,int) or i<0 or i>=len(QUESTION_BANK) for i in ids):return False
    if any(not re.fullmatch(r'[A-Za-z ]{2,50}',str(x.get('answer','')).strip()) or '  ' in str(x.get('answer','')) for x in entries):return False
    db=Database()
    for n,item in enumerate(entries,1):
        db.execute('INSERT INTO security_questions(user_id,question_no,question_text,answer_hash) VALUES(%s,%s,%s,%s) ON DUPLICATE KEY UPDATE question_text=VALUES(question_text),answer_hash=VALUES(answer_hash)',(uid,n,QUESTION_BANK[item['question']],hash_secret(str(item['answer']).strip().casefold())))
    return True

def question_prompts(token):
    digest=hashlib.sha256(str(token).encode()).hexdigest()
    db=Database(); row=db.fetch_one('SELECT user_id FROM security_password_resets WHERE token_hash=%s AND used=0 AND expires_at>%s',(digest,now()))
    if not row:return []
    return [r['question_text'] for r in db.fetch_all('SELECT question_text FROM security_questions WHERE user_id=%s ORDER BY question_no',(row['user_id'],))]

def check_reset_questions(token,answers):
    digest=hashlib.sha256(str(token).encode()).hexdigest()
    db=Database();row=db.fetch_one('SELECT user_id FROM security_password_resets WHERE token_hash=%s AND used=0 AND expires_at>%s',(digest,now()))
    if not row or not isinstance(answers,list):return False
    qs=db.fetch_all('SELECT answer_hash FROM security_questions WHERE user_id=%s ORDER BY question_no',(row['user_id'],))
    # Older accounts without configured questions may use their email reset link.
    if not qs:return False
    return len(qs)==3 and len(answers)==3 and all(check_secret(str(a).strip().casefold(),q['answer_hash']) for a,q in zip(answers,qs))

def change_password(uid,old_password,new_password):
    db=Database();user=db.fetch_one('SELECT password FROM users WHERE id=%s',(uid,))
    if not user or not check_secret(old_password,user['password']) or len(new_password)<PASSWORD_MIN or len(new_password)>64:return False
    history=db.fetch_all('SELECT password_hash FROM security_password_history WHERE user_id=%s ORDER BY id DESC LIMIT 5',(uid,))
    if check_secret(new_password,user['password']) or any(check_secret(new_password,r['password_hash']) for r in history):return False
    db.execute('INSERT INTO security_password_history(user_id,password_hash,changed_at) VALUES(%s,%s,%s)',(uid,user['password'],now()))
    db.execute('UPDATE users SET password=%s WHERE id=%s',(hash_secret(new_password),uid))
    for key,v in list(SESSIONS.items()):
        if v['uid']==uid:SESSIONS.pop(key,None)
    log('PASSWORD_CHANGED',uid=uid)
    return True
