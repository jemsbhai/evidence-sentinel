# Wiring diagram (complete build)

Board: **Inland ESP32-WROOM Core Board with USB-C** (Micro Center
704601). It is a **38-pin** board, 19 pins per side, and the pin
labels are printed on the BACK (verified from the user's photo of the
actual board, 2026-11-30). The map below is the FRONT (component
side): flip the board like a page from the back view, keeping the
USB-C end at the TOP. Code uses GPIO numbers: IO34 on the board is
GPIO 34. Never wire CLK, CMD, SD0-SD3 (flash pins, GPIO 6-11).

## Board map (FRONT side, USB-C at the TOP)

```
        LEFT row                 RIGHT row
  CLK   (flash, no wire)         5V    -> 5V rail source
  SD0   (flash, no wire)         CMD   (flash, no wire)
  SD1   (flash, no wire)         SD3   (flash, no wire)
  IO15  (no wire)                SD2   (flash, no wire)
  IO2   (no wire)                IO13  -> servo signal
  IO0   (no wire)                GND   -> ground rail
  IO4   <- DHT11 DATA            IO12  (no wire)
  IO16  (no wire)                IO14  (no wire)
  IO17  (no wire)                IO27  -> red LED
  IO5   -> HC-SR04 TRIG          IO26  -> yellow LED
  IO18  <- HC-SR04 ECHO (div.)   IO25  -> green LED
  IO19  (no wire)                IO33  (no wire)
  GND   -> ground rail           IO32  -> buzzer +
  IO21  (no wire)                IO35  <- gas AO (divider)
  RXD0  (no wire)                IO34  <- soil moisture AO
  TXD0  (no wire)                SVN   (no wire)
  IO22  (no wire)                SVP   (no wire)
  IO23  (no wire)                EN    (no wire)
  GND   -> ground rail           3V3   -> 3.3V rail source
```

Counting anchors from the USB end, right row: 5V is 1st, IO13 is
5th, IO27/26/25 are 9th/10th/11th, IO32 is 13th, IO35 is 14th, IO34
is 15th, 3V3 is last (19th). Left row: IO4 is 7th, IO5 is 10th,
IO18 is 11th.

Power: the pin labeled **5V** (top of the right row, next to the
USB end) is the 5V source when the board runs off USB-C: feed the
HC-SR04, the servo, and the gas sensor from it. The **3V3** pin
(bottom of the right row) is the 3.3V source for the DHT11 and the
soil module. Run one jumper from any GND pin to the breadboard
ground rail and tie every device ground to that rail.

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
