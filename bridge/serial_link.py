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
    def __init__(self, port, baud=115200):
        import serial  # pyserial, imported lazily so sim mode needs nothing
        self._ser = serial.Serial(port, baud, timeout=0.2)
        self._lock = threading.Lock()
        self._latest = None
        self._latest_at = 0.0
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
    """Software twin. Scenario: an obstacle starts close (10 cm) and clears
    at ~14 s while the room slowly warms, so scripted demos see the DENY
    path first and the ALLOW path after the obstacle clears."""

    def __init__(self):
        self._t0 = time.time()
        self._leds = {"green": 0, "yellow": 0, "red": 0}
        self._pattern = "off"

    def latest(self):
        t = time.time() - self._t0
        # Obstacle: near (10 cm) until ~14 s, far afterwards.
        if t < 14:
            distance = 10.0 + 1.5 * math.sin(t * 2.0)
        else:
            distance = 85.0 + 5.0 * math.sin(t * 0.7)
        return {
            "type": "telemetry",
            "distance_cm": round(distance, 1),
            "temp_c": round(24.0 + min(t / 30.0, 3.0), 1),
            "humidity": 41.0,
            "dht_ok": 1,
            "seq": int(t * 2),
            "_age_s": 0.05,
        }

    def send(self, obj):
        if obj.get("cmd") == "set_led":
            self._leds[obj.get("color", "red")] = obj.get("state", 0)
        elif obj.get("cmd") == "pattern":
            self._pattern = obj.get("name", "off")

    def close(self):
        pass
