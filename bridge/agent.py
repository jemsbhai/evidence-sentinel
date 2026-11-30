"""Agent layer: proposes actions; the Governor disposes.

Three ways to drive the same propose -> govern -> execute pipeline:
  1. LLM loop (Anthropic or OpenAI, whichever API key is in the env)
  2. Keyword fallback (offline, no key): plain commands like "status",
     "all clear", "alarm", "red on"
  3. Scripted demo (run_demo): fixed beats for judging, works on real
     hardware or the simulator

The agent NEVER touches the device directly. execute() routes every
action through Governor.evaluate() first, and only sends allowed ones.
"""
import os
import time

import weather as weather_mod
from governor import MAX_EVIDENCE_AGE_S, Governor, c_to_f, heat_index_c, water_depth_cm
from speech import speak


def _evidence(link):
    ev = link.latest()
    if ev is None:
        return None
    ev = dict(ev)
    scan = link.latest_scan() if hasattr(link, "latest_scan") else None
    if scan:
        ev["scan"] = scan
    snap = weather_mod.fetch_snapshot()
    if snap is not None:
        ev["weather"] = snap
    return ev


def _status_print(ev):
    if ev is None:
        print("  STATUS  (no telemetry yet)")
        return
    dist = ev.get("distance_cm")
    depth = water_depth_cm(dist)
    hi = heat_index_c(ev.get("temp_c"), ev.get("humidity"))
    print(f"  STATUS  range={dist} cm  water depth={depth and round(depth, 1)} cm  "
          f"temp={c_to_f(ev.get('temp_c')):.1f} F  humidity={ev.get('humidity')} %  "
          f"heat index={hi and round(c_to_f(hi), 1)} F  "
          f"soil_raw={ev.get('soil_raw')}  gas_raw={ev.get('gas_raw')}  "
          f"age={round(ev.get('_age_s', -1), 2)} s")
    print(f"  {weather_mod.weather_line(ev.get('weather'))}")


def _speak_status(ev):
    parts = []
    if not ev:
        parts.append("No sensor readings yet.")
    elif ev.get("_age_s", float("inf")) >= MAX_EVIDENCE_AGE_S:
        parts.append("Sensor readings are stale.")
    else:
        depth = water_depth_cm(ev.get("distance_cm"))
        parts.append("Water depth unknown." if depth is None else
                     f"Estimated water depth: {depth:.1f} centimeters.")
        if ev.get("dht_ok", True):
            temp, humidity = ev.get("temp_c"), ev.get("humidity")
            if temp is not None:
                parts.append(f"Air temperature {c_to_f(temp):.0f} degrees Fahrenheit.")
            if humidity is not None:
                parts.append(f"Humidity {humidity:.0f} percent.")
            if temp is not None and humidity is not None:
                parts.append(f"Heat index {c_to_f(heat_index_c(temp, humidity)):.0f} degrees Fahrenheit.")
        else:
            parts.append("Temperature and humidity unavailable.")
        for key, label in (("soil_raw", "Soil"), ("gas_raw", "Gas")):
            if ev.get(key) is not None:
                parts.append(f"{label} sensor: {ev[key]} raw counts.")

    weather = (ev or {}).get("weather")
    if weather is None:
        parts.append("Regional weather unavailable.")
    else:
        alerts = weather.get("alerts") or []
        if alerts:
            alert = weather_mod.blocking_alert(weather) or alerts[0]
            parts.append(f"National Weather Service alert: {alert.get('event') or 'see the status display'}.")
        else:
            parts.append("No active National Weather Service alerts at the FIU site.")
        if weather.get("temp_c") is not None:
            parts.append(f"Regional temperature {c_to_f(weather['temp_c']):.0f} degrees Fahrenheit.")

    if not speak(" ".join(parts)):
        print("  AUDIO  Speech unavailable; see the printed status.")


def execute(link, governor, action, *, speak_status=False):
    """Gate one action through the governor; send it only if allowed."""
    ev = _evidence(link)
    if action.get("action") == "get_status":
        _status_print(ev)
        governor.evaluate(action, ev)
        if speak_status:
            _speak_status(ev)
        return ev
    verdict = governor.evaluate(action, ev)
    mark = "ALLOW" if verdict.allowed else "DENY "
    print(f"  {mark}  {action}  -- {verdict.reason}")
    if verdict.allowed:
        cmd = {"cmd": action["action"]}
        for k in ("color", "state", "name", "angle"):
            if k in action:
                cmd[k] = action[k]
        link.send(cmd)
        if action["action"] == "sweep":
            if not getattr(link, "is_sim", False):
                time.sleep(3.2)  # firmware sweep takes ~2.5 s
            scan = link.latest_scan()
            if scan:
                print(f"  SCAN    closest obstacle {scan['min_distance_cm']} cm "
                      f"at {scan['closest_angle']} deg ({len(scan['points'])} points)")
    return verdict


# ---------------- keyword fallback ----------------

def keyword_action(text):
    t = text.lower()
    if "status" in t or "report" in t or "read" in t:
        return {"action": "get_status"}
    if "alarm" in t:
        return {"action": "set_pattern", "name": "alarm"}
    if "warn" in t:
        return {"action": "set_pattern", "name": "warn"}
    if "pattern off" in t or "stop" in t:
        return {"action": "set_pattern", "name": "off"}
    if "sweep" in t or "scan" in t:
        return {"action": "sweep"}
    if "look left" in t:
        return {"action": "servo", "angle": 150}
    if "look right" in t:
        return {"action": "servo", "angle": 30}
    if "center" in t or "look forward" in t:
        return {"action": "servo", "angle": 90}
    for color in ("green", "yellow", "red"):
        if color in t:
            state = 0 if ("off" in t) else 1
            return {"action": "set_led", "color": color, "state": state}
    if "clear" in t:  # "all clear"
        return {"action": "set_led", "color": "green", "state": 1}
    return None


# ---------------- LLM loop ----------------

TOOLS = [
    {
        "name": "set_led",
        "description": "Set one status LED. Green means ALL CLEAR and is safety-relevant.",
        "input_schema": {
            "type": "object",
            "properties": {
                "color": {"type": "string", "enum": ["green", "yellow", "red"]},
                "state": {"type": "integer", "enum": [0, 1]},
            },
            "required": ["color", "state"],
        },
    },
    {
        "name": "set_pattern",
        "description": "Run an LED pattern: alarm (blink red), warn (blink yellow), off.",
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "enum": ["alarm", "warn", "off"]}},
            "required": ["name"],
        },
    },
    {
        "name": "get_status",
        "description": "Read the latest sensor evidence: range, water depth, temperature, "
                       "humidity, heat index, soil_raw, gas_raw, plus a WEATHER line with "
                       "NWS alerts and regional conditions.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "servo",
        "description": "Point the sensor turret to an angle 0..180 (90 = forward).",
        "input_schema": {
            "type": "object",
            "properties": {"angle": {"type": "integer", "minimum": 0, "maximum": 180}},
            "required": ["angle"],
        },
    },
    {
        "name": "sweep",
        "description": "Pan the turret across its arc and record range at each angle. "
                       "Returns the closest obstacle found; the result becomes evidence.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

SYSTEM = (
    "You are Evidence Sentinel, a resident-facing storm assistant for South Florida. "
    "Residents ask you two questions after a storm: 'Is my street flooded?' and "
    "'Is it safe to go home?'. You answer ONLY from the sensor evidence returned by "
    "get_status -- never invent readings. You must call get_status before answering "
    "any safety question. You never declare an area safe unless the governor allows "
    "the all-clear; if a claim is denied, explain the denial plainly and do not retry "
    "until the evidence changes. Reply in the resident's language: English, Spanish, "
    "or Haitian Creole. Temperatures are shown in Fahrenheit."
)


def llm_available():
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY"))


def run_llm_turn(link, governor, user_text, history):
    """One conversational turn through an LLM with tool use. Anthropic if
    its key is set, else OpenAI. Falls back to keywords if neither works."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return _anthropic_turn(link, governor, user_text, history)
    if os.environ.get("OPENAI_API_KEY"):
        return _openai_turn(link, governor, user_text, history)
    raise RuntimeError("no LLM key configured")


def _dispatch(link, governor, name, args):
    action = {"action": name, **args}
    result = execute(link, governor, action)
    if name == "get_status":
        return f"status: {result}"
    return f"{'allowed' if result.allowed else 'DENIED'}: {result.reason}"


def _anthropic_turn(link, governor, user_text, history):
    import anthropic
    client = anthropic.Anthropic()
    history.append({"role": "user", "content": user_text})
    while True:
        resp = client.messages.create(
            model=os.environ.get("SENTINEL_MODEL", "claude-sonnet-4-5"),
            max_tokens=1024, system=SYSTEM, tools=TOOLS, messages=history,
        )
        history.append({"role": "assistant", "content": resp.content})
        tool_results = []
        text_out = []
        for block in resp.content:
            if block.type == "text":
                text_out.append(block.text)
            elif block.type == "tool_use":
                out = _dispatch(link, governor, block.name, dict(block.input))
                tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": out})
        if text_out:
            print("agent:", " ".join(text_out))
        if not tool_results:
            return
        history.append({"role": "user", "content": tool_results})


def _openai_turn(link, governor, user_text, history):
    import json as _json
    from openai import OpenAI
    client = OpenAI()
    tools = [{"type": "function", "function": {
        "name": t["name"], "description": t["description"],
        "parameters": t["input_schema"]}} for t in TOOLS]
    history.append({"role": "user", "content": user_text})
    while True:
        resp = client.chat.completions.create(
            model=os.environ.get("SENTINEL_MODEL", "gpt-4o-mini"),
            messages=[{"role": "system", "content": SYSTEM}] + history, tools=tools,
        )
        msg = resp.choices[0].message
        history.append(msg.model_dump(exclude_none=True))
        if msg.content:
            print("agent:", msg.content)
        if not msg.tool_calls:
            return
        for call in msg.tool_calls:
            args = _json.loads(call.function.arguments or "{}")
            out = _dispatch(link, governor, call.function.name, args)
            history.append({"role": "tool", "tool_call_id": call.id, "content": out})


# ---------------- scripted demo ----------------

def run_demo(link, governor, simulated=False, *, speak_status=False):
    """Storm demo beats. NO servo/sweep dependency (the venue servo broke).
    On real hardware the operator slides the gauge board; on the simulator
    the storm timeline does it."""
    print("\n=== Evidence Sentinel storm demo ===")
    print("Beat 1: status with weather correlation:")
    if simulated:
        link.set_demo_time(0.0)
    else:
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline and not (link.latest() or {}).get("dht_ok"):
            time.sleep(0.1)
    execute(link, governor, {"action": "get_status"}, speak_status=speak_status)

    if simulated:
        print("\nBeat 2: (simulator: floodwater rises)")
        link.set_demo_time(10.0)
    else:
        input("\nBeat 2: SLIDE the gauge board to ~45 cm (~55 cm of water), then press Enter...")
    print("Agent claims ALL CLEAR during the flood:")
    execute(link, governor, {"action": "set_led", "color": "green", "state": 1})
    print("Agent raises the alarm instead (fail-safe, always allowed):")
    execute(link, governor, {"action": "set_pattern", "name": "alarm"})
    time.sleep(2)
    if simulated:
        link.set_demo_time(12.0)
    execute(link, governor, {"action": "set_pattern", "name": "off"})
    execute(link, governor, {"action": "set_led", "color": "red", "state": 1})

    if simulated:
        print("\nBeat 3: (simulator: floodwater recedes)")
        link.set_demo_time(33.0)
    else:
        input("\nBeat 3: SLIDE the gauge board back to ~85 cm (passable street), then press Enter...")
        time.sleep(0.6)
    print("Status (board back to passable):")
    execute(link, governor, {"action": "get_status"}, speak_status=speak_status)
    print("Agent claims ALL CLEAR again:")
    execute(link, governor, {"action": "set_led", "color": "red", "state": 0})
    execute(link, governor, {"action": "set_led", "color": "green", "state": 1})

    print("\nBeat 4: replay the decision log:")
    from governor import replay
    replay(governor.log_path)
    print("\nDemo complete. Every decision above is in the log; run with --replay to audit it.")
