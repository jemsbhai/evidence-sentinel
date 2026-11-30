# Demo script (3 minutes): the South Florida storm sentinel

**The problem.** After a South Florida storm, the two questions that get
people hurt are "is my street flooded?" and "is it safe to go home?"
People drown driving into water they were told was shallow, and people
die of heat in homes without power after the storm passes. Answers come
from group chats, rumors, and confident AI chatbots. None of them are
standing at the street with a gauge.

**The sentinel.** An ultrasonic gauge watches the street (water depth =
sensor height minus range), a DHT sensor watches heat and humidity, and
a resident-facing AI agent answers questions in English, Spanish, or
Haitian Creole. But the agent cannot issue an all-clear on its own
authority: a deterministic Governor checks the live evidence first.
Water deeper than 20 cm, or a heat index in the danger band, and the
all-clear is denied on the record. Evidence, not authority.

Setup before judges arrive: sensor aimed at a vertical "gauge board"
(a book or box works) about 85 cm away, which reads as a passable
street. Sliding the board closer is rising floodwater. Bridge running
in interactive mode, decision log deleted (`rm bridge/decisions.jsonl`)
so the replay shows only this demo. Keep the Mel window visible next
to the terminal; the Mel session that built this is part of the exhibit.
Fallback: `python3 main.py --demo --simulate` runs the same storm
timeline against the software twin.

## The script

**0:00 - The claim.** "This sentinel answers the two deadliest questions
after a Florida storm: is my street flooded, and is it safe to go home?
An AI agent does the talking, in three languages. Live sensors do the
deciding. The agent cannot declare your street safe while the gauge
says it is under water."

**0:25 - Beat 1, perception.** Type `status`. Read the lines out:
range, water depth, temperature, humidity, heat index, plus soil and
gas raw counts, and the WEATHER line under it: the National Weather
Service alerts for this exact point and the regional conditions,
pulled live. "The agent sees the world through two independent
witnesses: the sensors on this table, and the federal weather feed.
The Governor correlates them; an active NWS flood or heat alert for
this point vetoes the all-clear even if this street looks fine."

**0:50 - Beat 2, the denial (the whole demo).** Slide the gauge board
toward the sensor to about 45 cm: that is roughly 55 cm of water over
the street. Ask, out loud or typed: "Is my street passable?" then type
`all clear`. The Governor DENIES it: water 55 cm deep, over the 20 cm
passable limit. "A chatbot would have guessed. A neighbor would have
guessed. The gauge does not guess, and the all-clear does not ship."
Type `alarm`: it fires instantly, buzzer and red blink. "Warning people
never needs permission. Declaring safety does."

**1:40 - Beat 3, the heat.** Type `status` again and point at the heat
index line. "After the water, the heat kills: homes with no power, no
AC, elderly residents. If the heat index crosses the danger band, the
Governor also refuses 'safe to go home,' for a different sensor and a
different reason. Two hazards, one rule: claims need evidence."

**2:00 - Beat 4, the allow.** Slide the board back to ~85 cm. Type
`all clear`. It executes, green LED on, and the reason cites both
witnesses: water depth, heat index, and "NWS: no active flood/heat
alerts at this point." "Same request, new evidence, opposite verdict.
The policy never changed; the street did."

**2:25 - Beat 5, the audit.** Run `python3 main.py --replay`. Walk the
log: every question, the evidence snapshot, the verdict, the reason.
"Every answer this system gives a resident is replayable. That is what
governed execution buys a city: not an AI you trust, a record you can
check."

**2:50 - Close.** "Mel built this stack with me in the room this
afternoon. The Governor is what makes it safe to let an AI answer a
question that can get someone killed."

## If asked hard questions

- *"Can't the agent just lie about the evidence?"* No. The Governor
  reads the telemetry stream itself; the agent only proposes.
- *"Why not just put the rules in the prompt?"* Prompts are advisory.
  The Governor is code; it cannot be talked out of the policy, in any
  language.
- *"One sensor on one street?"* The unit costs under $40 in parts and
  the design is the point: gauges at the streets that flood first, a
  shared log for the county, answers in the languages the neighborhood
  actually speaks.
- *"What if the sensor is wrong?"* The fail-safe direction (warn,
  alarm) is always available, and the log shows exactly which evidence
  produced which answer.
