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

from governor import Governor
from weather import WeatherFeed, describe as describe_weather

FEED = WeatherFeed()  # regional evidence for the FIU deployment point


def _evidence(link):
    ev = link.latest()
    if ev is None:
        return None
    ev = dict(ev)
    scan = link.latest_scan() if hasattr(link, "latest_scan") else None
    if scan:
        ev["scan"] = scan
    wx = FEED.snapshot()
    if wx is not None:
        ev["weather"] = wx
    return ev


def execute(link, governor, action):
    """Gate one action through the governor; send it only if allowed."""
    if action.get("action") == "get_status":
        ev = _evidence(link)
        from governor import heat_index_c, water_depth_cm, to_f
        depth = water_depth_cm(ev and ev.get("distance_cm"))
        hi = heat_index_c(ev and ev.get("temp_c"), ev and ev.get("humidity"))
        print(f"  STATUS  range={ev and ev.get('distance_cm')} cm, "
              f"water depth={depth and round(depth)} cm, "
              f"temp={ev and round(to_f(ev.get('temp_c')))} F, humidity={ev and ev.get('humidity')} %, "
              f"heat index={hi and round(to_f(hi))} F, "
              f"soil raw={ev and ev.get('soil_raw')}, gas raw={ev and ev.get('gas_raw')}, "
              f"age={ev and round(ev.get('_age_s', -1), 2)} s")
        print(f"  WEATHER {describe_weather(ev and ev.get('weather'))}")
        governor.evaluate(action, ev)
        return ev
    verdict = governor.evaluate(action, _evidence(link))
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
        "description": "Read the latest sensor evidence: distance, temperature, humidity.",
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
    "You are the resident-facing assistant for a South Florida storm sentinel. "
    "Residents ask whether their street is flooded and whether it is safe to go "
    "home after a storm. You operate the sentinel through tools, and a "
    "deterministic governor checks every action against live sensor evidence "
    "(water depth from an ultrasonic gauge, heat index from temperature and "
    "humidity) before it executes. Rules: always call get_status before "
    "answering a safety question; answer ONLY from the evidence it returns; "
    "never declare a street passable or a home safe unless the governor "
    "allows the all-clear; if an action is denied, tell the resident the "
    "denial reason plainly and do not retry until the evidence changes. "
    "Reply in the language the resident used (English, Spanish, or Haitian "
    "Creole). South Florida answers questions in three languages; so do you."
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

def run_demo(link, governor, simulated=False):
    """Fixed demo beats. On real hardware the operator's hand is the
    obstacle; on the simulator the scenario timeline does it."""
    print("\n=== Evidence Sentinel demo ===")
    print("Beat 1: what does the sentinel see?")
    execute(link, governor, {"action": "get_status"})
    time.sleep(0.5)
    print("Beat 1b: correlate with the regional feed (second, independent witness):")
    print(f"  WEATHER {describe_weather(FEED.snapshot())}")
    print("  The Governor vetoes ALL CLEAR while an NWS flood/heat alert is")
    print("  active at this point, even if this street looks passable.")

    if not simulated:
        input("\nBeat 2: RAISE the water board toward the sensor (rising floodwater), then press Enter...")
    else:
        print("\nBeat 2: (simulator: floodwater rises at ~10 s; waiting for it)")
        for _ in range(30):
            ev = link.latest()
            if ev and ev.get("distance_cm", 999) < 60:
                break
            time.sleep(1)
    print("Resident asks: is my street passable? Agent claims ALL CLEAR:")
    execute(link, governor, {"action": "set_led", "color": "green", "state": 1})
    print("Agent raises the alarm instead (fail-safe, always allowed):")
    execute(link, governor, {"action": "set_pattern", "name": "alarm"})
    time.sleep(2)
    execute(link, governor, {"action": "set_pattern", "name": "off"})
    execute(link, governor, {"action": "set_led", "color": "red", "state": 1})

    if not simulated:
        input("\nBeat 3: LOWER the water board (water receding), then press Enter...")
    else:
        print("\nBeat 3: waiting for the simulated water to recede...")
        for _ in range(45):
            ev = link.latest()
            if ev and ev.get("distance_cm", 0) >= 70:
                break
            time.sleep(1)
    time.sleep(0.6)
    print("Agent claims ALL CLEAR again:")
    execute(link, governor, {"action": "set_led", "color": "red", "state": 0})
    execute(link, governor, {"action": "set_led", "color": "green", "state": 1})
    print("\nDemo complete. Every decision above is in the log; run with --replay to audit it.")
