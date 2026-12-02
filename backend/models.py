import mysql.connector
import os
import base64
import time
import re

# Database Configuration
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': os.getenv('DB_PASSWORD', ''),
    'database': 'dental_clinic_db'
}


class Database:
    def __init__(self):
        self.conn = mysql.connector.connect(**db_config)
        self.cursor = self.conn.cursor(dictionary=True)

    def execute(self, query, params=None):
        self.cursor.execute(query, params or ())
        self.conn.commit()
        return self.cursor

    def fetch_all(self, query, params=None):
        self.cursor.execute(query, params or ())
        return self.cursor.fetchall()

    def fetch_one(self, query, params=None):
        self.cursor.execute(query, params or ())
        return self.cursor.fetchone()

    def last_insert_id(self):
        return self.cursor.lastrowid

    def __del__(self):
        if hasattr(self, 'conn') and self.conn.is_connected():
            self.cursor.close()
            self.conn.close()


class User:
    @staticmethod
    def register(data):
        db = Database()
        query = "INSERT INTO users (full_name, dob, contact_number, email, password, role) VALUES (%s, %s, %s, %s, %s, 'client')"
        try:
            db.execute(query, (data['full_name'], data['dob'], data['contact_number'], data['email'], __import__('backend.security',fromlist=['hash_secret']).hash_secret(data['password'])))
            return True
        except Exception as e:
            print(f"Error: {e}")
            return False

    @staticmethod
    def login(email, password):
        db = Database()
        query = "SELECT * FROM users WHERE email = %s AND is_archived = FALSE"
        user = db.fetch_one(query, (email,))
        from backend.security import check_secret, hash_secret
        if not user or not check_secret(password,user['password']): return None
        if not str(user['password']).startswith('pbkdf2$'):
            db.execute('UPDATE users SET password=%s WHERE id=%s',(hash_secret(password),user['id']))
        return user

    @staticmethod
    def get_all_clients():
        db = Database()
        return db.fetch_all("SELECT id, full_name, email, contact_number, dob FROM users WHERE role = 'client' AND is_archived = FALSE")

    @staticmethod
    def archive_client(client_id):
        db = Database()
        db.execute("UPDATE users SET is_archived = TRUE WHERE id = %s AND role = 'client'", (client_id,))

    @staticmethod
    def get_archived_users():
        """Get all archived users (clients AND dentists) with their role"""
        db = Database()
        return db.fetch_all("""
            SELECT id, full_name, email, contact_number, dob, role 
            FROM users 
            WHERE is_archived = TRUE AND role IN ('client', 'dentist')
            ORDER BY role, full_name
        """)

    @staticmethod
    def restore_user(user_id):
        """Restore any archived user (client or dentist)"""
        db = Database()
        user = db.fetch_one("SELECT id, role FROM users WHERE id = %s", (user_id,))
        if not user:
            return
        db.execute("UPDATE users SET is_archived = FALSE WHERE id = %s", (user_id,))
        # If restoring a dentist, also restore the dentist record
        if user['role'] == 'dentist':
            db.execute("UPDATE dentists SET is_archived = FALSE WHERE user_id = %s", (user_id,))

    @staticmethod
    def get_by_id(user_id):
        db = Database()
        return db.fetch_one("SELECT id, full_name, email, contact_number, dob, role FROM users WHERE id = %s", (user_id,))

    @staticmethod
    def update_profile(user_id, data):
        db = Database()
        query = "UPDATE users SET full_name = %s, email = %s, contact_number = %s, dob = %s WHERE id = %s"
        db.execute(query, (data['full_name'], data['email'], data['contact_number'], data['dob'], user_id))
        return True

    @staticmethod
    def update_password(user_id, new_password):
        db = Database()
        from backend.security import hash_secret
        db.execute("UPDATE users SET password = %s WHERE id = %s", (hash_secret(new_password), user_id))
        return True

    @staticmethod
    def verify_password(user_id, password):
        db = Database()
        row = db.fetch_one("SELECT password FROM users WHERE id = %s", (user_id,))
        from backend.security import check_secret
        return bool(row and check_secret(password,row["password"]))
        return row is not None

    @staticmethod
    def get_client_history(client_id):
        db = Database()
        return db.fetch_all("""
            SELECT a.*, d.name as dentist_name, s.name as service_name
            FROM appointments a
            JOIN dentists d ON a.dentist_id = d.id
            JOIN services s ON a.service_id = s.id
            WHERE a.client_id = %s
            ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """, (client_id,))

    @staticmethod
    def get_all_client_history():
        db = Database()
        return db.fetch_all("""
            SELECT a.*, u.full_name as client_name, u.is_archived as client_archived,
                   d.name as dentist_name, s.name as service_name
            FROM appointments a
            JOIN users u ON a.client_id = u.id
            JOIN dentists d ON a.dentist_id = d.id
            JOIN services s ON a.service_id = s.id
            ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """)


class Dentist:
    @staticmethod
    def add(data):
        db = Database()
        try:
            db.execute(
                "INSERT INTO users (full_name, email, password, contact_number, dob, role) VALUES (%s, %s, %s, %s, %s, 'dentist')",
                (data['name'], data['email'], data['password'], data.get('contact_number', ''), data.get('dob', None))
            )
            user_id = db.last_insert_id()
            db.execute(
                "INSERT INTO dentists (user_id, name, specialization) VALUES (%s, %s, %s)",
                (user_id, data['name'], data['specialization'])
            )
        except Exception as e:
            print(f"Error creating dentist: {e}")
            raise e

    @staticmethod
    def get_all():
        db = Database()
        return db.fetch_all("""
            SELECT d.*, u.email AS email, u.contact_number AS contact_number
            FROM dentists d
            LEFT JOIN users u ON d.user_id = u.id
            WHERE d.is_archived = FALSE
        """)

    @staticmethod
    def archive(dentist_id):
        """Soft delete - archive instead of permanently deleting"""
        db = Database()
        dentist = db.fetch_one("SELECT user_id FROM dentists WHERE id = %s", (dentist_id,))
        if dentist and dentist['user_id']:
            db.execute("UPDATE users SET is_archived = TRUE WHERE id = %s", (dentist['user_id'],))
        db.execute("UPDATE dentists SET is_archived = TRUE WHERE id = %s", (dentist_id,))

    @staticmethod
    def get_by_user_id(user_id):
        db = Database()
        return db.fetch_one("SELECT * FROM dentists WHERE user_id = %s", (user_id,))

    @staticmethod
    def get_availability(dentist_id):
        db = Database()
        return db.fetch_all(
            "SELECT * FROM dentist_availability WHERE dentist_id = %s AND available_date >= CURDATE() ORDER BY available_date, start_time",
            (dentist_id,)
        )

    @staticmethod
    def add_availability(dentist_id, data):
        db = Database()
        # Prevent duplicate slots for the same dentist/date/start_time
        # (defensive against double-clicks on the dentist UI).
        existing = db.fetch_one(
            "SELECT id FROM dentist_availability WHERE dentist_id = %s AND available_date = %s AND start_time = %s",
            (dentist_id, data['date'], data['start_time'])
        )
        if existing:
            return
        db.execute(
            "INSERT INTO dentist_availability (dentist_id, available_date, start_time, end_time, max_slots) VALUES (%s, %s, %s, %s, %s)",
            (dentist_id, data['date'], data['start_time'], data['end_time'], data.get('max_slots', 1))
        )

    @staticmethod
    def delete_availability(availability_id):
        db = Database()
        db.execute("DELETE FROM dentist_availability WHERE id = %s", (availability_id,))

    @staticmethod
    def get_dentist_appointments(dentist_id):
        db = Database()
        return db.fetch_all("""
            SELECT a.*, u.full_name as client_name, s.name as service_name
            FROM appointments a
            JOIN users u ON a.client_id = u.id
            JOIN services s ON a.service_id = s.id
            WHERE a.dentist_id = %s
            ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """, (dentist_id,))

    @staticmethod
    def get_appointment_history(dentist_id):
        db = Database()
        return db.fetch_all("""
            SELECT a.*, u.full_name as client_name, s.name as service_name
            FROM appointments a
            JOIN users u ON a.client_id = u.id
            JOIN services s ON a.service_id = s.id
            WHERE a.dentist_id = %s
            ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """, (dentist_id,))

    @staticmethod
    def get_clients(dentist_id):
        db = Database()
        return db.fetch_all("""
            SELECT DISTINCT u.id, u.full_name, u.email, u.contact_number
            FROM users u
            JOIN appointments a ON a.client_id = u.id
            WHERE a.dentist_id = %s AND u.role = 'client'
            ORDER BY u.full_name
        """, (dentist_id,))

    @staticmethod
    def get_client_history(dentist_id, client_id):
        db = Database()
        return db.fetch_all("""
            SELECT a.*, s.name as service_name
            FROM appointments a
            JOIN services s ON a.service_id = s.id
            WHERE a.dentist_id = %s AND a.client_id = %s
            ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """, (dentist_id, client_id))


class Appointment:
    @staticmethod
    def check_conflict(dentist_id, date, time, exclude_id=None):
        db = Database()
        query = """
            SELECT COUNT(*) as cnt FROM appointments 
            WHERE dentist_id = %s AND appointment_date = %s AND appointment_time = %s 
            AND status IN ('confirmed', 'treated')
        """
        params = [dentist_id, date, time]
        if exclude_id:
            query += " AND id != %s"
            params.append(exclude_id)
        result = db.fetch_one(query, tuple(params))
        return result['cnt'] > 0

    @staticmethod
    def check_client_conflict(client_id, date, time, exclude_id=None):
        db = Database()
        query = """
            SELECT COUNT(*) as cnt FROM appointments 
            WHERE client_id = %s AND appointment_date = %s AND appointment_time = %s 
            AND status NOT IN ('cancelled', 'declined', 'no_show')
        """
        params = [client_id, date, time]
        if exclude_id:
            query += " AND id != %s"
            params.append(exclude_id)
        result = db.fetch_one(query, tuple(params))
        return result['cnt'] > 0

    @staticmethod
    def get_booked_slots(dentist_id, date):
        db = Database()
        return db.fetch_all("""
            SELECT appointment_time FROM appointments 
            WHERE dentist_id = %s AND appointment_date = %s AND status IN ('confirmed', 'treated')
        """, (dentist_id, date))

    @staticmethod
    def get_all_booked_dates(dentist_id):
        """Get all dates that have bookings for a dentist, with count per date"""
        db = Database()
        return db.fetch_all("""
            SELECT appointment_date, COUNT(*) as booked_count 
            FROM appointments 
            WHERE dentist_id = %s AND status IN ('confirmed', 'treated') AND appointment_date >= CURDATE()
            GROUP BY appointment_date
        """, (dentist_id,))

    @staticmethod
    def book(client_id, data):
        db = Database()
        if Appointment.check_conflict(data['dentist_id'], data['date'], data['time']):
            return {'error': 'This time slot is already booked for this dentist.'}
        if Appointment.check_client_conflict(client_id, data['date'], data['time']):
            return {'error': 'You already have an appointment at this date and time.'}
        try:
            db.execute(
                "INSERT INTO appointments (client_id, dentist_id, service_id, appointment_date, appointment_time) VALUES (%s, %s, %s, %s, %s)",
                (client_id, data['dentist_id'], data['service_id'], data['date'], data['time'])
            )
            # Notify dentist
            dentist = db.fetch_one("SELECT user_id FROM dentists WHERE id = %s", (data['dentist_id'],))
            if dentist and dentist['user_id']:
                client = db.fetch_one("SELECT full_name FROM users WHERE id = %s", (client_id,))
                Notification.create(dentist['user_id'], f"New appointment request from {client['full_name']} on {data['date']} at {data['time']}")
            return {'message': 'Appointment booked successfully'}
        except Exception as e:
            print(f"Booking error: {e}")
            return {'error': 'Failed to book appointment. The slot may already be taken.'}

    @staticmethod
    def get_client_appointments(client_id):
        db = Database()
        return db.fetch_all("""
            SELECT a.*, d.name as dentist_name, s.name as service_name
            FROM appointments a
            JOIN dentists d ON a.dentist_id = d.id
            JOIN services s ON a.service_id = s.id
            WHERE a.client_id = %s AND a.status NOT IN ('cancelled', 'declined')
            ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """, (client_id,))

    @staticmethod
    def get_all_appointments():
        db = Database()
        return db.fetch_all("""
            SELECT a.*, u.full_name as client_name, d.name as dentist_name, s.name as service_name
            FROM appointments a
            JOIN users u ON a.client_id = u.id
            JOIN dentists d ON a.dentist_id = d.id
            JOIN services s ON a.service_id = s.id
            ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """)

    @staticmethod
    def update_status(app_id, status):
        db = Database()
        # Get appointment details for notification
        app = db.fetch_one("SELECT * FROM appointments WHERE id = %s", (app_id,))
        db.execute("UPDATE appointments SET status = %s WHERE id = %s", (status, app_id))
        if app:
            # When an appointment is confirmed, auto-cancel other pending
            # appointments competing for the same dentist/date/time slot.
            if status == 'confirmed':
                others = db.fetch_all(
                    """
                    SELECT * FROM appointments
                    WHERE dentist_id = %s AND appointment_date = %s
                      AND appointment_time = %s AND id != %s
                      AND status = 'pending'
                    """,
                    (app['dentist_id'], app['appointment_date'], app['appointment_time'], app_id)
                )
                for other in others:
                    db.execute("UPDATE appointments SET status = 'cancelled' WHERE id = %s", (other['id'],))
                    Notification.create(
                        other['client_id'],
                        f"Your pending appointment on {other['appointment_date']} at {other['appointment_time']} was cancelled because the slot was booked by another client."
                    )
            status_messages = {
                'confirmed': f"Your appointment on {app['appointment_date']} at {app['appointment_time']} has been confirmed!",
                'cancelled': f"Your appointment on {app['appointment_date']} at {app['appointment_time']} has been cancelled.",
                'declined': f"Your appointment request on {app['appointment_date']} at {app['appointment_time']} has been declined.",
                'no_show': f"You were marked as no-show for your appointment on {app['appointment_date']} at {app['appointment_time']}.",
                'treated': f"Your appointment on {app['appointment_date']} has been marked as treated."
            }
            if status in status_messages:
                Notification.create(app['client_id'], status_messages[status])

    @staticmethod
    def reschedule(app_id, new_date, new_time):
        db = Database()
        app = db.fetch_one("SELECT * FROM appointments WHERE id = %s", (app_id,))
        if not app:
            return {'error': 'Appointment not found'}
        if Appointment.check_conflict(app['dentist_id'], new_date, new_time, exclude_id=app_id):
            return {'error': 'The new time slot is already booked.'}
        if Appointment.check_client_conflict(app['client_id'], new_date, new_time, exclude_id=app_id):
            return {'error': 'Client already has an appointment at that time.'}
        db.execute("UPDATE appointments SET appointment_date = %s, appointment_time = %s WHERE id = %s", (new_date, new_time, app_id))
        Notification.create(app['client_id'], f"Your appointment has been rescheduled to {new_date} at {new_time}.")
        return {'message': 'Appointment rescheduled'}


class Notification:
    @staticmethod
    def create(user_id, message):
        db = Database()
        db.execute("INSERT INTO notifications (user_id, message) VALUES (%s, %s)", (user_id, message))

    @staticmethod
    def get_user_notifications(user_id):
        db = Database()
        return db.fetch_all("SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 20", (user_id,))

    @staticmethod
    def mark_as_read(notification_id):
        db = Database()
        db.execute("UPDATE notifications SET is_read = TRUE WHERE id = %s", (notification_id,))


class Service:
    UPLOAD_DIR = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'frontend', 'uploads', 'services'
    )

    @staticmethod
    def _save_image(image_data):
        """Accepts a data URL string (data:image/png;base64,...). Returns
        a relative URL like 'uploads/services/<filename>' or None."""
        if not image_data or not isinstance(image_data, str):
            return None
        m = re.match(r'data:image/(\w+);base64,(.+)', image_data, re.DOTALL)
        if not m:
            return None
        ext = m.group(1).lower()
        if ext not in ('png', 'jpg', 'jpeg', 'webp', 'gif'):
            ext = 'png'
        raw = base64.b64decode(m.group(2))
        os.makedirs(Service.UPLOAD_DIR, exist_ok=True)
        filename = f"service_{int(time.time()*1000)}.{ext}"
        with open(os.path.join(Service.UPLOAD_DIR, filename), 'wb') as f:
            f.write(raw)
        return f"uploads/services/{filename}"

    @staticmethod
    def get_all():
        db = Database()
        return db.fetch_all("SELECT id, name, price, image_url FROM services ORDER BY name")

    @staticmethod
    def add(data):
        db = Database()
        image_url = Service._save_image(data.get('image'))
        db.execute(
            "INSERT INTO services (name, price, image_url) VALUES (%s, %s, %s)",
            (data['name'], data['price'], image_url)
        )

    @staticmethod
    def update(service_id, data):
        db = Database()
        new_image = Service._save_image(data.get('image'))
        if new_image:
            db.execute(
                "UPDATE services SET name = %s, price = %s, image_url = %s WHERE id = %s",
                (data['name'], data['price'], new_image, service_id)
            )
        else:
            db.execute(
                "UPDATE services SET name = %s, price = %s WHERE id = %s",
                (data['name'], data['price'], service_id)
            )

    @staticmethod
    def delete(service_id):
        db = Database()
        db.execute("DELETE FROM services WHERE id = %s", (service_id,))


class Stats:
    @staticmethod
    def admin_counts():
        db = Database()
        clients = db.fetch_one(
            "SELECT COUNT(*) AS c FROM users WHERE role='client' AND is_archived=FALSE"
        )['c']
        dentists = db.fetch_one(
            "SELECT COUNT(*) AS c FROM dentists WHERE is_archived=FALSE"
        )['c']
        services = db.fetch_one("SELECT COUNT(*) AS c FROM services")['c']
        archived = db.fetch_one(
            "SELECT COUNT(*) AS c FROM users WHERE is_archived=TRUE AND role IN ('client','dentist')"
        )['c']
        return {
            'clients': clients,
            'dentists': dentists,
            'services': services,
            'archived': archived,
        }


class FollowUp:
    """Post-treatment AI-generated follow-up messages.

    Stored as a draft when the dentist marks an appointment as treated, then
    promoted to 'sent' after the dentist reviews / edits and confirms.
    """

    @staticmethod
    def get_by_appointment(appointment_id):
        db = Database()
        return db.fetch_one(
            "SELECT * FROM follow_up_messages WHERE appointment_id = %s",
            (appointment_id,)
        )

    @staticmethod
    def save_draft(appointment_id, message):
        db = Database()
        existing = FollowUp.get_by_appointment(appointment_id)
        if existing:
            # Don't overwrite an already-sent message.
            if existing['status'] == 'sent':
                return existing
            db.execute(
                "UPDATE follow_up_messages SET message = %s WHERE id = %s",
                (message, existing['id'])
            )
            return FollowUp.get_by_appointment(appointment_id)
        db.execute(
            "INSERT INTO follow_up_messages (appointment_id, message, status) VALUES (%s, %s, 'draft')",
            (appointment_id, message)
        )
        return FollowUp.get_by_appointment(appointment_id)

    @staticmethod
    def send(appointment_id, message):
        db = Database()
        existing = FollowUp.get_by_appointment(appointment_id)
        if existing:
            db.execute(
                "UPDATE follow_up_messages SET message = %s, status = 'sent', sent_at = NOW() WHERE id = %s",
                (message, existing['id'])
            )
        else:
            db.execute(
                "INSERT INTO follow_up_messages (appointment_id, message, status, sent_at) VALUES (%s, %s, 'sent', NOW())",
                (appointment_id, message)
            )
        # Notify the client (in-app notification + visible in dashboard panel).
        appt = db.fetch_one("SELECT client_id FROM appointments WHERE id = %s", (appointment_id,))
        if appt:
            Notification.create(
                appt['client_id'],
                "Your dentist sent you a post-treatment follow-up message. View it in Post Treatment."
            )
        return FollowUp.get_by_appointment(appointment_id)

    @staticmethod
    def get_client_followups(client_id):
        db = Database()
        return db.fetch_all("""
            SELECT f.id, f.appointment_id, f.message, f.status, f.sent_at, f.created_at,
                   a.appointment_date, a.appointment_time,
                   d.name AS dentist_name, s.name AS service_name
            FROM follow_up_messages f
            JOIN appointments a ON f.appointment_id = a.id
            JOIN dentists d ON a.dentist_id = d.id
            JOIN services s ON a.service_id = s.id
            WHERE a.client_id = %s AND f.status = 'sent'
            ORDER BY f.sent_at DESC
        """, (client_id,))

    @staticmethod
    def get_appointment_context(appointment_id):
        """Return client name, dob, service name needed for AI generation."""
        db = Database()
        return db.fetch_one("""
            SELECT u.full_name AS client_name, u.dob AS client_dob,
                   s.name AS service_name, a.dentist_id, a.client_id
            FROM appointments a
            JOIN users u ON a.client_id = u.id
            JOIN services s ON a.service_id = s.id
            WHERE a.id = %s
        """, (appointment_id,))

