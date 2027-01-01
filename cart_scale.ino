// Smart cart weight sensor: Arduino Uno + HX711 + load cell
// Library: "HX711" by Bogdan Necula (install from Library Manager)
//
// Wiring:  HX711 VCC -> 5V, GND -> GND, DT -> D3, SCK -> D2
//          Load cell wires -> HX711 E+, E-, A+, A- (colours vary, see your load cell sheet)
//
// Serial (115200 baud, send with "Newline" line ending):
//   T        = tare (set current weight to zero)
//   C500     = calibrate: put a known 500 g weight on the scale first, then send C500
// Output: "W:123.4" (grams) about 3 times a second

#include <HX711.h>
#include <EEPROM.h>

const int DT_PIN = 3;
const int SCK_PIN = 2;
const float DEFAULT_FACTOR = 420.0;   // only used until you calibrate once

HX711 scale;
float factor = DEFAULT_FACTOR;
String cmd = "";

void handleCommand(String c) {
  c.trim();
  if (c == "T") {
    scale.tare();
    Serial.println("TARED");
  } else if (c.startsWith("C")) {
    float known = c.substring(1).toFloat();
    if (known > 0) {
      scale.set_scale(1.0);
      float raw = scale.get_value(10);   // average reading minus the tare offset
      factor = raw / known;
      scale.set_scale(factor);
      EEPROM.put(0, factor);             // remembered after power off
      Serial.print("CAL:");
      Serial.println(factor, 2);
    }
  }
}

void setup() {
  Serial.begin(115200);
  scale.begin(DT_PIN, SCK_PIN);

  float saved;
  EEPROM.get(0, saved);
  if (!isnan(saved) && saved != 0.0 && fabs(saved) < 1000000.0) {
    factor = saved;
  }
  scale.set_scale(factor);
  delay(500);
  scale.tare();                          // cart must be EMPTY when the Arduino powers up
  Serial.println("READY");
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      handleCommand(cmd);
      cmd = "";
    } else if (c != '\r') {
      cmd += c;
    }
  }

  static unsigned long last = 0;
  if (millis() - last >= 200 && scale.is_ready()) {
    last = millis();
    float w = scale.get_units(3);
    Serial.print("W:");
    Serial.println(w, 1);
  }
}
