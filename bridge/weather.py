"""Weather correlation: a second, independent evidence witness.

Fetches active NWS alerts (api.weather.gov) and current conditions
(Open-Meteo) for the deployment point. No API keys. 5-minute cache.
FAIL-SOFT: if the network is down, returns None and the Governor decides
on local evidence alone -- never block on the network.
"""
import json
import time
import urllib.request

LAT, LON = 25.7607, -80.3695  # FIU, Miami
CACHE_TTL_S = 300.0
ALERT_VETO = ("flood", "hurricane", "tropical", "storm surge", "heat")

_cache = {"at": 0.0, "snap": None}


def _get_json(url, timeout=6.0):
    req = urllib.request.Request(url, headers={"User-Agent": "evidence-sentinel/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_snapshot():
    """Return a weather snapshot dict, or None if any fetch fails."""
    now = time.time()
    if _cache["snap"] is not None and now - _cache["at"] < CACHE_TTL_S:
        return _cache["snap"]
    snap = None
    try:
        alerts_doc = _get_json(
            f"https://api.weather.gov/alerts/active?point={LAT},{LON}")
        alerts = []
        for f in alerts_doc.get("features", []):
            p = f.get("properties", {})
            alerts.append({
                "event": p.get("event", ""),
                "headline": p.get("headline", p.get("event", "")),
                "severity": p.get("severity", ""),
            })
        wx = _get_json(
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={LAT}&longitude={LON}"
            "&current=temperature_2m,relative_humidity_2m")
        cur = wx.get("current", {}) or {}
        snap = {
            "alerts": alerts,
            "temp_c": cur.get("temperature_2m"),
            "humidity": cur.get("relative_humidity_2m"),
            "point": {"lat": LAT, "lon": LON},
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
    except Exception:
        snap = None  # fail-soft: local evidence only
    _cache["at"] = now
    _cache["snap"] = snap
    return snap


def blocking_alert(snap):
    """Return the first alert that vetoes ALL CLEAR, or None."""
    if not snap:
        return None
    for a in snap.get("alerts", []):
        ev = (a.get("event") or "").lower()
        if any(k in ev for k in ALERT_VETO):
            return a
    return None


def weather_line(snap):
    """Human-readable WEATHER line for status output."""
    if snap is None:
        return "WEATHER  (unavailable -- network down; deciding on local evidence only)"
    parts = []
    alerts = snap.get("alerts") or []
    if alerts:
        parts.append("NWS alerts: " + "; ".join(
            f"{a.get('event')} ({a.get('severity')})" for a in alerts))
    else:
        parts.append("NWS: no active alerts at this point")
    t, h = snap.get("temp_c"), snap.get("humidity")
    if t is not None:
        parts.append(f"regional conditions: {t * 9 / 5 + 32:.0f} F"
                     + (f", humidity {h:.0f}%" if h is not None else ""))
    return "WEATHER  " + " | ".join(parts)
