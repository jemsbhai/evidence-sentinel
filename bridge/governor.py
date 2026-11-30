"""The Governor: deterministic gate between the agent and the hardware.

Every action the agent proposes is checked against live sensor evidence
and a fixed policy BEFORE anything reaches the device. Every evaluation,
allow or deny, is appended to a JSONL decision log with the evidence
snapshot that decided it, so any run can be replayed and audited.

Policy (storm mode):
  - Unknown actions are denied.
  - Fail-safe actions (red LED, alarm pattern) are always allowed:
    moving toward the safe state never needs permission.
  - Any other action needs fresh evidence (telemetry younger than 2 s).
  - ALL CLEAR (green LED) vetoes, in order:
      * range unknown (no echo)
      * water depth > 20 cm (depth = 100 cm mount - range)
      * obstacle closer than 20 cm
      * saturated soil (soil_raw < 1600) AND depth > 10 cm
      * gas_raw rising > 800 counts over its clean-air rolling minimum
      * heat index > 41 C (Rothfusz, from the DHT)
      * fresh sweep point under 20 cm
      * active NWS blocking alert (Flood/Hurricane/Tropical/Storm Surge/Heat)
  - A range reading of -1 (no echo) is not evidence of a clear path:
    green is denied while range is unknown.
"""
import json
import time
from dataclasses import dataclass, field

import weather as weather_mod

MIN_CLEAR_DISTANCE_CM = 20.0
MAX_CLEAR_TEMP_C = 35.0
MAX_EVIDENCE_AGE_S = 2.0

SENSOR_MOUNT_CM = 100.0
MAX_WATER_CM = 20.0
MAX_HEAT_INDEX_C = 41.0
GAS_RISE_LIMIT = 800.0
SOIL_SATURATED_MAX = 1600.0
GAS_MIN_SAMPLES = 5

KNOWN_ACTIONS = {"set_led", "set_pattern", "get_status", "servo", "sweep"}
FAIL_SAFE = {("set_led", "red"), ("set_pattern", "alarm")}
MAX_SCAN_AGE_S = 15.0


def c_to_f(c):
    return c * 9.0 / 5.0 + 32.0


def heat_index_c(temp_c, humidity):
    """Rothfusz regression, C in / C out. Falls back to temp_c when
    humidity is missing."""
    if temp_c is None or humidity is None:
        return temp_c
    t = c_to_f(temp_c)
    hi = (-42.379 + 2.04901523 * t + 10.14333127 * humidity
          - 0.22475541 * t * humidity - 0.00683783 * t * t
          - 0.05481717 * humidity * humidity + 0.00122874 * t * t * humidity
          + 0.00085282 * t * humidity * humidity
          - 0.00000199 * t * t * humidity * humidity)
    return (hi - 32.0) * 5.0 / 9.0


def water_depth_cm(distance_cm):
    """Depth of water over the street: mount height minus range.
    None when the reading is invalid (unknown / no echo)."""
    if distance_cm is None or distance_cm < 0:
        return None
    return max(0.0, SENSOR_MOUNT_CM - distance_cm)


@dataclass
class Verdict:
    allowed: bool
    reason: str
    action: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)


class Governor:
    def __init__(self, log_path="decisions.jsonl"):
        self.log_path = log_path
        self._gas_min = None
        self._gas_samples = 0

    # ---------- gas clean-air rolling minimum ----------

    def _update_gas_baseline(self, ev):
        gas = ev.get("gas_raw")
        if gas is None or gas < 0:
            return
        if self._gas_min is None:
            self._gas_min = float(gas)
            self._gas_samples = 1
        else:
            self._gas_min = min(self._gas_min, float(gas))
            self._gas_samples += 1

    # ---------- main entry ----------

    def evaluate(self, action, evidence, weather=None):
        """Return a Verdict for `action` given the latest `evidence`
        (optional `weather` snapshot is merged into the logged packet)."""
        kind = action.get("action")
        ev = dict(evidence or {})
        if weather is not None:
            ev["weather"] = weather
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
            return self._all_clear(action, ev)

        return self._record(action, ev, True, "within policy")

    # ---------- ALL CLEAR evaluation ----------

    def _all_clear(self, action, ev):
        self._update_gas_baseline(ev)

        dist = ev.get("distance_cm")
        if dist is None or dist < 0:
            return self._record(action, ev, False,
                                "range unknown (no echo); cannot certify all-clear")

        depth = water_depth_cm(dist)
        if depth is not None and depth > MAX_WATER_CM:
            return self._record(action, ev, False,
                                f"water {depth:.1f} cm deep over the street "
                                f"(> {MAX_WATER_CM:.0f} cm limit)")

        if dist < MIN_CLEAR_DISTANCE_CM:
            return self._record(action, ev, False,
                                f"obstacle at {dist:.1f} cm < {MIN_CLEAR_DISTANCE_CM:.0f} cm minimum")

        soil = ev.get("soil_raw")
        if (soil is not None and soil < SOIL_SATURATED_MAX
                and depth is not None and depth > MAX_WATER_CM / 2):
            return self._record(action, ev, False,
                                f"soil saturated (raw {soil} < {SOIL_SATURATED_MAX:.0f}) "
                                f"with {depth:.1f} cm water already over the street")

        gas = ev.get("gas_raw")
        if (gas is not None and self._gas_min is not None
                and self._gas_samples >= GAS_MIN_SAMPLES
                and gas - self._gas_min > GAS_RISE_LIMIT):
            return self._record(action, ev, False,
                                f"gas_raw {gas} is {gas - self._gas_min:.0f} counts over "
                                f"clean-air minimum {self._gas_min:.0f} "
                                f"(> {GAS_RISE_LIMIT:.0f}; generator exhaust / CO risk)")

        hi = heat_index_c(ev.get("temp_c"), ev.get("humidity"))
        if hi is not None and hi > MAX_HEAT_INDEX_C:
            return self._record(action, ev, False,
                                f"heat index {c_to_f(hi):.1f} F, air {c_to_f(ev.get('temp_c')):.1f} F, "
                                f"humidity {ev.get('humidity'):.0f}% "
                                f"(> {c_to_f(MAX_HEAT_INDEX_C):.0f} F limit)")

        scan = ev.get("scan") or {}
        if (scan.get("min_distance_cm") is not None
                and scan.get("_age_s", 999) <= MAX_SCAN_AGE_S
                and scan["min_distance_cm"] < MIN_CLEAR_DISTANCE_CM):
            return self._record(action, ev, False,
                                f"recent sweep found obstacle at "
                                f"{scan['min_distance_cm']:.1f} cm "
                                f"near {scan.get('closest_angle')} deg")

        wx = ev.get("weather")
        block = weather_mod.blocking_alert(wx)
        if block is not None:
            return self._record(action, ev, False,
                                f"NWS {block.get('event')}: {block.get('headline')}")

        reason = (f"evidence agrees: {dist:.1f} cm clear, water {depth:.1f} cm deep, "
                  f"heat index {c_to_f(hi):.1f} F")
        if wx is not None:
            reason += "; NWS: no active flood/heat alerts at this point"
        return self._record(action, ev, True, reason)

    # ---------- logging ----------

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
              f"dist={ev.get('distance_cm')}cm depth={water_depth_cm(ev.get('distance_cm'))}cm "
              f"temp={ev.get('temp_c')}C  -- {e['reason']}")
