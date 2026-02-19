import sqlite3
import json
import threading
import time as time_module
from http.server import SimpleHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse
from datetime import datetime

DB_FILE = 'medicines.db'

# ── Database setup ──────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

with get_db() as conn:
    conn.execute('''
        CREATE TABLE IF NOT EXISTS Medicines (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            name    TEXT    NOT NULL,
            dosage  TEXT    NOT NULL,
            time    TEXT    NOT NULL
        )
    ''')
    conn.commit()
print("✅ Database ready.")


# ── HTTP Handler ─────────────────────────────────────────────────────────────
class MedicineHandler(SimpleHTTPRequestHandler):

    # ── CORS / common headers ────────────────────────────────────────────────
    def _send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, text, status=200):
        body = text.encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get('Content-Length', 0))
        return json.loads(self.rfile.read(length))

    def log_message(self, fmt, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {fmt % args}")

    # ── GET ──────────────────────────────────────────────────────────────────
    def do_GET(self):
        path = urlparse(self.path).path

        # --- List all medicines ---
        if path == '/get_medicines':
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT id, name, dosage, time FROM Medicines ORDER BY time"
                ).fetchall()
            self._send_json([dict(r) for r in rows])

        # --- Check which medicines are due RIGHT NOW (±0 min exact match) ---
        elif path == '/check_reminders':
            now = datetime.now().strftime("%H:%M")
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT id, name, dosage, time FROM Medicines WHERE time = ?",
                    (now,)
                ).fetchall()
            self._send_json([dict(r) for r in rows])

        else:
            # Serve static files (index.html, etc.)
            super().do_GET()

    # ── POST ─────────────────────────────────────────────────────────────────
    def do_POST(self):
        path = urlparse(self.path).path

        # --- Add a new medicine ---
        if path == '/add_medicine':
            try:
                data    = self._read_json()
                name    = data.get('name', '').strip()
                dosage  = data.get('dosage', '').strip()
                med_time = data.get('time', '').strip()

                if not name or not dosage or not med_time:
                    self._send_text('Missing fields', 400)
                    return

                with get_db() as conn:
                    conn.execute(
                        "INSERT INTO Medicines (name, dosage, time) VALUES (?, ?, ?)",
                        (name, dosage, med_time)
                    )
                    conn.commit()

                print(f"  ➕ Added: {name} ({dosage}) at {med_time}")
                self._send_text('Medicine added successfully!')

            except Exception as e:
                print(f"  ❌ Error adding medicine: {e}")
                self._send_text(f'Error: {e}', 500)

        # --- Delete a medicine ---
        elif path == '/delete_medicine':
            try:
                data = self._read_json()
                med_id = int(data.get('id', 0))

                with get_db() as conn:
                    conn.execute("DELETE FROM Medicines WHERE id = ?", (med_id,))
                    conn.commit()

                print(f"  🗑️  Deleted medicine ID {med_id}")
                self._send_json({'status': 'deleted', 'id': med_id})

            except Exception as e:
                print(f"  ❌ Error deleting: {e}")
                self._send_json({'error': str(e)}, 500)

        else:
            self._send_text('Not found', 404)


# ── Background reminder logger (server-side console alerts) ─────────────────
def reminder_loop():
    """Prints server-side reminder alerts every minute."""
    while True:
        now = datetime.now().strftime("%H:%M")
        with get_db() as conn:
            rows = conn.execute(
                "SELECT name, dosage FROM Medicines WHERE time = ?", (now,)
            ).fetchall()
        for row in rows:
            print(f"\n  🔔 REMINDER [{now}]: Take {row['name']} ({row['dosage']})")
        time_module.sleep(60)

threading.Thread(target=reminder_loop, daemon=True).start()


# ── Start server ─────────────────────────────────────────────────────────────
PORT = 8000
print(f"🚀 Medicine Reminder server running → http://localhost:{PORT}")
with HTTPServer(('', PORT), MedicineHandler) as server:
    server.serve_forever()
