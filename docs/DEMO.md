# Demo script (3 minutes)

Setup before judges arrive: board wired, firmware flashed, bridge running
in interactive mode, decision log deleted (`rm bridge/decisions.jsonl`)
so the replay at the end shows only this demo. Test the full script once.
Fallback if hardware misbehaves: `python3 main.py --demo --simulate`
runs the identical beats against the software twin.

## The script

**Setup note for judges:** keep the Mel window visible next to the
terminal the whole demo. Mel built and extended this stack in the room;
the session history is part of the exhibit.

**0:00 - The claim.** "This is a sentinel robot with an AI operator. The
AI can ask for anything. It just cannot *do* anything unless the sensor
evidence agrees. Evidence, not authority. The whole stack, firmware to
governor, was built here this afternoon with Mel; that session is on the
screen."

**0:20 - Beat 1, perception.** Type `status`. The sentinel reports
distance, temperature, humidity. "The agent sees the world only through
this evidence feed." Then type `sweep`: the turret pans and maps the
arc, reporting the closest obstacle and its angle. "It does not just
look where it is pointed. It can go and gather evidence."

**0:40 - Beat 2, the denial (the whole demo).** Hold your hand about
10 cm in front of the ultrasonic sensor. Type `all clear`. The Governor
DENIES it and prints the reason: obstacle at ~10 cm, below the 20 cm
minimum. "The model wanted to declare the area clear. The evidence said
no. The evidence wins, and the robot does not move on a model's say-so."

**1:20 - Beat 3, fail-safe asymmetry.** Type `alarm`. It executes
immediately. "Moving toward the safe state never needs permission.
Safety actions are always allowed; unsafe claims need proof." Type
`stop`, then `red on`.

**1:50 - Beat 4, the allow.** Remove your hand. Type `status` (show the
distance jump), then `all clear`. It executes, green LED on. "Same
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
