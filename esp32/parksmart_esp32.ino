/*
  ParkSmart - ESP32 sensor controller

  Ye code kya karta hai:
    1. 6 parking slots ke sensors padhta hai (LOW = gaadi khadi hai)
    2. RTC clock se exact time leta hai
    3. Jab bhi koi slot badalta hai (khali <-> bhara), server ko bhejta hai
    4. Har 30 second me bhi ek baar status bhejta hai

  Wokwi me sensor ki jagah slide switch lagao:
    Switch ON  = slot me gaadi hai
    Switch OFF = slot khali
*/

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <RTClib.h>


// ------------------------------------------------------------
// Settings
// ------------------------------------------------------------
const char* WIFI_NAME = "Wokwi-GUEST";
const char* WIFI_PASSWORD = "";

// Apna server address aur secret key yahan daalo
const char* SERVER_URL = "https://YOURNAME.pythonanywhere.com/api/update";
const char* API_KEY = "change-me-123";


// ------------------------------------------------------------
// Pins
// ------------------------------------------------------------
const int SLOT_COUNT = 6;
const int SENSOR_PINS[6] = {13, 14, 25, 26, 27, 32};   // slot 1 se slot 6
const int LED_PIN = 2;


// ------------------------------------------------------------
// Variables
// ------------------------------------------------------------
RTC_DS3231 rtc;

int confirmedState[6];        // pakka status (0 = khali, 1 = gaadi)
int lastReading[6];           // pichli baar kya padha
int sameReadingCount[6];      // kitni baar lagatar same padha

const int READINGS_NEEDED = 5;
const unsigned long HEARTBEAT_TIME = 30000;    // 30 second
const unsigned long WIFI_RETRY_TIME = 20000;   // WiFi 20 second me na jude to dobara koshish
const unsigned long SEND_RETRY_TIME = 5000;    // bhejna fail ho to 5 second baad dobara

unsigned long lastSendTime = 0;      // last baar kab safal bheja
unsigned long lastSendAttempt = 0;   // last baar kab koshish ki
unsigned long lastWifiTry = 0;
bool wifiWasConnected = false;
bool sendPending = true;             // true = server ko status bhejna baaki hai


// ------------------------------------------------------------
// Ek slot ka sensor padho. Gaadi ho to 1, nahi to 0.
// ------------------------------------------------------------
int readSlot(int slotIndex) {
  int pinValue = digitalRead(SENSOR_PINS[slotIndex]);

  if (pinValue == LOW) {
    return 1;
  } else {
    return 0;
  }
}


// ------------------------------------------------------------
// RTC se time lekar text banao: "2026-12-21 14:30:05"
// ------------------------------------------------------------
String getTimeText() {
  DateTime now = rtc.now();
  char text[20];

  snprintf(text, sizeof(text), "%04d-%02d-%02d %02d:%02d:%02d",
           now.year(), now.month(), now.day(),
           now.hour(), now.minute(), now.second());

  return String(text);
}


// ------------------------------------------------------------
// WiFi shuru karo (ruke bina, ye turant wapas aa jata hai)
// ------------------------------------------------------------
void startWiFi() {
  Serial.println("WiFi shuru kar raha hu...");
  WiFi.begin(WIFI_NAME, WIFI_PASSWORD, 6);
  lastWifiTry = millis();
}


// ------------------------------------------------------------
// WiFi ki halat check karo. Loop me baar-baar bulaya jata hai.
// ------------------------------------------------------------
void checkWiFi() {
  bool connected = (WiFi.status() == WL_CONNECTED);

  if (connected && !wifiWasConnected) {
    Serial.println("WiFi juda gaya!");
    sendPending = true;   // judte hi status bhej do
  }

  if (!connected && wifiWasConnected) {
    Serial.println("WiFi toot gaya");
  }

  wifiWasConnected = connected;

  // Nahi juda aur 20 second ho gaye to dobara koshish
  if (!connected && millis() - lastWifiTry >= WIFI_RETRY_TIME) {
    Serial.print("WiFi nahi juda, status number = ");
    Serial.println(WiFi.status());
    startWiFi();
  }
}


// ------------------------------------------------------------
// Server ko 6 slots ka status bhejo
// Return: true agar server ne OK bola
// ------------------------------------------------------------
bool sendStatusToServer() {
  if (WiFi.status() != WL_CONNECTED) {
    return false;
  }

  // JSON banao, jaise: {"states":[0,1,0,0,0,0],"ts":"2026-12-21 14:30:05"}
  String json = "{\"states\":[";
  for (int i = 0; i < SLOT_COUNT; i++) {
    json = json + String(confirmedState[i]);
    if (i < SLOT_COUNT - 1) {
      json = json + ",";
    }
  }
  json = json + "],\"ts\":\"" + getTimeText() + "\"}";

  WiFiClientSecure client;
  client.setInsecure();   // demo ke liye certificate check band

  HTTPClient http;
  http.setTimeout(10000);
  http.begin(client, SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);

  digitalWrite(LED_PIN, HIGH);
  int replyCode = http.POST(json);
  digitalWrite(LED_PIN, LOW);

  Serial.print("Bheja: ");
  Serial.print(json);
  Serial.print("  Jawab: ");
  Serial.println(replyCode);

  http.end();

  return (replyCode == 200);
}


// ------------------------------------------------------------
// setup() - chalu hote hi ek baar chalta hai
// ------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);

  for (int i = 0; i < SLOT_COUNT; i++) {
    pinMode(SENSOR_PINS[i], INPUT_PULLUP);
  }

  // RTC chalu karo (SDA = 21, SCL = 22)
  Wire.begin(21, 22);
  if (!rtc.begin()) {
    Serial.println("RTC nahi mila! Wiring check karo.");
  }
  if (rtc.lostPower() || rtc.now().year() < 2024) {
    rtc.adjust(DateTime(F(__DATE__), F(__TIME__)));
  }

  // Shuruaati status padho
  for (int i = 0; i < SLOT_COUNT; i++) {
    int reading = readSlot(i);
    confirmedState[i] = reading;
    lastReading[i] = reading;
    sameReadingCount[i] = READINGS_NEEDED;
  }

  startWiFi();
}


// ------------------------------------------------------------
// loop() - baar-baar chalta rehta hai
// ------------------------------------------------------------
void loop() {
  // 1. Sab switches/sensors padho
  for (int i = 0; i < SLOT_COUNT; i++) {
    int reading = readSlot(i);

    if (reading == lastReading[i]) {
      if (sameReadingCount[i] < 100) {
        sameReadingCount[i] = sameReadingCount[i] + 1;
      }
    } else {
      lastReading[i] = reading;
      sameReadingCount[i] = 1;
    }

    // Reading pakki ho gayi aur status badla hai
    if (sameReadingCount[i] >= READINGS_NEEDED && confirmedState[i] != reading) {
      confirmedState[i] = reading;
      sendPending = true;

      Serial.print("Slot ");
      Serial.print(i + 1);
      if (reading == 1) {
        Serial.println(" -> BHARA (occupied)");
      } else {
        Serial.println(" -> KHALI (free)");
      }
    }
  }

  // 2. WiFi ki dekhbhal
  checkWiFi();

  // 3. 30 second ho gaye to heartbeat bhi bhejna hai
  if (millis() - lastSendTime >= HEARTBEAT_TIME) {
    sendPending = true;
  }

  // 4. Bhejna baaki hai aur WiFi juda hai to bhejo
  if (sendPending && WiFi.status() == WL_CONNECTED) {
    if (millis() - lastSendAttempt >= SEND_RETRY_TIME) {
      lastSendAttempt = millis();

      if (sendStatusToServer()) {
        sendPending = false;
        lastSendTime = millis();
      }
    }
  }

  delay(100);
}
