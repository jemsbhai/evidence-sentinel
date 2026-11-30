# Wiring diagram (complete build)

ESP32 Type-C dev board (WROOM-32). Two power rails: **5V** from the
board's 5V/VIN pin (USB power) and **3V3** from the board's 3.3V pin.
All grounds are common: tie every GND below to any ESP32 GND pin or a
breadboard ground rail fed from one.

| Device | Pin on device | Connects to |
|---|---|---|
| HC-SR04 ultrasonic | VCC | 5V |
| | GND | GND |
| | TRIG | GPIO 5 |
| | ECHO | GPIO 18 (divider below) |
| DHT11 module | + / VCC | 3V3 |
| | - / GND | GND |
| | OUT / DATA | GPIO 4 |
| Soil moisture module | VCC | 3V3 (never 5V: keeps AO under 3.3V) |
| | GND | GND |
| | AO | GPIO 34 |
| | DO | leave unconnected |
| Gas sensor (MQ series) | VCC | 5V (heater needs 5V) |
| | GND | GND |
| | AO | 1k resistor, then GPIO 35 (divider below) |
| | DO | leave unconnected |
| SG90 servo | red | 5V |
| | brown/black | GND |
| | orange/yellow | GPIO 13 |
| LED green | anode (long leg) | GPIO 25 via 220 ohm |
| | cathode (short leg) | GND |
| LED yellow | anode | GPIO 26 via 220 ohm |
| | cathode | GND |
| LED red | anode | GPIO 27 via 220 ohm |
| | cathode | GND |
| Piezo buzzer | + (longer leg / marked) | GPIO 32 |
| | - | GND |

## Voltage dividers (protect the 3.3V inputs)

- **HC-SR04 ECHO** outputs 5V: ECHO -> 1k -> GPIO 18, and GPIO 18 ->
  2k -> GND. Fine to skip for a one-afternoon demo; correct long-term.
- **Gas AO** can swing toward 5V: AO -> 1k -> GPIO 35, and GPIO 35 ->
  2k -> GND. Do this one: gas events are exactly when AO swings high.
- **Soil AO** needs no divider because the module runs on 3V3.
- GPIO 34/35 are input-only ADC1 pins: analog sensors only, which is
  exactly what they are used for here.

## Power notes

- The gas sensor heater (~150 mA) and the servo (peaks ~500 mA moving)
  both hang off the 5V rail. A laptop USB port usually copes. If the
  ESP32 resets when the servo moves, power the servo from the learning
  kit's power supply module instead, grounds still common.
- **Gas sensor warm-up is real:** MQ sensors drift for the first 2-3
  minutes after power-on and need far longer for full accuracy. Plug
  it in first, wire everything else while it warms up, and treat its
  readings as relative (rise over the clean-air baseline), which is
  exactly how the Governor uses them.
- Soil probe: the two prongs go in soil or a wet sponge. It reads LOW
  when wet (dry air ~2500-3000 counts, saturated ~1200-1600).

## Demo staging

- Ultrasonic aimed at a vertical gauge board ~85 cm away (passable
  street); slide to ~45 cm for ~55 cm of floodwater.
- Soil prongs in a dry sponge; dip into a cup of water (or wet the
  sponge) for the saturation beat.
- Gas: an unlit lighter or hand-sanitizer vapor near the sensor raises
  the reading. Never an open flame near the board.
