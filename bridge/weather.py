"""Regional weather evidence: National Weather Service + Open-Meteo.

The street sensor is one witness; the regional feed is a second,
independent one. The Governor correlates them: an active NWS flood or
heat alert for this exact point vetoes the all-clear even when the
street in front of the sensor looks passable (water upstream, a heat
emergency across the county). Fail-soft by design: if the network is
down the snapshot is None and the Governor decides on local evidence
alone, because the local sensor is the primary witness.

No API keys: api.weather.gov and Open-Meteo are both open. Responses
are cached for 5 minutes; a hackathon demo should not hammer either.
"""
import json
import time
import urllib.request

# FIU MMC campus, Miami (the deployment point for this build)
LAT, LON = 25.7607, -80.3695
TTL_S = 300
UA = {"User-Agent": "evidence-sentinel-hackathon (msyed2011@my.fit.edu)"}

# Alert event names containing any of these veto the all-clear.
BLOCKING = ("Flood", "Hurricane", "Tropical", "Storm Surge", "Heat")


class WeatherFeed:
    def __init__(self, lat=LAT, lon=LON):
        self.lat, self.lon = lat, lon
        self._cache = None
        self._cache_t = 0.0

    def _get(self, url):
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode("utf-8"))

    def snapshot(self):
        """Latest weather evidence dict, or None if unreachable."""
        now = time.time()
        if self._cache is not None and now - self._cache_t < TTL_S:
            return self._cache
        try:
            alerts = self._get(
                f"https://api.weather.gov/alerts/active?point={self.lat},{self.lon}")
            events, blocking = [], []
            for f in alerts.get("features", []):
                p = f.get("properties", {})
                ev = p.get("event", "alert")
                events.append(ev)
                if any(b in ev for b in BLOCKING):
                    blocking.append(p.get("headline") or ev)
            cur = self._get(
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={self.lat}&longitude={self.lon}"
                "&current=temperature_2m,relative_humidity_2m,"
                "apparent_temperature,precipitation").get("current", {})
            snap = {
                "alerts": events,
                "blocking": blocking,
                "temp_c": cur.get("temperature_2m"),
                "humidity": cur.get("relative_humidity_2m"),
                "apparent_c": cur.get("apparent_temperature"),
                "precip_mm": cur.get("precipitation"),
            }
        except Exception:
            return self._cache  # stale beats nothing; None if never fetched
        self._cache, self._cache_t = snap, now
        return snap


def describe(snap):
    if snap is None:
        return "weather feed unreachable; deciding on local evidence alone"
    alerts = (", ".join(snap["alerts"]) if snap["alerts"]
              else "no active alerts")
    f = lambda c: None if c is None else round(c * 9.0 / 5.0 + 32.0)
    return (f"NWS at this point: {alerts}; regional now: {f(snap['temp_c'])} F, "
            f"humidity {snap['humidity']} %, feels like {f(snap['apparent_c'])} F, "
            f"precip {snap['precip_mm']} mm (Open-Meteo)")
