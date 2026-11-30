// Evidence Sentinel - ESP32 firmware
// Sensors: HC-SR04 ultrasonic (water/range evidence), DHT11/DHT22
// (temperature/humidity), soil moisture probe (ground saturation),
// MQ-series analog gas sensor (smoke / combustible gas / CO proxy).
// Actuators: green / yellow / red LEDs, SG90 servo (pans the ultrasonic), piezo buzzer
// Link: USB serial, 115200 baud, JSON lines in both directions.
//
// NO external libraries required. DHT single-wire protocol, HC-SR04 timing,
// and servo pulses are implemented directly, so this compiles with a bare
// ESP32 board install on any core version.
//
// Host -> device commands (one JSON object per line):
//   {"cmd":"set_led","color":"green|yellow|red","state":0|1}
//   {"cmd":"pattern","name":"off|alarm|warn"}   alarm = blink red + buzzer, warn = blink yellow
//   {"cmd":"servo","angle":0..180}             point the sensor turret
//   {"cmd":"sweep"}                            scan 15..165 deg, emits one "scan" line per step
//   {"cmd":"read"}                             reply with one telemetry line now
//   {"cmd":"ping"}                             reply {"type":"pong"}
//
// Device -> host:
//   {"type":"telemetry","distance_cm":12.3,"temp_c":24.5,"humidity":41.0,"dht_ok":1,"servo_angle":90,"seq":17}
//   {"type":"scan","angle":75,"distance_cm":33.0}
//   {"type":"ack",...} / {"type":"pong"}
// distance_cm is -1 when the ultrasonic gets no echo (out of range / no target).

#include <Arduino.h>

// ---------- Pin map ----------
#define TRIG_PIN   5
#define ECHO_PIN   18
#define DHT_PIN    4
#define LED_GREEN  25
#define LED_YELLOW 26
#define LED_RED    27
#define SERVO_PIN  13
#define BUZZER_PIN 32
#define SOIL_PIN   34   // soil moisture AO (input-only ADC1 pin)
#define GAS_PIN    35   // gas sensor AO via 1k/2k divider (input-only ADC1 pin)

// DHT sensor type: 11 or 22. The Inland Super Learning Kit ships a DHT11.
#define DHT_TYPE 11

#define TELEMETRY_MS 500
#define DHT_MIN_MS   2100   // DHT22 needs ~2s between reads; DHT11 ~1s

// ---------- Ultrasonic ----------
float readDistanceCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  unsigned long us = pulseIn(ECHO_PIN, HIGH, 30000UL);  // 30 ms timeout ~ 5 m
  if (us == 0) return -1.0f;
  return us / 58.0f;
}

// ---------- DHT (dependency-free) ----------
bool readDHT(float &humidity, float &tempC) {
  uint8_t data[5] = {0, 0, 0, 0, 0};

  pinMode(DHT_PIN, OUTPUT);
  digitalWrite(DHT_PIN, LOW);
  delay(DHT_TYPE == 11 ? 18 : 2);          // start signal
  digitalWrite(DHT_PIN, HIGH);
  delayMicroseconds(30);
  pinMode(DHT_PIN, INPUT);

  unsigned long t = micros();
  while (digitalRead(DHT_PIN) == LOW)  { if (micros() - t > 200) return false; }
  t = micros();
  while (digitalRead(DHT_PIN) == HIGH) { if (micros() - t > 200) return false; }

  for (int i = 0; i < 40; i++) {
    t = micros();
    while (digitalRead(DHT_PIN) == LOW)  { if (micros() - t > 200) return false; }
    unsigned long start = micros();
    t = micros();
    while (digitalRead(DHT_PIN) == HIGH) { if (micros() - t > 200) return false; }
    if ((micros() - start) > 40) data[i / 8] |= (1 << (7 - (i % 8)));
  }

  if (data[4] != ((data[0] + data[1] + data[2] + data[3]) & 0xFF)) return false;

  if (DHT_TYPE == 11) {
    humidity = data[0];
    tempC    = data[2];
  } else {
    humidity = ((data[0] << 8) | data[1]) * 0.1f;
    tempC    = (((data[2] & 0x7F) << 8) | data[3]) * 0.1f;
    if (data[2] & 0x80) tempC = -tempC;
  }
  return true;
}

// ---------- Servo (manual pulses, core-version proof) ----------
int servoAngle = 90;
unsigned long servoLastPulse = 0;

void servoSetAngle(int angle) {
  if (angle < 0) angle = 0;
  if (angle > 180) angle = 180;
  servoAngle = angle;
}

void servoTick() {
  unsigned long now = micros();
  if (now - servoLastPulse < 20000UL) return;   // 50 Hz refresh
  servoLastPulse = now;
  int pulseUs = 500 + (servoAngle * 1900) / 180;  // 500..2400 us
  digitalWrite(SERVO_PIN, HIGH);
  delayMicroseconds(pulseUs);
  digitalWrite(SERVO_PIN, LOW);
}

// ---------- LEDs, buzzer, patterns ----------
int  patternMode = 0;  // 0 = off (manual LED control), 1 = alarm, 2 = warn
unsigned long patternStart = 0;

void setLed(int pin, int state) { digitalWrite(pin, state ? HIGH : LOW); }

void applyPattern() {
  if (patternMode == 0) return;
  bool on = ((millis() - patternStart) % 500) < 250;  // 2 Hz blink
  if (patternMode == 1) {
    setLed(LED_RED, on); setLed(LED_YELLOW, 0);
    if (on) tone(BUZZER_PIN, 2000); else noTone(BUZZER_PIN);
  }
  if (patternMode == 2) { setLed(LED_YELLOW, on); setLed(LED_RED, 0); }
}

// ---------- Minimal JSON field extraction (flat objects only) ----------
bool jsonGetString(const String &s, const char *key, String &out) {
  String pat = String("\"") + key + "\"";
  int i = s.indexOf(pat);
  if (i < 0) return false;
  int colon = s.indexOf(':', i + pat.length());
  if (colon < 0) return false;
  int q1 = s.indexOf('"', colon);
  if (q1 < 0) return false;
  int q2 = s.indexOf('"', q1 + 1);
  if (q2 < 0) return false;
  out = s.substring(q1 + 1, q2);
  return true;
}

bool jsonGetInt(const String &s, const char *key, long &out) {
  String pat = String("\"") + key + "\"";
  int i = s.indexOf(pat);
  if (i < 0) return false;
  int colon = s.indexOf(':', i + pat.length());
  if (colon < 0) return false;
  int j = colon + 1;
  while (j < (int)s.length() && (s[j] == ' ')) j++;
  int k = j;
  if (k < (int)s.length() && s[k] == '-') k++;
  while (k < (int)s.length() && isDigit(s[k])) k++;
  if (k == j) return false;
  out = s.substring(j, k).toInt();
  return true;
}

// ---------- Analog evidence (soil moisture, gas) ----------
int readAnalogAvg(int pin) {
  long sum = 0;
  for (int i = 0; i < 8; i++) { sum += analogRead(pin); delayMicroseconds(200); }
  return (int)(sum / 8);
}

// ---------- Telemetry state ----------
float lastDistance = -1.0f;
float lastTemp = 0.0f, lastHum = 0.0f;
bool  dhtOk = false;
unsigned long lastDhtMs = 0, lastTelemetryMs = 0;
unsigned long seq = 0;

void sendTelemetry() {
  lastDistance = readDistanceCm();
  Serial.print("{\"type\":\"telemetry\",\"distance_cm\":");
  Serial.print(lastDistance, 1);
  Serial.print(",\"temp_c\":");
  Serial.print(lastTemp, 1);
  Serial.print(",\"humidity\":");
  Serial.print(lastHum, 1);
  Serial.print(",\"dht_ok\":");
  Serial.print(dhtOk ? 1 : 0);
  Serial.print(",\"soil_raw\":");
  Serial.print(readAnalogAvg(SOIL_PIN));
  Serial.print(",\"gas_raw\":");
  Serial.print(readAnalogAvg(GAS_PIN));
  Serial.print(",\"servo_angle\":");
  Serial.print(servoAngle);
  Serial.print(",\"seq\":");
  Serial.print(++seq);
  Serial.println("}");
}

void doSweep() {
  // Pan the turret and report range at each step. Blocking for ~2.5 s;
  // telemetry resumes when the sweep finishes.
  for (int a = 15; a <= 165; a += 15) {
    servoSetAngle(a);
    unsigned long t0 = millis();
    while (millis() - t0 < 220) servoTick();   // let the servo settle
    float d = readDistanceCm();
    Serial.print("{\"type\":\"scan\",\"angle\":");
    Serial.print(a);
    Serial.print(",\"distance_cm\":");
    Serial.print(d, 1);
    Serial.println("}");
  }
  servoSetAngle(90);
  Serial.println("{\"type\":\"ack\",\"cmd\":\"sweep\",\"ok\":1}");
}

void handleCommand(const String &line) {
  String cmd;
  if (!jsonGetString(line, "cmd", cmd)) return;

  if (cmd == "ping") {
    Serial.println("{\"type\":\"pong\"}");
  } else if (cmd == "read") {
    sendTelemetry();
  } else if (cmd == "servo") {
    long angle = 90;
    jsonGetInt(line, "angle", angle);
    servoSetAngle((int)angle);
    Serial.print("{\"type\":\"ack\",\"cmd\":\"servo\",\"angle\":");
    Serial.print(servoAngle);
    Serial.println(",\"ok\":1}");
  } else if (cmd == "sweep") {
    doSweep();
  } else if (cmd == "set_led") {
    String color; long state = 0;
    if (!jsonGetString(line, "color", color)) return;
    jsonGetInt(line, "state", state);
    patternMode = 0;  // manual LED control cancels patterns
    noTone(BUZZER_PIN);
    int pin = (color == "green") ? LED_GREEN : (color == "yellow") ? LED_YELLOW : LED_RED;
    setLed(pin, (int)state);
    Serial.print("{\"type\":\"ack\",\"cmd\":\"set_led\",\"color\":\"");
    Serial.print(color);
    Serial.print("\",\"state\":");
    Serial.print(state);
    Serial.println(",\"ok\":1}");
  } else if (cmd == "pattern") {
    String name;
    if (!jsonGetString(line, "name", name)) return;
    if (name == "alarm")      { patternMode = 1; patternStart = millis(); }
    else if (name == "warn")  { patternMode = 2; patternStart = millis(); }
    else                      { patternMode = 0; noTone(BUZZER_PIN); setLed(LED_RED, 0); setLed(LED_YELLOW, 0); }
    Serial.print("{\"type\":\"ack\",\"cmd\":\"pattern\",\"name\":\"");
    Serial.print(name);
    Serial.println("\",\"ok\":1}");
  }
}

// ---------- Setup / loop ----------
void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(LED_GREEN, OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_RED, OUTPUT);
  pinMode(SERVO_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  setLed(LED_GREEN, 0); setLed(LED_YELLOW, 0); setLed(LED_RED, 0);
  servoSetAngle(90);
  // Power-on self test: chase the LEDs once so wiring faults are visible.
  setLed(LED_GREEN, 1); delay(150); setLed(LED_GREEN, 0);
  setLed(LED_YELLOW, 1); delay(150); setLed(LED_YELLOW, 0);
  setLed(LED_RED, 1); delay(150); setLed(LED_RED, 0);
  Serial.println("{\"type\":\"boot\",\"device\":\"evidence-sentinel\"}");
}

String rxBuf;

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') { handleCommand(rxBuf); rxBuf = ""; }
    else if (c != '\r' && rxBuf.length() < 256) rxBuf += c;
  }

  servoTick();
  unsigned long now = millis();
  if (now - lastDhtMs >= DHT_MIN_MS) {
    float h, t;
    if (readDHT(h, t)) { lastHum = h; lastTemp = t; dhtOk = true; }
    else dhtOk = false;
    lastDhtMs = now;
  }
  if (now - lastTelemetryMs >= TELEMETRY_MS) {
    sendTelemetry();
    lastTelemetryMs = now;
  }
  applyPattern();
}
