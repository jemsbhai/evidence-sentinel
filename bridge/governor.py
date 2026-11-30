"""The Governor: deterministic gate between the agent and the hardware.

Every action the agent proposes is checked against live sensor evidence
and a fixed policy BEFORE anything reaches the device. Every evaluation,
allow or deny, is appended to a JSONL decision log with the evidence
snapshot that decided it, so any run can be replayed and audited.

Policy (v1):
  - Unknown actions are denied.
  - Fail-safe actions (red LED, alarm pattern) are always allowed:
    moving toward the safe state never needs permission.
  - Any other action needs fresh evidence (telemetry younger than 2 s).
  - Claiming ALL CLEAR (green LED) requires evidence that agrees:
    nearest obstacle at least 20 cm away and temperature at most 35 C.
  - A range reading of -1 (no echo) is not evidence of a clear path:
    green is denied while range is unknown.
"""
import json
import time
from dataclasses import dataclass, field

MIN_CLEAR_DISTANCE_CM = 20.0
MAX_CLEAR_TEMP_C = 35.0
MAX_EVIDENCE_AGE_S = 2.0

KNOWN_ACTIONS = {"set_led", "set_pattern", "get_status", "servo", "sweep"}
FAIL_SAFE = {("set_led", "red"), ("set_pattern", "alarm")}
MAX_SCAN_AGE_S = 15.0


@dataclass
class Verdict:
    allowed: bool
    reason: str
    action: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)


class Governor:
    def __init__(self, log_path="decisions.jsonl"):
        self.log_path = log_path

    def evaluate(self, action, evidence):
        """Return a Verdict for `action` given the latest `evidence`."""
        kind = action.get("action")
        ev = evidence or {}
        age = ev.get("_age_s")

        if kind not in KNOWN_ACTIONS:
            return self._record(action, ev, False, f"unknown action: {kind!r}")

        if kind == "get_status":
            return self._record(action, ev, True, "read-only, always allowed")

        fail_safe_key = (kind, action.get("color") or action.get("name"))
        if fail_safe_key in FAIL_SAFE:
            return self._record(action, ev, True, "fail-safe direction, always allowed")

        if evidence is None or age is None or age > MAX_EVIDENCE_AGE_S:
            return self._record(action, ev, False,
                                "evidence stale or missing; refusing to act blind")

        if kind == "servo":
            angle = action.get("angle")
            if angle is None or not (0 <= angle <= 180):
                return self._record(action, ev, False,
                                    f"servo angle {angle} out of range 0..180")
            return self._record(action, ev, True, "servo move within limits, evidence fresh")

        if kind == "sweep":
            return self._record(action, ev, True, "scan is evidence gathering, allowed")

        if kind == "set_led" and action.get("color") == "green" and action.get("state", 1):
            dist = ev.get("distance_cm")
            temp = ev.get("temp_c")
            if dist is None or dist < 0:
                return self._record(action, ev, False,
                                    "range unknown (no echo); cannot certify all-clear")
            if dist < MIN_CLEAR_DISTANCE_CM:
                return self._record(action, ev, False,
                                    f"obstacle at {dist:.1f} cm < {MIN_CLEAR_DISTANCE_CM:.0f} cm minimum")
            if temp is not None and temp > MAX_CLEAR_TEMP_C:
                return self._record(action, ev, False,
                                    f"temperature {temp:.1f} C > {MAX_CLEAR_TEMP_C:.0f} C limit")
            scan = ev.get("scan") or {}
            if scan.get("min_distance_cm") is not None and scan.get("_age_s", 999) <= MAX_SCAN_AGE_S:
                if scan["min_distance_cm"] < MIN_CLEAR_DISTANCE_CM:
                    return self._record(action, ev, False,
                                        f"recent sweep found obstacle at {scan['min_distance_cm']:.1f} cm "
                                        f"near {scan.get('closest_angle')} deg")
            return self._record(action, ev, True,
                                f"evidence agrees: {dist:.1f} cm clear, {temp} C")

        return self._record(action, ev, True, "within policy")

    def _record(self, action, evidence, allowed, reason):
        verdict = Verdict(allowed=allowed, reason=reason, action=action, evidence=evidence)
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "action": action,
            "evidence": {k: v for k, v in (evidence or {}).items() if not k.startswith("_")},
            "allowed": allowed,
            "reason": reason,
        }
        try:
            with open(self.log_path, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError:
            pass  # logging must never block actuation decisions
        return verdict


def replay(log_path="decisions.jsonl"):
    """Print a decision log in human-readable form."""
    try:
        lines = open(log_path).read().strip().splitlines()
    except OSError:
        print(f"no decision log at {log_path}")
        return
    for line in lines:
        e = json.loads(line)
        mark = "ALLOW" if e["allowed"] else "DENY "
        a = e["action"]
        desc = a.get("action", "?")
        if a.get("color"):
            desc += f" {a['color']}={a.get('state')}"
        if a.get("name"):
            desc += f" {a['name']}"
        if a.get("angle") is not None:
            desc += f" {a['angle']}deg"
        ev = e.get("evidence") or {}
        print(f"{e['ts']}  {mark}  {desc:<22}  "
              f"dist={ev.get('distance_cm')}cm temp={ev.get('temp_c')}C  -- {e['reason']}")
