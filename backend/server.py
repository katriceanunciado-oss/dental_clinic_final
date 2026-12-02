import json
import os
import mimetypes
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from backend.models import Database, User, Dentist, Appointment, Notification, Service, Stats, FollowUp
from backend.ai_followup import generate_followup
from backend import security
from http.cookies import SimpleCookie
import time



class RequestHandler(BaseHTTPRequestHandler):
    def _set_headers(self, status=200, content_type='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-CSRF-Token')
        self.end_headers()

    def reply(self,status,payload,cookie=None):
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers()
        self.wfile.write(json.dumps(payload,default=str).encode())

    def auth(self):
        c=SimpleCookie()
        try:c.load(self.headers.get('Cookie',''))
        except Exception:return None
        token=c.get('dental_session')
        return security.session(token.value) if token else None

    def pending(self):
        c=SimpleCookie()
        try:c.load(self.headers.get('Cookie',''))
        except Exception:return None
        token=c.get('dental_pending')
        if not token:return None
        v=security.PENDING.get(token.value)
        if not v or v['expires']<time.time():return None
        return v

    def context(self):
        return self.client_address[0],self.headers.get('User-Agent','')

    def do_OPTIONS(self):
        self._set_headers()

    def serve_static(self, file_path):
        # Frontend lives one level up from the backend folder.
        base_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'frontend')
        if file_path == '' or file_path == '/':
            file_path = 'index.html'
        if file_path.startswith('/'):
            file_path = file_path[1:]
        if file_path.endswith('.html') and file_path not in ('index.html','register.html','verify-otp.html','forgot-password.html','reset-password.html'):
            auth=self.auth()
            if not auth or (file_path.startswith('admin-') and auth['role']!='admin') or (file_path.startswith('dentist-') and auth['role']!='dentist'):
                self.send_response(302);self.send_header('Location','/index.html');self.end_headers();return
        full_path = os.path.join(base_dir, file_path)
        if os.path.commonpath([os.path.abspath(full_path),os.path.abspath(base_dir)]) != os.path.abspath(base_dir):
            self._set_headers(403)
            self.wfile.write(b"Forbidden")
            return
        if os.path.exists(full_path) and os.path.isfile(full_path):
            content_type, _ = mimetypes.guess_type(full_path)
            if not content_type:
                content_type = 'application/octet-stream'
            self._set_headers(200, content_type)
            with open(full_path, 'rb') as f:
                self.wfile.write(f.read())
        else:
            self._set_headers(404)
            self.wfile.write(b"File Not Found")

    def do_GET(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        query = parse_qs(parsed_path.query)
        user_id = query.get('user_id', [None])[0]

        if path == '/api/security/captcha':
            self.reply(200,security.challenge());return
        if path == '/api/security/reset-questions':
            self.reply(200,{'questions':security.question_prompts(query.get('token',[''])[0])});return
        if path == '/api/security/session':
            auth=self.auth()
            if not auth:self.reply(401,{'error':'Login required'});return
            self.reply(200,{'user_id':auth['uid'],'role':auth['role'],'name':auth['name'],'csrf':auth['csrf']});return
        if path == '/api/security/dashboard':
            auth=self.auth();ip,ua=self.context()
            if not auth or auth['role']!='admin':
                security.log('ADMIN_ACCESS_DENIED',ip,ua);self.reply(403,{'error':'Access denied'});return
            security.log('ADMIN_VIEWED_DASHBOARD',ip,ua,uid=auth['uid'])
            self.reply(200,security.dashboard());return
        public=('/api/dentists','/api/services')
        if path.startswith('/api/') and path not in public and not path.startswith('/api/dentists/'):
            auth=self.auth()
            if not auth:self.reply(401,{'error':'Login required'});return
            if path.startswith('/api/admin/') and auth['role']!='admin':
                security.log('ADMIN_ACCESS_DENIED',*self.context(),uid=auth['uid']);self.reply(403,{'error':'Access denied'});return
            if path.startswith('/api/dentist/') and auth['role']!='dentist':self.reply(403,{'error':'Access denied'});return
            user_id=str(auth['uid'])
        if path == '/api/dentists':
            self._set_headers()
            self.wfile.write(json.dumps(Dentist.get_all(), default=str).encode())

        elif path.startswith('/api/dentists/') and path.endswith('/availability'):
            dentist_id = path.split('/')[-2]
            self._set_headers()
            self.wfile.write(json.dumps(Dentist.get_availability(dentist_id), default=str).encode())

        elif path.startswith('/api/dentists/') and '/booked-slots/' in path:
            parts = path.split('/')
            dentist_id = parts[3]
            date = parts[5]
            self._set_headers()
            self.wfile.write(json.dumps(Appointment.get_booked_slots(dentist_id, date), default=str).encode())

        elif path.startswith('/api/dentists/') and '/booked-dates' in path:
            dentist_id = path.split('/')[3]
            self._set_headers()
            self.wfile.write(json.dumps(Appointment.get_all_booked_dates(dentist_id), default=str).encode())

        elif path == '/api/services':
            self._set_headers()
            self.wfile.write(json.dumps(Service.get_all(), default=str).encode())

        elif path == '/api/my-appointments' and user_id:
            self._set_headers()
            self.wfile.write(json.dumps(Appointment.get_client_appointments(user_id), default=str).encode())

        elif path == '/api/admin/clients':
            self._set_headers()
            self.wfile.write(json.dumps(User.get_all_clients(), default=str).encode())

        elif path == '/api/admin/archived':
            self._set_headers()
            self.wfile.write(json.dumps(User.get_archived_users(), default=str).encode())

        elif path == '/api/admin/appointments':
            self._set_headers()
            self.wfile.write(json.dumps(Appointment.get_all_appointments(), default=str).encode())

        elif path == '/api/admin/stats':
            self._set_headers()
            self.wfile.write(json.dumps(Stats.admin_counts(), default=str).encode())

        elif path == '/api/admin/client-history':
            self._set_headers()
            self.wfile.write(json.dumps(User.get_all_client_history(), default=str).encode())

        elif path.startswith('/api/admin/client-history/'):
            client_id = path.split('/')[-1]
            self._set_headers()
            self.wfile.write(json.dumps(User.get_client_history(client_id), default=str).encode())

        elif path == '/api/profile' and user_id:
            self._set_headers()
            self.wfile.write(json.dumps(User.get_by_id(user_id), default=str).encode())

        elif path == '/api/notifications' and user_id:
            self._set_headers()
            self.wfile.write(json.dumps(Notification.get_user_notifications(user_id), default=str).encode())

        elif path == '/api/dentist/info' and user_id:
            dentist = Dentist.get_by_user_id(user_id)
            self._set_headers()
            self.wfile.write(json.dumps(dentist, default=str).encode())

        elif path == '/api/dentist/appointments' and user_id:
            dentist = Dentist.get_by_user_id(user_id)
            if dentist:
                self._set_headers()
                self.wfile.write(json.dumps(Dentist.get_dentist_appointments(dentist['id']), default=str).encode())
            else:
                self._set_headers(404)

        elif path == '/api/dentist/availability' and user_id:
            dentist = Dentist.get_by_user_id(user_id)
            if dentist:
                self._set_headers()
                self.wfile.write(json.dumps(Dentist.get_availability(dentist['id']), default=str).encode())
            else:
                self._set_headers(404)

        elif path == '/api/dentist/history' and user_id:
            dentist = Dentist.get_by_user_id(user_id)
            if dentist:
                self._set_headers()
                self.wfile.write(json.dumps(Dentist.get_appointment_history(dentist['id']), default=str).encode())
            else:
                self._set_headers(404)

        elif path == '/api/dentist/clients' and user_id:
            dentist = Dentist.get_by_user_id(user_id)
            if dentist:
                self._set_headers()
                self.wfile.write(json.dumps(Dentist.get_clients(dentist['id']), default=str).encode())
            else:
                self._set_headers(404)

        elif path.startswith('/api/dentist/client-history/') and user_id:
            dentist = Dentist.get_by_user_id(user_id)
            if dentist:
                client_id = path.split('/')[-1]
                self._set_headers()
                self.wfile.write(json.dumps(Dentist.get_client_history(dentist['id'], client_id), default=str).encode())
            else:
                self._set_headers(404)

        elif path.startswith('/api/dentist/followup/') and user_id:
            appointment_id = path.split('/')[-1]
            existing = FollowUp.get_by_appointment(appointment_id)
            self._set_headers()
            self.wfile.write(json.dumps(existing, default=str).encode())

        elif path == '/api/client/followups' and user_id:
            self._set_headers()
            self.wfile.write(json.dumps(FollowUp.get_client_followups(user_id), default=str).encode())

        else:
            self.serve_static(path)

    def do_POST(self):
        try:
            content_length = int(self.headers.get('Content-Length', '0'))
            if content_length < 0 or content_length > 65536:
                self.reply(413, {'error':'Request too large.'}); return
            post_data = json.loads(self.rfile.read(content_length).decode('utf-8'))
            if not isinstance(post_data, dict): raise ValueError('Expected object')
        except (ValueError, UnicodeDecodeError):
            self.reply(400, {'error':'Malformed request.'}); return
        path = urlparse(self.path).path

        ip,ua=self.context()
        if path in ('/api/register','/api/login'):
            if not security.verify_challenge(post_data):
                security.log('CAPTCHA_FAILED',ip,ua,post_data.get('email',''))
                self.reply(400,{'error':'Incorrect CAPTCHA. Please try a new challenge.'});return
        if path == '/api/security/forgot-password':
            email=str(post_data.get('email','')).strip()[:150]
            try:security.request_password_reset(email,ip,ua)
            except Exception as exc:print('[security] Password reset email failed:',type(exc).__name__)
            self.reply(200,{'message':'If the email is registered, a reset link will be sent. Check your inbox and spam folder.'});return
        if path == '/api/security/change-password':
            auth=self.auth()
            if not auth or self.headers.get('X-CSRF-Token')!=auth['csrf']:
                self.reply(403,{'error':'Unauthorized'});return
            ok=security.change_password(auth['uid'],str(post_data.get('old_password','')),str(post_data.get('password','')))
            self.reply(200 if ok else 400,{'message':'Password changed. Please log in again.'} if ok else {'error':'Incorrect current password or new password was recently used.'});return
        if path == '/api/security/reset-password':
            token=str(post_data.get('token',''))
            password=str(post_data.get('password',''))
            if not security.check_reset_questions(token,post_data.get('answers',[])) or not security.reset_password(token,password,ip,ua):
                self.reply(400,{'error':'Invalid or expired reset link, weak password, or recently used password.'});return
            self.reply(200,{'message':'Password updated. You may now log in.'});return
        if path == '/api/security/resend-otp':
            pending=self.pending()
            if not pending:self.reply(401,{'error':'Verification session expired. Please start again.'});return
            if time.time()-pending.get('last_sent',0)<60:
                self.reply(429,{'error':'Please wait 60 seconds before requesting another code.'});return
            if pending.get('resends',0)>=3:self.reply(429,{'error':'Resend limit reached. Please start again.'});return
            user=Database().fetch_one('SELECT id,full_name,email,role FROM users WHERE id=%s',(pending['uid'],))
            if not user:self.reply(400,{'error':'Account unavailable.'});return
            try:security.issue_otp(user,pending['purpose'],ip,ua)
            except Exception:self.reply(503,{'error':'Email could not be sent. Check SMTP configuration.'});return
            pending['last_sent']=time.time();pending['resends']=pending.get('resends',0)+1
            self.reply(200,{'message':'A new code has been emailed.'});return
        if path == '/api/security/verify':
            pending=self.pending()
            if not pending or not security.verify_otp(pending['uid'],pending['purpose'],post_data.get('otp',''),ip,ua):
                self.reply(400,{'error':'Invalid or expired OTP.'});return
            db=Database();user=db.fetch_one('SELECT id,full_name,email,role FROM users WHERE id=%s',(pending['uid'],))
            if pending['purpose']=='register':
                db.execute('UPDATE security_accounts SET verified=1 WHERE user_id=%s',(user['id'],))
                security.log('ACCOUNT_VERIFIED',ip,ua,user['email'],user['id'])
                self.reply(200,{'message':'Account verified. Please log in.'},'dental_pending=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0');return
            token,csrf=security.new_session(user)
            db.execute('UPDATE security_accounts SET failures=0,locked_until=NULL WHERE user_id=%s',(user['id'],))
            security.log('LOGIN_SUCCESS',ip,ua,user['email'],user['id'])
            self.reply(200,{'user_id':user['id'],'role':user['role'],'name':user['full_name'],'csrf':csrf},f'dental_session={token}; Path=/; HttpOnly; SameSite=Lax');return
        if path == '/api/security/logout':
            cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''))
            t=cookie.get('dental_session')
            if t:security.SESSIONS.pop(t.value,None)
            self.reply(200,{'message':'Logged out'},'dental_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0');return
        if path.startswith('/api/') and path not in ('/api/register','/api/login','/api/security/forgot-password','/api/security/reset-password','/api/security/resend-otp'):
            auth=self.auth()
            if not auth:self.reply(401,{'error':'Login required'});return
            if post_data.get('user_id') is not None:post_data['user_id']=auth['uid']
            if path.startswith('/api/admin/') and auth['role']!='admin':self.reply(403,{'error':'Access denied'});return
            if path.startswith('/api/dentist/') and auth['role']!='dentist':self.reply(403,{'error':'Access denied'});return
            if self.headers.get('X-CSRF-Token')!=auth['csrf']:
                security.log('CSRF_REJECTED',ip,ua,uid=auth['uid']);self.reply(403,{'error':'Invalid security token'});return
        if path == '/api/register':
            email = str(post_data.get('email', '')).strip().lower()
            password = str(post_data.get('password', ''))
            if not post_data.get('privacy_consent') or len(password) < security.PASSWORD_MIN or not email:
                self.reply(400, {'error': 'Privacy consent, email and a password of at least 8 characters are required.'}); return
            if not (1 <= len(str(post_data.get('full_name','')).strip()) <= security.NAME_MAX):
                self.reply(400, {'error': 'Full name must be 1 to 50 characters.'}); return
            questions=post_data.get('security_questions',[])
            if not isinstance(questions,list) or len(questions)!=3:
                self.reply(400,{'error':'Choose and answer three security questions.'});return
            db = Database()
            existing = db.fetch_one('SELECT id,full_name,email,role,password FROM users WHERE email=%s', (email,))
            if existing:
                account = security.get_account(existing['id'])
                if not account or account['verified']:
                    self.reply(409, {'error': 'This email is already registered. Please log in or use Forgot Password.'}); return
                # Only the person who knows the existing password can resume verification.
                if not security.check_secret(password, existing['password']):
                    self.reply(409, {'error': 'This email already has an unverified account. Use its original password or Forgot Password.'}); return
                user = existing
            else:
                post_data['email'] = email
                if not User.register(post_data):
                    self.reply(400, {'error': 'Registration could not be completed. Check the server terminal for the database error.'}); return
                user = db.fetch_one('SELECT id,full_name,email,role FROM users WHERE email=%s', (email,))
                db.execute('INSERT INTO security_accounts(user_id,verified) VALUES(%s,0) ON DUPLICATE KEY UPDATE verified=0', (user['id'],))
                security.log('REGISTERED', ip, ua, user['email'], user['id'])
            if not security.save_questions(user['id'],questions):
                self.reply(400,{'error':'Select three different questions and provide answers of at least 3 characters.'});return
            token = __import__('secrets').token_urlsafe(32)
            security.PENDING[token] = {'uid': user['id'], 'purpose': 'register', 'expires': time.time()+600, 'last_sent': 0, 'resends': 0}
            cookie = f'dental_pending={token}; Path=/; HttpOnly; SameSite=Lax'
            try:
                security.issue_otp(user, 'register', ip, ua)
                security.PENDING[token]['last_sent'] = time.time()
                self.reply(201, {'otp_required': True, 'email_sent': True}, cookie)
            except Exception as exc:
                print('[SMTP] Registration OTP delivery failed:', type(exc).__name__, str(exc))
                # Preserve verification session so the user can retry without re-registering.
                self.reply(202, {'otp_required': True, 'email_sent': False,
                                 'message': 'Account saved, but OTP email was not sent. Configure SMTP, restart the server, then register again with the same email and password to resend.'}, cookie)
            return
        elif path == '/api/login':
            email=str(post_data.get('email','')).strip().lower();password=str(post_data.get('password',''))
            if security.ip_blocked(ip):
                security.log('IP_BLOCKED',ip,ua,email)
                self.reply(429,{'error':'Too many requests. Try again in 10 minutes.'});return
            # Enforce account lockout before checking credentials, including correct passwords.
            known=Database().fetch_one('SELECT id,email FROM users WHERE email=%s',(email,))
            if known:
                locked=security.get_account(known['id'])
                if locked and locked['locked_until'] and locked['locked_until']>security.now():
                    remaining=int((locked['locked_until']-security.now()).total_seconds())+1
                    self.reply(423,{'error':'Account temporarily locked.','remaining_seconds':remaining});return
            user=User.login(email,password)
            if not user:
                row=Database().fetch_one('SELECT id,email FROM users WHERE email=%s',(email,))
                security.record_failure(row,ip,ua,email)
                failed_account = security.get_account(row['id']) if row else None
                failures = failed_account['failures'] if failed_account else 0
                if failed_account and failed_account['locked_until'] and failed_account['locked_until'] > security.now():
                    remaining = int((failed_account['locked_until'] - security.now()).total_seconds()) + 1
                    self.reply(423, {'error':'Account temporarily locked.', 'remaining_seconds':remaining,
                                     'failed_attempts':failures, 'show_forgot_password':True});return
                self.reply(401,{'error':'Invalid username or password.','failed_attempts':failures,'show_forgot_password':failures>=2});return
            account=security.get_account(user['id'])
            if account and account['locked_until'] and account['locked_until']>security.now():
                remaining=int((account['locked_until']-security.now()).total_seconds())+1
                self.reply(423,{'error':'Account temporarily locked.','remaining_seconds':remaining});return
            if not account or not account['verified']:
                self.reply(403,{'error':'Verify your registration email before logging in.'});return
            try:security.issue_otp(user,'login',ip,ua)
            except Exception:
                self.reply(503,{'error':'OTP email could not be sent. Check SMTP configuration.'});return
            token=__import__('secrets').token_urlsafe(32)
            security.PENDING[token]={'uid':user['id'],'purpose':'login','expires':time.time()+600,'last_sent':time.time(),'resends':0}
            self.reply(200,{'otp_required':True},f'dental_pending={token}; Path=/; HttpOnly; SameSite=Lax');return

        elif path == '/api/appointments/book':
            if auth['role']!='client':self.reply(403,{'error':'Only clients can book appointments.'});return
            user_id = post_data.get('user_id')
            result = Appointment.book(user_id, post_data)
            if 'error' in result:
                self._set_headers(409)
                self.wfile.write(json.dumps(result).encode())
            else:
                self._set_headers(201)
                self.wfile.write(json.dumps(result).encode())

        elif path == '/api/admin/dentists':
            try:
                Dentist.add(post_data)
                self._set_headers(201)
                self.wfile.write(json.dumps({"message": "Dentist created"}).encode())
            except Exception as e:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": str(e)}).encode())

        elif path == '/api/admin/services':
            try:
                Service.add(post_data)
                self._set_headers(201)
                self.wfile.write(json.dumps({"message": "Service created"}).encode())
            except Exception as e:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": str(e)}).encode())

        elif path.startswith('/api/admin/dentists/') and path.endswith('/availability'):
            dentist_id = path.split('/')[-2]
            Dentist.add_availability(dentist_id, post_data)
            self._set_headers(201)
            self.wfile.write(json.dumps({"message": "Availability added"}).encode())

        elif path == '/api/dentist/availability':
            user_id = post_data.get('user_id')
            dentist = Dentist.get_by_user_id(user_id)
            if dentist:
                Dentist.add_availability(dentist['id'], post_data)
                self._set_headers(201)
                self.wfile.write(json.dumps({"message": "Availability added"}).encode())
            else:
                self._set_headers(404)

        elif path == '/api/profile/update' and post_data.get('user_id'):
            User.update_profile(post_data['user_id'], post_data)
            self._set_headers(200)
            self.wfile.write(json.dumps({"message": "Profile updated"}).encode())

        elif path == '/api/profile/password' and post_data.get('user_id'):
            current = post_data.get('current_password', '')
            new_pw = post_data.get('password', '')
            if not current or not new_pw:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Current and new password are required."}).encode())
            elif not User.verify_password(post_data['user_id'], current):
                self._set_headers(403)
                self.wfile.write(json.dumps({"error": "Current password is incorrect."}).encode())
            else:
                User.update_password(post_data['user_id'], new_pw)
                self._set_headers(200)
                self.wfile.write(json.dumps({"message": "Password updated"}).encode())

        elif path == '/api/notifications/read' and post_data.get('notification_id'):
            Notification.mark_as_read(post_data['notification_id'])
            self._set_headers(200)
            self.wfile.write(json.dumps({"message": "Marked as read"}).encode())

        elif path == '/api/admin/restore':
            # NOTE: the JS apiRequest() helper overwrites body.user_id with the
            # currently logged-in user's id, so the admin's own id arrives in
            # `user_id`. Use `target_user_id` (sent explicitly by restoreUser)
            # to identify which archived account to bring back.
            target_id = post_data.get('target_user_id') or post_data.get('user_id')
            User.restore_user(target_id)
            self._set_headers(200)
            self.wfile.write(json.dumps({"message": "Account restored"}).encode())

        elif path.startswith('/api/dentist/followup/') and path.endswith('/generate'):
            # POST /api/dentist/followup/<appointment_id>/generate
            # Returns existing draft if one exists, otherwise generates a new
            # AI draft from the appointment context and saves it.
            appointment_id = path.split('/')[-2]
            existing = FollowUp.get_by_appointment(appointment_id)
            if existing and existing['status'] == 'sent':
                self._set_headers(200)
                self.wfile.write(json.dumps(existing, default=str).encode())
                return
            ctx = FollowUp.get_appointment_context(appointment_id)
            if not ctx:
                self._set_headers(404)
                self.wfile.write(json.dumps({"error": "Appointment not found"}).encode())
                return
            if existing:
                # Reuse the previously generated draft so the dentist doesn't
                # lose any edits if they reopen the dialog.
                payload = {
                    'message': existing['message'],
                    'source': 'draft',
                    'status': existing['status'],
                }
                self._set_headers(200)
                self.wfile.write(json.dumps(payload, default=str).encode())
                return
            result = generate_followup(ctx['client_name'], ctx['client_dob'], ctx['service_name'])
            FollowUp.save_draft(appointment_id, result['message'])
            result['status'] = 'draft'
            self._set_headers(200)
            self.wfile.write(json.dumps(result, default=str).encode())

        elif path.startswith('/api/dentist/followup/') and path.endswith('/save'):
            appointment_id = path.split('/')[-2]
            message = post_data.get('message', '').strip()
            if not message:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Message cannot be empty"}).encode())
                return
            FollowUp.save_draft(appointment_id, message)
            self._set_headers(200)
            self.wfile.write(json.dumps({"message": "Draft saved"}).encode())

        elif path.startswith('/api/dentist/followup/') and path.endswith('/send'):
            appointment_id = path.split('/')[-2]
            message = post_data.get('message', '').strip()
            if not message:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Message cannot be empty"}).encode())
                return
            FollowUp.send(appointment_id, message)
            self._set_headers(200)
            self.wfile.write(json.dumps({"message": "Follow-up sent"}).encode())

        else:
            self._set_headers(404)

    def do_PUT(self):
        auth=self.auth()
        if not auth or self.headers.get('X-CSRF-Token')!=auth['csrf']:
            self.reply(403,{'error':'Unauthorized request'});return
        if self.path.startswith('/api/admin/') and auth['role']!='admin':
            self.reply(403,{'error':'Access denied'});return
        if self.path.startswith('/api/dentist/') and auth['role']!='dentist':
            self.reply(403,{'error':'Access denied'});return
        content_length = int(self.headers['Content-Length'])
        data = json.loads(self.rfile.read(content_length).decode())
        path = self.path

        if '/api/admin/appointments/' in path and '/status' in path:
            app_id = path.split('/')[-2]
            Appointment.update_status(app_id, data['status'])
            self._set_headers(200)
            self.wfile.write(json.dumps({"message": "Status updated"}).encode())

        elif '/api/admin/appointments/' in path and '/reschedule' in path:
            app_id = path.split('/')[-2]
            result = Appointment.reschedule(app_id, data['date'], data['time'])
            if 'error' in result:
                self._set_headers(409)
            else:
                self._set_headers(200)
            self.wfile.write(json.dumps(result).encode())

        elif '/api/dentist/appointments/' in path and '/status' in path:
            app_id = path.split('/')[-2]
            try:
                Appointment.update_status(app_id, data['status'])
                self._set_headers(200)
                self.wfile.write(json.dumps({"message": "Status updated"}).encode())
            except Exception as e:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": str(e)}).encode())

        elif '/api/dentist/appointments/' in path and '/reschedule' in path:
            app_id = path.split('/')[-2]
            result = Appointment.reschedule(app_id, data['date'], data['time'])
            if 'error' in result:
                self._set_headers(409)
            else:
                self._set_headers(200)
            self.wfile.write(json.dumps(result).encode())

        elif '/api/client/appointments/' in path and '/cancel' in path:
            app_id = path.split('/')[-2]
            client_id = data.get('user_id')
            db = Database()
            appt = db.fetch_one("SELECT * FROM appointments WHERE id = %s", (app_id,))
            if not appt:
                self._set_headers(404)
                self.wfile.write(json.dumps({"error": "Appointment not found"}).encode())
            elif str(appt['client_id']) != str(client_id):
                self._set_headers(403)
                self.wfile.write(json.dumps({"error": "Not allowed"}).encode())
            elif appt['status'] != 'pending':
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Only pending appointments can be cancelled"}).encode())
            else:
                Appointment.update_status(app_id, 'cancelled')
                self._set_headers(200)
                self.wfile.write(json.dumps({"message": "Appointment cancelled"}).encode())

        elif path.startswith('/api/admin/services/'):
            service_id = path.split('/')[-1]
            try:
                Service.update(service_id, data)
                self._set_headers(200)
                self.wfile.write(json.dumps({"message": "Service updated"}).encode())
            except Exception as e:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": str(e)}).encode())

        else:
            self._set_headers(404)

    def do_DELETE(self):
        auth=self.auth()
        if not auth or self.headers.get('X-CSRF-Token')!=auth['csrf']:
            self.reply(403,{'error':'Unauthorized request'});return
        if self.path.startswith('/api/admin/') and auth['role']!='admin':
            self.reply(403,{'error':'Access denied'});return
        if self.path.startswith('/api/dentist/') and auth['role']!='dentist':
            self.reply(403,{'error':'Access denied'});return
        path = self.path

        if path.startswith('/api/admin/clients/'):
            client_id = path.split('/')[-1]
            User.archive_client(client_id)
            self._set_headers(204)

        elif path.startswith('/api/admin/dentists/'):
            dentist_id = path.split('/')[-1]
            Dentist.archive(dentist_id)
            self._set_headers(204)

        elif path.startswith('/api/admin/services/'):
            service_id = path.split('/')[-1]
            try:
                Service.delete(service_id)
                self._set_headers(204)
            except Exception as e:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": str(e)}).encode())

        elif path.startswith('/api/dentist/availability/'):
            avail_id = path.split('/')[-1]
            Dentist.delete_availability(avail_id)
            self._set_headers(204)

        else:
            self._set_headers(404)
