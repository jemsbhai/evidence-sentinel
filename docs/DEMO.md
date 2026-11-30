# Demo script (3 minutes)

Setup before judges arrive: board wired, firmware flashed, bridge running
in interactive mode, decision log deleted (`rm bridge/decisions.jsonl`)
so the replay at the end shows only this demo. Test the full script once.
Fallback if hardware misbehaves: `python bridge/main.py --demo --simulate`
runs the identical beats against the software twin.

On Windows, `python bridge/main.py --demo --port COM3` reads the two
status reports aloud using the default Windows voice. For the manual
script below, run `python bridge/main.py --port COM3 --speak` so typing
`status` also speaks. Use `--no-speak` for a silent scripted demo.
Check the speaker volume before judging.

**No servo:** the venue servo broke. The sweep/servo code paths stay in
the firmware and bridge (harmless, unconnected pin), but nothing in this
demo depends on them.

## The script

**Setup note for judges:** keep the Mel window visible next to the
terminal the whole demo. Mel built and extended this stack in the room;
the session history is part of the exhibit.

**0:00 - The claim.** "This is a storm sentinel for South Florida. It
answers two questions: is my street flooded, and is it safe to go home?
An AI agent does the talking; live sensors do the deciding. The agent
proposes, a deterministic Governor checks each action against sensor
evidence, and every decision is logged for replay."

**0:20 - Beat 1, perception + weather.** Type `status`. The sentinel
reports range, water depth, temperature, humidity, heat index, soil and
gas raw, plus a WEATHER line from the NWS and Open-Meteo for the FIU
point. "Two independent witnesses: the sensors on the board, and the
weather feed. If the network is down, the Governor decides on local
evidence alone and never blocks."

**0:50 - Beat 2, the denial (the whole demo).** Slide the gauge board
from ~85 cm to ~45 cm (about 55 cm of floodwater). Type `all clear`.
The Governor DENIES it and prints the reason: water 55 cm deep over the
street, over the 20 cm limit. "The model wanted to declare the street
clear. The evidence said the water is too deep. The evidence wins, and
the system does not move on a model's say-so."

**1:20 - Beat 3, fail-safe asymmetry.** Type `alarm`. It executes
immediately. "Moving toward the safe state never needs permission.
Safety actions are always allowed; unsafe claims need proof." Type
`stop`, then `red on`.

**1:50 - Beat 4, the allow.** Slide the gauge board back to ~85 cm.
Type `status` (show the depth drop), then `all clear`. It executes,
green LED on, and the reason cites both witnesses: the sensors agree
and the NWS has no active flood/heat alerts at this point. "Same
request, new evidence, opposite verdict. The policy did not change; the
world did."

**2:20 - Beat 5, the audit.** Run `python3 main.py --replay`. Walk the
log: every proposal, the evidence snapshot that judged it, the verdict,
the reason. "Every decision this system makes is replayable. That is
what governed execution buys you: not a model you trust, a record you
can check."

**2:50 - Close.** "The pattern is general: an agent proposes, evidence
disposes, and the log proves it. Mel wrote the code; the Governor
decides what the code is allowed to do."

## If asked hard questions

- *"Can't the agent just lie about the evidence?"* No. The Governor reads
  the telemetry stream itself; the agent never supplies evidence, only
  action proposals.
- *"What if the sensor is wrong?"* Then the log shows exactly which
  evidence produced which decision, and the fail-safe direction stays
  available. Sensor fusion is the obvious next step (second rangefinder,
  camera cross-check).
- *"Why not just put the rules in the prompt?"* Because prompts are
  advisory. The Governor is code: it cannot be talked out of the policy.
- *"What about the network?"* The weather feed is fail-soft: if it is
  unreachable, the Governor decides on local evidence alone and never
  blocks on the network.
