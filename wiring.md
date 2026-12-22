# Wiring (Wokwi simulation)

| Part | Pin | ESP32 |
|---|---|---|
| Slot 1 switch | middle pin | GPIO13 |
| Slot 2 switch | middle pin | GPIO14 |
| Slot 3 switch | middle pin | GPIO25 |
| Slot 4 switch | middle pin | GPIO26 |
| Slot 5 switch | middle pin | GPIO27 |
| Slot 6 switch | middle pin | GPIO32 |
| Every switch | one side pin | GND |
| RTC | SDA / SCL | GPIO21 / GPIO22 |
| RTC | VCC / GND | 3V3 / GND |

Switch ON = GPIO LOW = vehicle present (slot occupied).

Wokwi has no DS3231 part, so a DS1307 RTC is used as a stand-in (both use I2C address 0x68).
On real hardware, a DS3231 module connects to the same pins and the same code works.
The slide switches stand in for IR obstacle sensors (OUT pin goes LOW when a vehicle is detected).
