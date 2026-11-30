# Evidence Sentinel

**Evidence, not authority.** An LLM agent operates a small sentinel robot,
but it cannot act on its own say-so. Every action it proposes is checked by
a deterministic **Governor** against live sensor evidence before anything
reaches the hardware. Actions that contradict the evidence are denied, with
the reason, and every decision is written to an auditable log that can be
replayed.

Built for the IEEE YP Miami x Mel AI & Robotics Hackathon (Nov 30, 2026).
**Mel is the development core**: the stack is built and extended live in
a Mel session (see docs/MEL_WORKFLOW.md), and the Mel transcript is part
of the judged work product.

## The demo in one paragraph

Challenge framing (IEEE YP Miami x Mel, Nov 30, 2026: "Help South
Florida find answers and act faster"): the sentinel is a storm-season
street gauge. The ultrasonic watches water depth over a street, the DHT
watches the heat index that makes powerless homes lethal, and a
resident-facing agent answers "is my street flooded?" and "is it safe
to go home?" in English, Spanish, or Haitian Creole. It cannot answer
"safe" on its own say-so: the Governor denies the all-clear while the
gauge reads more than 20 cm of water or the heat index sits in the
danger band. The full judging script is docs/DEMO.md. The generic
governed-execution story below is the same system with the storm
thresholds read as obstacle rules.

The sentinel reports distance (ultrasonic), temperature, and humidity. Ask
the agent for ALL CLEAR while a hand is 10 cm from the sensor and the
Governor denies it: the evidence says the path is blocked. The alarm, the
fail-safe direction, is always allowed. Clear the obstacle and the same
ALL CLEAR request goes through. Nothing the model says overrides what the
sensors measured.

## Hardware (assumed kit)

| Part | Notes |
|---|---|
| ESP32 dev board | USB-C or micro-USB, CP210x/CH340 serial |
| HC-SR04 ultrasonic | range evidence |
| DHT11 or DHT22 | temperature / humidity evidence. Set `DHT_TYPE` in the firmware to match |
| LEDs: green, yellow, red + 220 ohm resistors | status and verdict display |
| SG90 servo | pans the ultrasonic turret |
| Piezo buzzer | audible alarm |
| Breadboard + jumper wires | |

### Wiring

| Signal | ESP32 pin |
|---|---|
| HC-SR04 TRIG | GPIO 5 |
| HC-SR04 ECHO | GPIO 18 (see warning below) |
| HC-SR04 VCC | 5V (VIN) |
| DHT data | GPIO 4 |
| LED green | GPIO 25 |
| LED yellow | GPIO 26 |
| LED red | GPIO 27 |
| Servo signal (orange) | GPIO 13 |
| Servo power (red) | 5V (VIN), ground (brown) to GND |
| Buzzer + | GPIO 32 |
| All grounds | GND |

**Servo power note:** an SG90 can draw enough current to brown out the
ESP32 on weak USB power. If the board resets when the servo moves, power
the servo from the learning kit's power supply module instead of the
ESP32's 5V pin (grounds must stay common).

**Warning:** the HC-SR04 is a 5 V sensor and its ECHO pin outputs 5 V,
above the ESP32's 3.3 V input limit. Use a voltage divider on ECHO
(1 kOhm + 2 kOhm to ground) for anything beyond a quick bench test.
On power-up the firmware chases green, yellow, red once, so wiring
faults are visible immediately.

## Layout

```
firmware/evidence_sentinel/   Arduino sketch, zero external libraries
bridge/serial_link.py         USB serial link + software twin (simulator)
bridge/governor.py            the policy gate + decision log + replay
bridge/agent.py               LLM loop, keyword fallback, scripted demo
bridge/main.py                CLI entry point
docs/MEL_PROMPTS.md           prompt pack for extending this with Mel
docs/DEMO.md                  the 3-minute judging demo script
```

## Quickstart

Flash the firmware (Arduino IDE: board "ESP32 Dev Module", or arduino-cli):

```
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/evidence_sentinel
arduino-cli upload  --fqbn esp32:esp32:esp32 -p /dev/ttyUSB0 firmware/evidence_sentinel
```

Run the bridge:

```
cd bridge
pip install -r requirements.txt
python3 main.py                  # interactive, auto-detects the board
python3 main.py --demo           # scripted demo on real hardware
python3 main.py --demo --simulate   # full demo with NO hardware (fallback)
python3 main.py --replay         # audit the decision log
```

For LLM mode set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` in the
environment. Without a key, interactive mode accepts keyword commands:
`status`, `all clear`, `alarm`, `warn`, `red on`, `green off`, `stop`.

## Governor policy (v1)

- Unknown actions are denied.
- Fail-safe actions (red LED, alarm pattern) are always allowed.
- Any other action requires fresh evidence (telemetry younger than 2 s).
- ALL CLEAR (green) requires distance >= 20 cm and temperature <= 35 C.
- A fresh sweep (under 15 s old) is also evidence: ALL CLEAR is denied
  if the sweep's closest point was under 20 cm, wherever it was.
- Servo moves must be within 0..180 degrees and need fresh evidence.
- No echo from the ultrasonic (distance = -1) is treated as *unknown*,
  never as *clear*: green is denied.

Thresholds are constants at the top of `bridge/governor.py`.

## Why this shape

Language models are persuasive and sometimes wrong. Physical systems
should not move on persuasion. The Governor is small, deterministic, and
boring on purpose: it is the part of the system you can verify. The agent
supplies intent; the sensors supply evidence; the Governor reconciles
them, and the log proves what happened. This is the governed-execution
pattern from the Pollard project, miniaturized for a 75-minute build.
