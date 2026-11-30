# Storm mode spec (implement this in Mel during the build window)

Challenge: "Help South Florida find answers and act faster." Reframe
Evidence Sentinel as a storm-season street sentinel. A tested reference
implementation exists on the `storm-mode` branch; if time runs short,
`git checkout storm-mode` and continue from there.

## Changes

1. **bridge/governor.py**
   - Add constants: SENSOR_MOUNT_CM = 100.0, MAX_WATER_CM = 20.0,
     MAX_HEAT_INDEX_C = 41.0.
   - Add `heat_index_c(temp_c, humidity)` (Rothfusz regression, C in/out,
     fall back to temp_c when humidity is missing) and
     `water_depth_cm(distance_cm)` = max(0, mount - distance), None when
     the reading is invalid.
   - In the ALL CLEAR (green) evaluation, in this order: deny when range
     is unknown; deny when water depth > 20 cm ("water N cm deep over
     the street"); keep the 20 cm obstacle rule; deny when heat index >
     41 C ("heat index N C, air T C, humidity H%"); keep the sweep veto.
   - The ALLOW reason cites water depth, heat index, and range.

2. **bridge/agent.py**
   - Replace the SYSTEM prompt: resident-facing South Florida storm
     assistant; answers "is my street flooded?" and "is it safe to go
     home?"; must call get_status before answering safety questions;
     answers only from evidence; never declares safe unless the governor
     allows the all-clear; explains denials plainly; replies in the
     resident's language (English, Spanish, Haitian Creole).
   - get_status output also prints water depth and heat index.

3. **bridge/serial_link.py (SimLink only)**
   - Storm timeline: range ~85 cm (passable) except t = 10-32 s, when it
     reads ~45 cm (about 55 cm of water). Temp ~29-31 C, humidity
     68-78%. Sweep points follow the same phase.

4. **docs/DEMO.md**
   - Rewrite as the storm demo: sensor aimed at a gauge board ~85 cm
     away (= passable street); sliding it to ~45 cm is rising
     floodwater. Beats: status + sweep; all-clear DENIED at 55 cm of
     water; alarm allowed instantly; heat index as the second hazard;
     board back, all-clear ALLOWed; replay the log; close on Mel +
     Governor. Who it helps: residents deciding whether to drive
     through flooded streets or return to powerless, overheated homes,
     in the three languages South Florida speaks.

## Do not change

Firmware, the Governor's gate position (agent proposes, governor
decides), the decision log format (additive only), fail-safe rules.

## Addendum (15:49): soil moisture + gas sensor channels

Full wiring for everything is in docs/WIRING.md. Add:

5. **Firmware**: read two analog channels (8-sample average) and add
   `soil_raw` and `gas_raw` to every telemetry line. Soil AO on
   GPIO 34 (module powered at 3V3), gas AO on GPIO 35 via a 1k/2k
   divider (module powered at 5V).

6. **Governor**: two more ALL CLEAR vetoes.
   - Gas: track the clean-air rolling minimum of gas_raw; deny when
     the current reading exceeds it by 800 counts (generator exhaust /
     CO proxy). MQ sensors drift, so the rule is relative, never
     absolute.
   - Soil: deny when soil_raw < 1600 (saturated; these probes read LOW
     when wet) AND water depth is already over half the passable limit:
     saturated ground plus rising water floods fast.
   Status output prints soil_raw and gas_raw alongside the rest.

The story is now a triad for "is it safe to go home?": water over the
street (ultrasonic), heat in a powerless home (DHT11 heat index), and
air (gas/CO from generators, the third post-storm killer in Florida).
Soil saturation is the early-warning channel.
