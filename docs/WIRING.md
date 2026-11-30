# Wiring diagram (complete build)

Board: **Inland ESP32-WROOM Core Board with USB-C** (Micro Center
704601), a 30-pin DOIT DevKit V1 layout. The silkscreen labels are the
"D" numbers below (D34 on the board = GPIO 34 in code). If any label
on the physical board differs from this map, the silkscreen wins.

## Board map (metal antenna can at the TOP, USB-C at the BOTTOM)

```
        LEFT row                 RIGHT row
  EN    (reset, no wire)         D23
  VP    (no wire)                D22
  VN    (no wire)                TX0   (no wire)
  D34   <- soil moisture AO      RX0   (no wire)
  D35   <- gas AO (divider)      D21   (no wire)
  D32   -> buzzer +              D19   (no wire)
  D33   (no wire)                D18   <- HC-SR04 ECHO (divider)
  D25   -> green LED             D5    -> HC-SR04 TRIG
  D26   -> yellow LED            TX2   (no wire)
  D27   -> red LED               RX2   (no wire)
  D14   (no wire)                D4    <- DHT11 DATA
  D12   (no wire)                D2    (no wire)
  D13   -> servo signal          D15   (no wire)
  GND   -> ground rail           GND   -> ground rail
  VIN   -> 5V rail (see below)   3V3   -> 3.3V rail
```

Power: when the board runs off USB-C, the **VIN pin is your 5V
source** (about 4.7-5V) for the HC-SR04, servo, and gas sensor. The
**3V3 pin is the 3.3V source** for the DHT11 and the soil module.
Run one jumper from a GND pin to each breadboard ground rail and tie
every device ground to a rail. Feed the breadboard's + rail from VIN
(5V devices) and use loose jumpers from 3V3 for the two 3.3V devices,
or use the second + rail for 3V3 if your breadboard has split rails.

## Connections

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
