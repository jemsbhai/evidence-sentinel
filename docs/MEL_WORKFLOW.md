# Mel workflow for the build window (75 minutes)

Mel is the sponsor and the judge. The stack only counts if Mel visibly
built and drove it. Treat the pre-built repo as scaffolding: the Mel
session at the venue is the work product. Keep the Mel window open and
on screen during judging, with the session history visible.

## Before the build window (check-in + challenge reveal, 3:00-3:45)

1. Install Mel from openmel.dev, sign in, confirm the Builder Credits
   from the event are on the account.
2. Clone this repo and open the folder in Mel.
3. Flash the firmware and wire the hardware yourself (Mel does not do
   hands). Run `python3 main.py --demo --simulate` once so you know the
   target behavior before touching hardware.

## Minute 0-10: Mel takes ownership

Paste the master context prompt from MEL_PROMPTS.md. Then:

```
Run the bridge in simulation mode (bridge/main.py --demo --simulate),
read the decision log it produces, and summarize in 5 lines how the
Governor's policy differs from just prompting the agent to be careful.
```

This makes Mel verify the system, not just read it, and the transcript
shows it.

## Minute 10-30: adapt to the revealed challenge, in Mel

The challenge is revealed at 3:15. Pick the matching extension from
MEL_PROMPTS.md (servo sweep, camera cross-check, dashboard, policy
tightening) or phrase the challenge requirement as a prompt in the same
shape: what to add, which files, what must not change (Governor gate,
dependency-free firmware, logged decisions). Let Mel write the code.
Review the diff before accepting; run the sim demo again after each
accepted change.

## Minute 30-60: hardware integration, Mel on call

Wire and flash. When something fails, paste the exact error into Mel
and use the recovery prompts in MEL_PROMPTS.md. Keep every fix inside
the Mel session so the debugging story is visible too.

## Minute 60-75: Mel writes the pitch artifacts

```
From the decision log of my last live run and the README, write a
6-bullet judge brief: the problem, the architecture, the one denial
that proves the point, the audit story, what Mel built in this
session, and what is next. No adjectives without a number behind them.
```

## Judging posture

- Mel window visible, session scrolled to real work: prompts, diffs,
  test runs.
- Say plainly what was scaffolding and what Mel did live in the room.
  The honest split is more credible than claiming all of it.
- If a judge asks "what did Mel actually do?", the session answers it.
