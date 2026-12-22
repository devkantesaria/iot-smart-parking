# ============================================================
# ParkSmart - Backend (Python + Flask + SQLite)
#
# Ye file 3 kaam karti hai:
#   1. Website (frontend folder) ko dikhati hai
#   2. Website ki booking aur slot ki requests sambhalti hai
#   3. ESP32 se sensor ka data leti hai
#
# Flow:
#   ESP32 --> /api/update --> Database <-- /api/slots <-- Website
# ============================================================

import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import Flask, jsonify, request, send_from_directory


# ------------------------------------------------------------
# Settings (yahan se badal sakte ho)
# ------------------------------------------------------------
SLOT_COUNT = 6              # kitne parking slots hain
RATE_PER_HOUR = 30          # rupaye per hour
ALLOWED_HOURS = [1, 2, 3, 4, 6, 8]
GRACE_MINUTES = 15          # booking time ke itne minute baad bhi gaadi na aaye to booking cancel
RESERVE_BEFORE_MINUTES = 60 # booking se itna pehle slot "Reserved" dikhne lagta hai

# ESP32 aur backend ki secret key. Dono me same honi chahiye.
API_KEY = os.environ.get("PARKSMART_API_KEY", "change-me-123")

# India ka time (UTC + 5:30). PythonAnywhere ka server UTC me chalta hai,
# isliye hum khud IST nikalte hain.
IST_OFFSET = timedelta(hours=5, minutes=30)

# Folder ke raaste
BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))
FRONTEND_FOLDER = os.path.join(BASE_FOLDER, "frontend")
DATABASE_FILE = os.path.join(BASE_FOLDER, "parksmart.db")

app = Flask(__name__, static_folder=FRONTEND_FOLDER, static_url_path="")


# ------------------------------------------------------------
# Chhote helper functions
# ------------------------------------------------------------
def current_time():
    """Abhi ka India time return karta hai."""
    utc_now = datetime.now(timezone.utc).replace(tzinfo=None)
    return utc_now + IST_OFFSET


def time_to_text(t):
    """datetime ko text me badalta hai: 2026-12-21T14:30:00"""
    return t.strftime("%Y-%m-%dT%H:%M:%S")


def text_to_time(text):
    """text ko wapas datetime me badalta hai."""
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")


def open_database():
    """Database se connection banata hai."""
    connection = sqlite3.connect(DATABASE_FILE)
    connection.row_factory = sqlite3.Row   # taaki row["name"] likh sakein
    return connection


def error_reply(message, code=400):
    """Error ka jawab website ko bhejta hai."""
    return jsonify({"error": message}), code


def create_tables():
    """Pehli baar chalne par database ki tables banata hai."""
    db = open_database()

    # Table 1: har slot ki sensor wali halat
    db.execute("""
        CREATE TABLE IF NOT EXISTS slots (
            id INTEGER PRIMARY KEY,
            occupied INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT
        )
    """)

    # Table 2: sabhi bookings
    db.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            slot_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            vehicle TEXT NOT NULL,
            start TEXT NOT NULL,
            end TEXT NOT NULL,
            hours INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            pay_mode TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            arrived INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)

    # Table 3: gaadi aane-jaane ka record (DS3231 ka time yahan save hota hai)
    db.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slot_id INTEGER NOT NULL,
            occupied INTEGER NOT NULL,
            device_time TEXT,
            received_at TEXT NOT NULL
        )
    """)

    # 6 slots ki rows banao (agar pehle se nahi hain)
    for slot_number in range(1, SLOT_COUNT + 1):
        db.execute(
            "INSERT OR IGNORE INTO slots (id, occupied) VALUES (?, 0)",
            (slot_number,),
        )

    db.commit()
    db.close()


def update_booking_status(db):
    """
    Purani bookings ka status update karta hai:
      - time khatam ho gaya      -> 'completed'
      - gaadi nahi aayi          -> 'expired'
    """
    now = current_time()
    active_bookings = db.execute(
        "SELECT id, start, end, arrived FROM bookings WHERE status = 'active'"
    ).fetchall()

    for booking in active_bookings:
        end_time = text_to_time(booking["end"])
        start_time = text_to_time(booking["start"])
        late_limit = start_time + timedelta(minutes=GRACE_MINUTES)

        if end_time < now:
            db.execute("UPDATE bookings SET status = 'completed' WHERE id = ?", (booking["id"],))
        elif booking["arrived"] == 0 and late_limit < now:
            db.execute("UPDATE bookings SET status = 'expired' WHERE id = ?", (booking["id"],))

    db.commit()


# ------------------------------------------------------------
# CORS: taaki GitHub Pages wali website bhi is backend se baat kar sake
# ------------------------------------------------------------
@app.after_request
def allow_other_websites(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-API-Key"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


# ------------------------------------------------------------
# Route 0: website ka main page
# ------------------------------------------------------------
@app.route("/")
def home_page():
    return send_from_directory(FRONTEND_FOLDER, "index.html")


# ------------------------------------------------------------
# Route 1: check karne ke liye ki backend chal raha hai
# ------------------------------------------------------------
@app.route("/api/health")
def health():
    return jsonify({"ok": True, "time": time_to_text(current_time())})


# ------------------------------------------------------------
# Route 2: sabhi slots ki halat (website ye har 5 second me mangti hai)
#   occupied  = sensor ne gaadi dekhi
#   reserved  = booking hai, gaadi abhi nahi aayi
#   available = khali
# ------------------------------------------------------------
@app.route("/api/slots")
def get_slots():
    db = open_database()
    update_booking_status(db)
    now = current_time()

    slot_list = []
    available_count = 0

    all_slots = db.execute("SELECT id, occupied FROM slots ORDER BY id").fetchall()

    for slot in all_slots:
        # Is slot ki koi active booking abhi chal rahi hai ya jaldi shuru hogi?
        is_reserved = False
        bookings = db.execute(
            "SELECT start, end FROM bookings WHERE slot_id = ? AND status = 'active'",
            (slot["id"],),
        ).fetchall()

        for booking in bookings:
            reserve_from = text_to_time(booking["start"]) - timedelta(minutes=RESERVE_BEFORE_MINUTES)
            reserve_till = text_to_time(booking["end"])
            if reserve_from <= now <= reserve_till:
                is_reserved = True

        # Priority: sensor sabse upar
        if slot["occupied"] == 1:
            status = "occupied"
        elif is_reserved:
            status = "reserved"
        else:
            status = "available"
            available_count += 1

        slot_list.append({"id": slot["id"], "status": status})

    # Aaj ki total bookings gino
    today = now.strftime("%Y-%m-%d")
    row = db.execute(
        "SELECT COUNT(*) AS total FROM bookings "
        "WHERE status IN ('active', 'completed') AND substr(start, 1, 10) = ?",
        (today,),
    ).fetchone()
    reserved_today = row["total"]

    db.close()

    return jsonify({
        "slots": slot_list,
        "available": available_count,
        "reserved_today": reserved_today,
    })


# ------------------------------------------------------------
# Route 3: nayi booking
# ------------------------------------------------------------
@app.route("/api/book", methods=["POST"])
def book_slot():
    data = request.get_json(silent=True)
    if data is None:
        data = {}

    # --- Form ki values nikalo ---
    try:
        slot_id = int(data.get("slot"))
        hours = int(data.get("hours"))
    except (TypeError, ValueError):
        return error_reply("Slot aur duration sahi nahi hai")

    name = str(data.get("name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    vehicle = str(data.get("vehicle", "")).strip().upper()
    vehicle = re.sub(r"\s+", " ", vehicle)   # extra space hata do

    if data.get("pay_mode") == "offline":
        pay_mode = "offline"
    else:
        pay_mode = "online_demo"

    # --- Check karo sab sahi hai ya nahi ---
    if slot_id < 1 or slot_id > SLOT_COUNT:
        return error_reply("Slot galat hai")

    if hours not in ALLOWED_HOURS:
        return error_reply("Duration galat hai")

    if len(name) < 2 or len(name) > 60:
        return error_reply("Naam sahi se likhein")

    if not re.fullmatch(r"[0-9]{10}", phone):
        return error_reply("Mobile number 10 digit ka hona chahiye")

    if len(vehicle) < 4 or len(vehicle) > 15:
        return error_reply("Vehicle number sahi nahi hai")

    try:
        start_time = datetime.strptime(str(data.get("date")) + " " + str(data.get("time")), "%Y-%m-%d %H:%M")
    except ValueError:
        return error_reply("Date ya time sahi nahi hai")

    if start_time < current_time() - timedelta(minutes=10):
        return error_reply("Beete hue time ki booking nahi ho sakti")

    end_time = start_time + timedelta(hours=hours)

    # --- Double booking check ---
    db = open_database()
    update_booking_status(db)

    clash = db.execute(
        "SELECT id FROM bookings WHERE slot_id = ? AND status = 'active' "
        "AND ? < end AND ? > start",
        (slot_id, time_to_text(start_time), time_to_text(end_time)),
    ).fetchone()

    if clash is not None:
        db.close()
        return error_reply("Ye slot is time par pehle se book hai", 409)

    # --- Booking save karo ---
    code = "PS" + secrets.token_hex(3).upper()    # jaise PS4F2A1C
    amount = hours * RATE_PER_HOUR

    db.execute(
        "INSERT INTO bookings "
        "(code, slot_id, name, phone, vehicle, start, end, hours, amount, pay_mode, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (code, slot_id, name, phone, vehicle,
         time_to_text(start_time), time_to_text(end_time),
         hours, amount, pay_mode, time_to_text(current_time())),
    )
    db.commit()
    db.close()

    return jsonify({
        "code": code,
        "slot": slot_id,
        "amount": amount,
        "start": time_to_text(start_time),
    }), 201


# ------------------------------------------------------------
# Route 4: kisi mobile number ki booking history
# ------------------------------------------------------------
@app.route("/api/bookings")
def get_bookings():
    phone = request.args.get("phone", "").strip()

    if not re.fullmatch(r"[0-9]{10}", phone):
        return error_reply("Mobile number sahi nahi hai")

    db = open_database()
    update_booking_status(db)

    rows = db.execute(
        "SELECT code, slot_id, name, phone, vehicle, start, end, hours, amount, pay_mode, status "
        "FROM bookings WHERE phone = ? ORDER BY id DESC LIMIT 50",
        (phone,),
    ).fetchall()
    db.close()

    result = []
    for row in rows:
        result.append(dict(row))

    return jsonify({"bookings": result})


# ------------------------------------------------------------
# Route 5: ESP32 yahan sensor ka data bhejta hai
#   Data aisa aata hai: {"states": [0,1,0,0,0,0], "ts": "2026-12-21 10:15:00"}
#   0 = slot khali, 1 = slot me gaadi
# ------------------------------------------------------------
@app.route("/api/update", methods=["POST"])
def sensor_update():
    # Secret key check (taaki koi aur data na bhej sake)
    if request.headers.get("X-API-Key") != API_KEY:
        return error_reply("Key galat hai", 401)

    data = request.get_json(silent=True)
    if data is None:
        data = {}

    states = data.get("states")
    if not isinstance(states, list) or len(states) != SLOT_COUNT:
        return error_reply("states me " + str(SLOT_COUNT) + " values honi chahiye")

    device_time = str(data.get("ts", ""))[:19]   # DS3231 ka time
    now = current_time()

    db = open_database()
    changed_slots = []

    for index in range(SLOT_COUNT):
        slot_id = index + 1
        new_value = 1 if int(states[index]) else 0

        old_row = db.execute("SELECT occupied FROM slots WHERE id = ?", (slot_id,)).fetchone()
        old_value = old_row["occupied"]

        db.execute(
            "UPDATE slots SET occupied = ?, updated_at = ? WHERE id = ?",
            (new_value, time_to_text(now), slot_id),
        )

        # Sirf tab record banao jab halat badli ho
        if old_value != new_value:
            changed_slots.append(slot_id)
            db.execute(
                "INSERT INTO events (slot_id, occupied, device_time, received_at) VALUES (?, ?, ?, ?)",
                (slot_id, new_value, device_time, time_to_text(now)),
            )

            # Gaadi aayi hai to booking ko "arrived" mark karo
            if new_value == 1:
                window_start = now + timedelta(minutes=RESERVE_BEFORE_MINUTES)
                db.execute(
                    "UPDATE bookings SET arrived = 1 "
                    "WHERE slot_id = ? AND status = 'active' AND start <= ? AND end >= ?",
                    (slot_id, time_to_text(window_start), time_to_text(now)),
                )

    db.commit()
    db.close()

    return jsonify({"ok": True, "changed": changed_slots})


# ------------------------------------------------------------
# Route 6: aane-jaane ka record dekhne ke liye (demo me kaam aata hai)
# ------------------------------------------------------------
@app.route("/api/events")
def get_events():
    db = open_database()
    rows = db.execute(
        "SELECT slot_id, occupied, device_time, received_at FROM events ORDER BY id DESC LIMIT 30"
    ).fetchall()
    db.close()

    result = []
    for row in rows:
        result.append(dict(row))

    return jsonify({"events": result})


# ------------------------------------------------------------
# Program yahan se shuru hota hai
# ------------------------------------------------------------
create_tables()

if __name__ == "__main__":
    print("")
    print("ParkSmart chal raha hai.")
    print("Browser me ye kholo:  http://127.0.0.1:5000")
    print("Band karne ke liye is window me Ctrl + C dabao.")
    print("")
    app.run(host="0.0.0.0", port=5000)
