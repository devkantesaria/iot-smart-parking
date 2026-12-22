# ParkSmart - IoT Smart Parking System

A smart parking system where an **ESP32** detects whether each parking slot is occupied and sends the data over the internet to a **Flask** backend. A website shows live slot status and lets users pre-book a slot.

- **Live website:** https://devk.pythonanywhere.com
- **ESP32 simulation (Wokwi):** https://wokwi.com/projects/484017436998413313

> Hardware status: the sensors are simulated in Wokwi (slide switches stand in for IR obstacle sensors, a DS1307 stands in for the DS3231 RTC). The firmware is written so that real sensors on the same pins need no code change.

## Architecture

```
Sensors (6 slots) --\
                     >--> ESP32 --WiFi/HTTPS POST--> Flask API + SQLite <--fetch-- Website
RTC clock (time) ---/        (C++/Arduino)           (Python)                    (HTML/CSS/JS)
```

## How it works

1. The ESP32 reads 6 slot sensors with debouncing (5 identical readings before a change is accepted).
2. On any change (and every 30 s as a heartbeat) it POSTs the slot states and an RTC timestamp to `/api/update`.
3. The backend stores the state and logs entry/exit events.
4. The website polls `/api/slots` every 5 seconds and shows live status.

### Slot status logic

| Status | Meaning |
|---|---|
| Occupied | Sensor detects a vehicle |
| Reserved | A booking is active, vehicle has not arrived yet |
| Available | No sensor detection and no active booking |

- Double bookings for the same slot and time are rejected (HTTP 409).
- If the vehicle does not arrive within 15 minutes of the booking start, the booking expires.
- When the sensor detects a vehicle during a booking, the booking is marked as arrived.

## Tech stack

| Layer | Tech |
|---|---|
| Firmware | C++ (Arduino framework) on ESP32, RTClib, HTTPClient |
| Backend | Python, Flask, SQLite |
| Frontend | HTML, CSS, JavaScript |
| Hosting | PythonAnywhere (backend + website) |
| Simulation | Wokwi |

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/slots` | Live status of all slots |
| POST | `/api/book` | Create a booking |
| GET | `/api/bookings?phone=` | Booking history of a phone number |
| POST | `/api/update` | ESP32 sends sensor data (needs `X-API-Key` header) |
| GET | `/api/events` | Recent entry/exit events |
| GET | `/api/health` | Server check |

## Project structure

```
flask_app.py      Backend (Flask + SQLite)
frontend/         Website (index.html, style.css, app.js)
esp32/            Firmware, Wokwi diagram, wiring notes
```

## Run locally

```
pip install flask
python flask_app.py
```

Open http://127.0.0.1:5000

## Configuration

- Set your own secret with the `PARKSMART_API_KEY` environment variable and use the same value in `esp32/parksmart_esp32.ino`. The default `change-me-123` is a placeholder only.
- In the firmware, replace `YOURNAME` in `SERVER_URL` with your server address.

## Future work

- Replace the simulated switches with real IR or ultrasonic sensors on hardware
- Use a real DS3231 module
- Buzzer/LED indication for reserved slots
- Certificate validation on the ESP32 (currently disabled for the demo)
- Payments and user login

## Author

Dev Kantesaria
