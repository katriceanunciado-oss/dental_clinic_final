
from http.server import HTTPServer
import os
import threading
import time
import webbrowser

from backend.models import Database, db_config
from backend.server import RequestHandler
from backend.security import setup as setup_security


def run_migrations():
    """Drop legacy unique constraints that prevented re-booking cancelled slots."""
    try:
        db = Database()

        for key in ('unique_dentist_slot', 'unique_client_slot'):
            exists = db.fetch_one("""
                SELECT COUNT(*) AS cnt FROM information_schema.statistics
                WHERE table_schema = %s
                AND table_name = 'appointments'
                AND index_name = %s
            """, (db_config['database'], key))

            if exists and exists['cnt'] > 0:
                try:
                    db.execute(f"ALTER TABLE appointments DROP INDEX {key}")
                    print(f"[migration] Dropped legacy index {key}")
                except Exception as e:
                    print(f"[migration] Could not drop {key}: {e}")

        # Drop legacy description column from services.
        try:
            col = db.fetch_one("""
                SELECT COUNT(*) AS cnt FROM information_schema.columns
                WHERE table_schema = %s
                AND table_name = 'services'
                AND column_name = 'description'
            """, (db_config['database'],))

            if col and col['cnt'] > 0:
                db.execute("ALTER TABLE services DROP COLUMN description")
                print("[migration] Dropped services.description column")
        except Exception as e:
            print(f"[migration] Could not drop services.description: {e}")

        # Add image_url column if missing.
        try:
            col = db.fetch_one("""
                SELECT COUNT(*) AS cnt FROM information_schema.columns
                WHERE table_schema = %s
                AND table_name = 'services'
                AND column_name = 'image_url'
            """, (db_config['database'],))

            if col and col['cnt'] == 0:
                db.execute(
                    "ALTER TABLE services ADD COLUMN image_url VARCHAR(500)"
                )
                print("[migration] Added services.image_url column")
        except Exception as e:
            print(f"[migration] Could not add services.image_url: {e}")

        # Create follow-up messages table.
        try:
            db.execute("""
                CREATE TABLE IF NOT EXISTS follow_up_messages (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    appointment_id INT NOT NULL,
                    message TEXT NOT NULL,
                    status ENUM('draft','sent') DEFAULT 'draft',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    sent_at TIMESTAMP NULL,
                    UNIQUE KEY uniq_appointment (appointment_id),
                    FOREIGN KEY (appointment_id)
                    REFERENCES appointments(id) ON DELETE CASCADE
                )
            """)
            print("[migration] Ensured follow_up_messages table exists")
        except Exception as e:
            print(f"[migration] Could not create follow_up_messages: {e}")

    except Exception as e:
        print(f"[migration] Skipped: {e}")


def open_chrome():
    """Automatically open the Dental Clinic System in Google Chrome."""
    url = "http://localhost:5000"

    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.join(
            os.environ.get("LOCALAPPDATA", ""),
            "Google", "Chrome", "Application", "chrome.exe"
        )
    ]

    for chrome_path in chrome_paths:
        if os.path.isfile(chrome_path):
            try:
                webbrowser.BackgroundBrowser(chrome_path).open(url)
                print("[browser] Google Chrome opened successfully")
                return
            except Exception as e:
                print(f"[browser] Chrome launch failed: {e}")

    print("[browser] Google Chrome not found. Opening default browser.")
    webbrowser.open(url)


def start_browser():
    """Wait briefly before opening Chrome."""
    time.sleep(1.5)
    open_chrome()


if __name__ == '__main__':
    run_migrations()
    setup_security()

    server = HTTPServer(('0.0.0.0', 5000), RequestHandler)

    print("\nServer running on http://localhost:5000")

    # Automatically launch Google Chrome.
    threading.Thread(target=start_browser, daemon=True).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[server] Stopping Dental Clinic System...")
    finally:
        server.server_close()
