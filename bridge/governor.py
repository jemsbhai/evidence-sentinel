"""The Governor: deterministic gate between the agent and the hardware.

Every action the agent proposes is checked against live sensor evidence
and a fixed policy BEFORE anything reaches the device. Every evaluation,
allow or deny, is appended to a JSONL decision log with the evidence
snapshot that decided it, so any run can be replayed and audited.

Policy (v2, storm mode for the IEEE YP Miami x Mel challenge):
  - Unknown actions are denied.
  - Fail-safe actions (red LED, alarm pattern) are always allowed:
    moving toward the safe state never needs permission.
  - Any other action needs fresh evidence (telemetry younger than 2 s).
  - Claiming ALL CLEAR (green LED = "this street / home is safe") requires
    evidence that agrees on every channel:
      * the ultrasonic is mounted SENSOR_MOUNT_CM above the street and
        reads down (or at a gauge board): water depth = mount - distance
        must be at most MAX_WATER_CM. A shrinking distance IS rising
        water. A reading of -1 (no echo) is unknown, never "dry".
      * the heat index (temperature + humidity, Rothfusz) must be at
        most MAX_HEAT_INDEX_C. Post-storm homes without power kill by
        heat in South Florida; "safe to return" must clear this bar.
      * a fresh sweep must not have found anything closer than 20 cm.
"""
import json
import time
from dataclasses import dataclass, field

MIN_CLEAR_DISTANCE_CM = 20.0
MAX_CLEAR_TEMP_C = 35.0
MAX_EVIDENCE_AGE_S = 2.0

# Storm / flood mode
SENSOR_MOUNT_CM = 100.0    # ultrasonic height above the street surface
MAX_WATER_CM = 20.0        # deepest water still called passable
MAX_HEAT_INDEX_C = 41.0    # NWS "danger" band starts near 40.6 C / 105 F

# Air + ground evidence
GAS_RISE_COUNTS = 800      # ADC counts above the clean-air rolling minimum
                           # = gas/smoke event (generator exhaust, CO proxy)
SOIL_WET_RAW = 1600        # soil probe AO below this = ground saturated
                           # (these probes read LOW when wet)


def to_f(c):
    """Celsius to Fahrenheit, for resident-facing display. All internal
    thresholds and telemetry stay in C; only printed values convert."""
    return None if c is None else c * 9.0 / 5.0 + 32.0


def heat_index_c(temp_c, humidity):
    """Rothfusz heat index, returned in C. Falls back to temp_c when
    humidity is missing."""
    if temp_c is None or humidity is None:
        return temp_c
    t = temp_c * 9.0 / 5.0 + 32.0
    r = humidity
    hi = (-42.379 + 2.04901523 * t + 10.14333127 * r
          - 0.22475541 * t * r - 0.00683783 * t * t - 0.05481717 * r * r
          + 0.00122874 * t * t * r + 0.00085282 * t * r * r
          - 0.00000199 * t * t * r * r)
    return (hi - 32.0) * 5.0 / 9.0


def water_depth_cm(distance_cm):
    """Water depth implied by a downward/gauge range reading."""
    if distance_cm is None or distance_cm < 0:
        return None
    return max(0.0, SENSOR_MOUNT_CM - distance_cm)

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
        self._gas_min = None  # clean-air baseline: rolling minimum of gas_raw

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
            hum = ev.get("humidity")
            if dist is None or dist < 0:
                return self._record(action, ev, False,
                                    "range unknown (no echo); cannot certify all-clear")
            gas = ev.get("gas_raw")
            if gas is not None:
                if self._gas_min is None or gas < self._gas_min:
                    self._gas_min = gas
                if gas > self._gas_min + GAS_RISE_COUNTS:
                    return self._record(action, ev, False,
                                        f"gas/smoke elevated: {gas} counts vs clean-air "
                                        f"baseline {self._gas_min} (generator exhaust / CO risk)")
            depth = water_depth_cm(dist)
            if depth is not None and depth > MAX_WATER_CM:
                return self._record(action, ev, False,
                                    f"water {depth:.0f} cm deep over the street "
                                    f"(> {MAX_WATER_CM:.0f} cm passable limit)")
            soil = ev.get("soil_raw")
            if (soil is not None and soil < SOIL_WET_RAW
                    and depth is not None and depth > MAX_WATER_CM / 2):
                return self._record(action, ev, False,
                                    f"ground saturated (soil raw {soil}) and water already "
                                    f"{depth:.0f} cm deep; this street floods fast")
            if dist < MIN_CLEAR_DISTANCE_CM:
                return self._record(action, ev, False,
                                    f"obstacle at {dist:.1f} cm < {MIN_CLEAR_DISTANCE_CM:.0f} cm minimum")
            hi = heat_index_c(temp, hum)
            if hi is not None and hi > MAX_HEAT_INDEX_C:
                return self._record(action, ev, False,
                                    f"heat index {to_f(hi):.0f} F > {to_f(MAX_HEAT_INDEX_C):.0f} F danger limit "
                                    f"(air {to_f(temp):.0f} F, humidity {hum}%)")
            if temp is not None and temp > MAX_CLEAR_TEMP_C and hum is None:
                return self._record(action, ev, False,
                                    f"temperature {to_f(temp):.0f} F > {to_f(MAX_CLEAR_TEMP_C):.0f} F limit")
            wx = ev.get("weather") or {}
            if wx.get("blocking"):
                return self._record(action, ev, False,
                                    f"NWS alert active at this location: {wx['blocking'][0]}")
            scan = ev.get("scan") or {}
            if scan.get("min_distance_cm") is not None and scan.get("_age_s", 999) <= MAX_SCAN_AGE_S:
                if scan["min_distance_cm"] < MIN_CLEAR_DISTANCE_CM:
                    return self._record(action, ev, False,
                                        f"recent sweep found obstacle at {scan['min_distance_cm']:.1f} cm "
                                        f"near {scan.get('closest_angle')} deg")
            agree = (f"evidence agrees: water {depth:.0f} cm deep, "
                     f"heat index {to_f(hi):.0f} F, range {dist:.1f} cm")
            if wx:
                agree += "; NWS: no active flood/heat alerts at this point"
            return self._record(action, ev, True, agree)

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
