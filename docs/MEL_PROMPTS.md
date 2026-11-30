# Mel prompt pack

Paste these into Mel (openmel.dev) inside this repo. The master context
prompt comes first in a fresh session; the extension prompts build on the
working code during the build window.

## Master context prompt

```
This repo is Evidence Sentinel: an ESP32 sentinel robot whose actions are
proposed by an LLM agent and gated by a deterministic Python Governor
against live sensor evidence (HC-SR04 ultrasonic, DHT temperature/
humidity, 3 LEDs). Firmware is a single Arduino sketch with NO external
libraries, speaking JSON lines over USB serial at 115200. The Python
bridge in bridge/ has serial_link.py (real link + simulator), governor.py
(policy + JSONL decision log + replay), agent.py (LLM loop, keyword
fallback, scripted demo), main.py (CLI). Read README.md, then confirm the
architecture back to me in 5 lines before changing anything. Rules: the
agent must never bypass the Governor; the firmware must stay dependency-
free; every Governor decision must stay logged with its evidence.
```

## Extension prompts (pick what the challenge reveal rewards)

Add a servo sweep action end to end:

```
Add a "sweep" action: firmware drives a servo on GPIO 13 (use the ESP32
ledc PWM peripheral, no libraries) panning the ultrasonic sensor across
a requested angle range; the bridge gains a sweep action that the
Governor allows only when evidence is fresh, and agent.py exposes it as
an LLM tool and a keyword command. Update the decision log format only
additively. Show me the diff plan first.
```

Add a camera cross-check:

```
Add an optional second evidence channel: a laptop webcam frame analyzed
locally (simple motion/brightness change is fine) published into the
same telemetry shape. The Governor's ALL CLEAR rule must require BOTH
range >= 20 cm AND no motion detected in the last 2 seconds. Keep the
camera optional: absent camera, behavior is unchanged.
```

Build the judging dashboard:

```
Create a small local web dashboard (single-file HTML + a tiny Python
http server in bridge/) that shows live telemetry, the LED state, and
the decision log streaming: ALLOW in green, DENY in red with reasons.
Read-only; it must not be able to send commands.
```

Tighten the policy:

```
Add a Governor rule: three denied ALL CLEAR attempts within 60 seconds
lock out green requests for 30 seconds and force the warn pattern, with
the lockout itself logged. Add the rule to the policy list in README.md
and cover it in the scripted demo as an optional beat.
```

## Recovery prompts

```
The ESP32 enumerates but no telemetry arrives. Walk me through the
three most likely causes (baud mismatch, wrong board port, DHT read
blocking) with one discriminating test each, fastest first.
```

```
pyserial raises SerialException on open. Give me the exact commands to
identify the right port on this OS and check for permission problems.
```
