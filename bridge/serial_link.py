"""Serial link to the Evidence Sentinel ESP32, plus a software twin.

SerialLink talks to the real board over USB serial (JSON lines, 115200).
SimLink generates plausible telemetry with no hardware attached, so the
governor, agent, and demo can run anywhere. Both expose the same interface:

    link.latest() -> dict | None      most recent telemetry (with _age_s)
    link.send(dict)                   send one command object to the device
    link.close()
"""
import json
import math
import threading
import time


def autodetect_port():
    """Return the first likely ESP32 serial port, or None."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    for p in list_ports.comports():
        desc = (p.description or "") + (p.manufacturer or "")
        if any(k in desc for k in ("CP210", "CH340", "CH910", "Espressif", "USB Serial", "UART")):
            return p.device
    ports = [p.device for p in list_ports.comports()]
    return ports[0] if ports else None


class SerialLink:
    is_sim = False

    def __init__(self, port, baud=115200):
        import serial  # pyserial, imported lazily so sim mode needs nothing
        self._ser = serial.Serial(port, baud, timeout=0.2)
        self._lock = threading.Lock()
        self._latest = None
        self._latest_at = 0.0
        self._scan = []
        self._scan_at = 0.0
        self._closed = False
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()
        time.sleep(0.3)  # let the reader settle

    def _reader(self):
        buf = b""
        while not self._closed:
            try:
                chunk = self._ser.read(256)
            except Exception:
                break
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    obj = json.loads(line.decode("utf-8", "replace"))
                except Exception:
                    continue
                if obj.get("type") == "telemetry":
                    with self._lock:
                        self._latest = obj
                        self._latest_at = time.time()
                elif obj.get("type") == "scan":
                    with self._lock:
                        if obj.get("angle") == 15:
                            self._scan = []
                        self._scan.append({"angle": obj.get("angle"),
                                           "distance_cm": obj.get("distance_cm")})
                        self._scan_at = time.time()

    def latest_scan(self):
        with self._lock:
            if not self._scan:
                return None
            valid = [p for p in self._scan if p["distance_cm"] is not None and p["distance_cm"] >= 0]
            return {
                "points": list(self._scan),
                "min_distance_cm": min((p["distance_cm"] for p in valid), default=None),
                "closest_angle": min(valid, key=lambda p: p["distance_cm"])["angle"] if valid else None,
                "_age_s": time.time() - self._scan_at,
            }

    def latest(self):
        with self._lock:
            if self._latest is None:
                return None
            out = dict(self._latest)
            out["_age_s"] = time.time() - self._latest_at
            return out

    def send(self, obj):
        self._ser.write((json.dumps(obj) + "\n").encode())

    def close(self):
        self._closed = True
        try:
            self._ser.close()
        except Exception:
            pass


class SimLink:
    """Software twin, storm scenario: the street starts dry (range 85 cm
    from a sensor mounted 100 cm up, so ~15 cm standing water at most),
    floodwater rises from ~10 s to ~32 s (range falls to ~45 cm = ~55 cm
    of water), then recedes. Temperature and humidity climb gently."""

    is_sim = True

    def __init__(self):
        self._t0 = time.time()
        self._leds = {"green": 0, "yellow": 0, "red": 0}
        self._pattern = "off"
        self._scan = None
        self._scan_at = 0.0

    def latest(self):
        t = time.time() - self._t0
        if 10 <= t < 32:
            distance = 45.0 + 2.0 * math.sin(t * 1.5)   # flooded
            soil = 1250                                  # saturated ground
        else:
            distance = 85.0 + 3.0 * math.sin(t * 0.7)   # passable
            soil = 2500                                  # dry ground
        return {
            "type": "telemetry",
            "distance_cm": round(distance, 1),
            "temp_c": round(29.0 + min(t / 60.0, 2.0), 1),
            "humidity": round(68.0 + min(t / 30.0, 10.0), 1),
            "soil_raw": soil,
            "gas_raw": int(650 + 40 * math.sin(t * 0.9)),
            "dht_ok": 1,
            "seq": int(t * 2),
            "_age_s": 0.05,
        }

    def send(self, obj):
        if obj.get("cmd") == "set_led":
            self._leds[obj.get("color", "red")] = obj.get("state", 0)
        elif obj.get("cmd") == "pattern":
            self._pattern = obj.get("name", "off")
        elif obj.get("cmd") == "sweep":
            t = time.time() - self._t0
            points = []
            for a in range(15, 166, 15):
                if 10 <= t < 32:  # floodwater across the arc
                    d = 45.0 + abs(a - 90) * 0.35
                else:
                    d = 85.0 + abs(a - 90) * 0.2
                points.append({"angle": a, "distance_cm": round(d, 1)})
            self._scan = points
            self._scan_at = time.time()

    def latest_scan(self):
        if not self._scan:
            return None
        valid = [p for p in self._scan if p["distance_cm"] >= 0]
        return {
            "points": list(self._scan),
            "min_distance_cm": min(p["distance_cm"] for p in valid),
            "closest_angle": min(valid, key=lambda p: p["distance_cm"])["angle"],
            "_age_s": time.time() - self._scan_at,
        }

    def close(self):
        pass
