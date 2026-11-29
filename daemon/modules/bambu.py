"""Bambu module: live status of a Bambu Lab printer, for the board's Printer screen.

Read-only, LAN mode only: the printer runs an MQTT broker on port 8883 (TLS, self-signed) whenever
LAN Only Mode or Developer Mode is on. No Bambu account or cloud is involved. You need the printer's
IP address, serial number and access code, all shown on the printer's own screen
(Settings > WLAN / Network). The daemon only sends one request, the initial full-state dump (`pushall`).

Config:
  bambu_ip, bambu_serial          printer address and serial number
  bambu_access_code               the 8 character LAN access code (or the file ~/.config/clawticker/bambu_access_code)

Payload block ("bm"), keys present only once the printer has reported them:
  "ok": true            MQTT link is up
  "st": "RUNNING"       gcode state: IDLE, PREPARE, RUNNING, PAUSE, FINISH, FAILED
  "pct": 42             print progress in percent
  "eta": 83             minutes remaining
  "ly": 120, "lt": 340  current layer / total layers
  "nz": 220.0, "nzt": 220   nozzle temperature now / target
  "bed": 60.0, "bedt": 60   bed temperature now / target
  "name": "benchy"      job name
"""
import json
import os
import threading
import time

from . import mqtt_lite

MQTT_PORT = 8883
RECONNECT_DELAY = 5.0
ACCESS_CODE_FILE = os.path.expanduser("~/.config/clawticker/bambu_access_code")

_lock = threading.Lock()
_state = {}        # merged `print` object: the printer sends partial updates, a full dump only after pushall
_connected = False
_started = False


def _log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] bambu: {msg}", flush=True)


def merge_report(state, raw):
    """Fold one MQTT message body into `state`. Returns True if it carried print data."""
    try:
        obj = json.loads(raw.decode("utf-8", "ignore"))
    except ValueError:
        return False
    report = obj.get("print") if isinstance(obj, dict) else None
    if not isinstance(report, dict):
        return False
    state.update(report)
    return True


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def block_from_state(state, connected):
    """The "bm" payload block for a merged printer state, or None if nothing has arrived yet."""
    if not state:
        return None
    b = {"ok": bool(connected)}
    if "gcode_state" in state:
        b["st"] = str(state["gcode_state"] or "")
    if "mc_percent" in state:
        b["pct"] = max(0, min(100, int(_num(state["mc_percent"]))))
    if "mc_remaining_time" in state:
        b["eta"] = max(0, int(_num(state["mc_remaining_time"])))
    if "layer_num" in state:
        b["ly"] = int(_num(state["layer_num"]))
    if "total_layer_num" in state:
        b["lt"] = int(_num(state["total_layer_num"]))
    if "nozzle_temper" in state:
        b["nz"] = round(_num(state["nozzle_temper"]), 1)
    if "nozzle_target_temper" in state:
        b["nzt"] = int(_num(state["nozzle_target_temper"]))
    if "bed_temper" in state:
        b["bed"] = round(_num(state["bed_temper"]), 1)
    if "bed_target_temper" in state:
        b["bedt"] = int(_num(state["bed_target_temper"]))
    name = state.get("subtask_name") or state.get("gcode_file") or ""
    if name:
        b["name"] = os.path.splitext(os.path.basename(str(name)))[0][:24]
    return b


def _run(ip, serial, code):
    global _connected
    while True:
        client = mqtt_lite.Client(ip, MQTT_PORT, f"clawticker-{serial}", "bblp", code)

        def on_message(_topic, payload):
            with _lock:
                merge_report(_state, payload)
        client.on_message = on_message
        try:
            client.connect()
            client.subscribe(f"device/{serial}/report")
            client.publish(f"device/{serial}/request", json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}))
            _connected = True
            _log("connected")
            client.loop()
        except (OSError, ConnectionError) as e:
            _log(f"link error: {e}")
        finally:
            _connected = False
            client.close()
        time.sleep(RECONNECT_DELAY)


def _access_code(cfg):
    code = cfg.get("bambu_access_code") or os.environ.get("BAMBU_ACCESS_CODE", "")
    if not code:
        try:
            with open(ACCESS_CODE_FILE, encoding="utf-8") as f:
                code = f.read().strip()
        except OSError:
            pass
    return code


def start(cfg):
    global _started
    ip, serial, code = cfg.get("bambu_ip", ""), cfg.get("bambu_serial", ""), _access_code(cfg)
    if not (ip and serial and code):
        _log("not configured: set bambu_ip, bambu_serial and bambu_access_code in the config. The Printer screen stays hidden")
        return
    if not _started:
        _started = True
        threading.Thread(target=_run, args=(ip, serial, code), daemon=True, name="bambu-mqtt").start()


def add_fields(payload, cfg):
    with _lock:
        block = block_from_state(dict(_state), _connected)
    if block:
        payload["bm"] = block
