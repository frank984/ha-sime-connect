"""SIME Connect -> Home Assistant connector.

Reads boiler data from the SIME Connect cloud (ThingsBoard behind a WSO2 API gateway,
api.sime.it:8243) and publishes it as Home Assistant entities (sensor.caldaia_* /
sensor.termostato_sime_* / sensor.sime_caldaia). Runs as a Home Assistant add-on or as a
plain Python script on any machine that can reach Home Assistant and the SIME cloud.

It also supports an OPTIONAL, opt-in control of the room setpoint (zone 1) and of the DHW
(domestic hot water) setpoint. Control does nothing unless you create the helper entities
documented in the README; the room control additionally needs the SIME zone in MANUAL. By
default the connector only reads.

No secrets are hardcoded in this file. Two inputs are required and are NEVER stored in the
repository:

  1. SIME gateway constants -> sime_api.json
     The WSO2 Basic auth and service-user query are embedded in the SIME mobile app and are
     the same for every SIME user. Generate sime_api.json from your own copy of the app
     bundle with tools/make_sime_api.py (see README). It is git-ignored.

  2. Your SIME Connect account -> sime_credentials.json
     { "email": "you@example.com", "password": "..." }
     Add-on:     /share/sime_credentials.json
     Standalone: ./sime_credentials.json (or set SIME_CREDENTIALS=/path/to/file)
     It is git-ignored.

Home Assistant connection (standalone only; the add-on uses the Supervisor token):
  HA_URL   = http://homeassistant.local:8123
  HA_TOKEN = <long-lived access token>   (or HA_TOKEN_FILE=/path/to/token.txt)

This is an unofficial community tool. See the README disclaimer: using non-public APIs may
be against SIME's terms of service; that is your decision. Use at your own risk.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ON_ADDON = bool(os.environ.get("SUPERVISOR_TOKEN"))

# optional boiler control: minimum on/off hold so the boiler does not short-cycle
MIN_ON_MIN = 10     # once ON, stay ON at least N minutes
MIN_OFF_MIN = 10    # once OFF, stay OFF at least N minutes


def log(msg: str) -> None:
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


# --- map: SIME telemetry key -> HA entity. (sime_key, entity_id, name, unit, device_class, binary) ---
SENSORS = [
    ("heating_temperature",        "sensor.caldaia_mandata",            "Boiler flow",                "°C",  "temperature", False),
    ("heating_temperature_return", "sensor.caldaia_ritorno",            "Boiler return",              "°C",  "temperature", False),
    ("heating_temperature_set",    "sensor.caldaia_setpoint_mandata",   "Boiler flow setpoint",       "°C",  "temperature", False),
    ("flame_level",                "sensor.caldaia_modulazione",        "Boiler modulation",          "%",   None,          False),
    ("water_pressure",             "sensor.caldaia_pressione",          "Boiler water pressure",      "bar", "pressure",    False),
    ("hot_water_temperature",      "sensor.caldaia_acqua_calda_sanitaria", "Boiler DHW temperature",  "°C",  "temperature", False),
    ("hot_water_set",              "sensor.caldaia_setpoint_sanitaria", "Boiler DHW setpoint",        "°C",  "temperature", False),
    ("fan_speed",                  "sensor.caldaia_velocita_ventilatore", "Boiler fan speed",         "rpm", None,          False),
    ("flame_current",              "sensor.caldaia_corrente_di_fiamma", "Boiler flame current",       "µA",  None,          False),
    ("flow_hot_water",             "sensor.caldaia_portata_sanitaria",  "Boiler DHW flow",            "L/min", "volume_flow_rate", False),
    ("exhaust_temperature",        "sensor.caldaia_temperatura_fumi",   "Boiler exhaust temperature", "°C",  "temperature", False),
    ("fault_code",                 "sensor.caldaia_codice_guasto",      "Boiler fault code",          None,  None,          False),
    ("rpm_supply",                 "sensor.caldaia_giri_ventilatore",   "Boiler fan rpm",             "rpm", None,          False),
    ("burner_operation_hours",     "sensor.caldaia_ore_bruciatore",     "Boiler burner hours",        "h",   None,          False),
    ("ch_pump_operation_hours",    "sensor.caldaia_ore_pompa",          "Boiler pump hours",          "h",   None,          False),
    ("dhw_burner_operation_hours", "sensor.caldaia_ore_bruciatore_acs", "Boiler DHW burner hours",    "h",   None,          False),
    ("room_temperature",           "sensor.termostato_sime_temperatura", "SIME thermostat temperature", "°C", "temperature", False),
    ("room_temperature_set",       "sensor.termostato_sime_setpoint",   "SIME thermostat setpoint",   "°C",  "temperature", False),
    # binaries (device_class of the binary_sensor)
    ("flame",                      "binary_sensor.caldaia_fiamma",              "Boiler flame",             None, "heat",    True),
    ("heating_on",                 "binary_sensor.caldaia_riscaldamento_attivo", "Boiler heating active",   None, "running", True),
    ("flow_hot_water",             "binary_sensor.caldaia_sanitaria_attiva",    "Boiler DHW active",        None, "running", True),
    ("fault_indication",           "binary_sensor.caldaia_guasto",              "Boiler fault",             None, "problem", True),
]


def load_api() -> dict:
    """SIME gateway constants, from sime_api.json.

    Search order: $SIME_API_FILE, /share/sime_api.json (add-on), ./sime_api.json (next to this
    script), ./data/sime_api.json, ./sime_api.json (current dir). Generate the file with
    tools/make_sime_api.py (see README) -- it is never committed.
    """
    cands = []
    if os.environ.get("SIME_API_FILE"):
        cands.append(Path(os.environ["SIME_API_FILE"]))
    if ON_ADDON:
        cands.append(Path("/share/sime_api.json"))
    cands += [ROOT / "sime_api.json", ROOT / "data" / "sime_api.json", Path("sime_api.json")]
    for p in cands:
        if p and p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    sys.exit("sime_api.json not found -- generate it with tools/make_sime_api.py (see README)")


def load_creds(path: str | None) -> dict:
    cands = [Path(path)] if path else []
    if os.environ.get("SIME_CREDENTIALS"):
        cands.append(Path(os.environ["SIME_CREDENTIALS"]))
    if ON_ADDON:
        cands.append(Path("/share/sime_credentials.json"))
    cands += [ROOT / "sime_credentials.json", ROOT / "data" / "sime_credentials.json",
              Path("sime_credentials.json")]
    for p in cands:
        if p and p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    sys.exit('SIME credentials not found (sime_credentials.json: { "email": ..., "password": ... })')


def http(method, url, headers, body=None, form=False, timeout=30):
    data = None
    if body is not None:
        data = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
        if not form:
            headers = {**headers, "Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", "replace")
    return json.loads(raw) if raw.strip()[:1] in ("{", "[") else raw


class HA:
    """Publishes states to Home Assistant (add-on via the Supervisor, or a token when standalone)."""

    def __init__(self):
        if ON_ADDON:
            self.url, self.token = "http://supervisor/core", os.environ["SUPERVISOR_TOKEN"]
        else:
            self.url = os.environ.get("HA_URL", "").rstrip("/")
            tok = os.environ.get("HA_TOKEN")
            tok_file = os.environ.get("HA_TOKEN_FILE")
            if not tok and tok_file:
                tok = Path(tok_file).read_text(encoding="utf-8").strip()
            if not self.url or not tok:
                sys.exit("set HA_URL and HA_TOKEN (or HA_TOKEN_FILE) when running standalone")
            self.token = tok

    def set_state(self, entity, state, attrs):
        req = urllib.request.Request(f"{self.url}/api/states/{entity}", method="POST",
                                     data=json.dumps({"state": state, "attributes": attrs}).encode(),
                                     headers={"Authorization": f"Bearer {self.token}",
                                              "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()

    def get(self, entity):
        try:
            req = urllib.request.Request(f"{self.url}/api/states/{entity}",
                                         headers={"Authorization": f"Bearer {self.token}"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode())
        except Exception:
            return None


class Sime:
    def __init__(self, creds_path=None):
        self.api = load_api()
        self.creds = load_creds(creds_path)
        self.base = f'{self.api["base"]}:{self.api["port"]}'
        self.sec = None
        self.tok_iot = self.tok_sf = self.tok_brt = None
        self.account = None
        self._cmd = None          # last boiler command (auto): "on" / "off"
        self._cmd_ts = 0.0        # when it was issued
        self._man_sp = None       # last setpoint written in manual mode (°C)
        self._acs_sp = None       # last DHW (hot water) setpoint written (°C)
        self._type_cache = {}     # mac -> write type (GIORDANO / GIORDANOPLUS / GIORFULL)

    def device_type(self, dev):
        """Type to use when writing. Like the app: base from Tecnologia_IOT__c, but if the
        ThingsBoard attribute gateway_type is PLUS / HYBRID_REVOLUTION / HYBRID_SPLIT -> GIORDANOPLUS.
        CRITICAL: with the wrong type the gateway answers OK but the device IGNORES the command."""
        mac = (dev.get("Mac_Address__c") or "").lower()
        if mac in self._type_cache:
            return self._type_cache[mac]
        base = (dev.get("Tecnologia_IOT__c") or "GIORDANO").upper()
        t = "GIORFULL" if base == "GIORFULL" else "GIORDANO"
        iot = dev.get("IoT_Id__c")
        try:
            hdr = {"X-Authorization": "Bearer " + self.tok_iot, "Security": self.sec}
            attrs = http("GET", f'{self.base}{self.api["base_url_tb"]}/api/plugins/telemetry/DEVICE/{iot}/values/attributes', hdr)
            gw = next((str(a.get("value")) for a in attrs if str(a.get("key")) == "gateway_type"), None) if isinstance(attrs, list) else None
            if gw in ("PLUS", "HYBRID_REVOLUTION", "HYBRID_SPLIT"):
                t = "GIORDANOPLUS"
        except Exception:
            pass
        self._type_cache[mac] = t
        return t

    def auth(self):
        q = self.api["wso2_query"].replace(" ", "%20")
        r = http("POST", self.base + "/token" + q,
                 {"Authorization": self.api["auth_basic_wso2"],
                  "Content-Type": "application/x-www-form-urlencoded"})
        self.sec = "Bearer " + r["access_token"]
        r = http("POST", self.base + self.api["endpoint_users"] + "/login", {"Security": self.sec},
                 {"email": self.creds["email"], "password": self.creds["password"]})
        self.account = r.get("Id")
        t = r.get("App_Tokens", {})
        self.tok_iot, self.tok_sf, self.tok_brt = t.get("token_iot"), t.get("token_sf"), t.get("token_brt")

    def devices(self):
        r = http("GET", f'{self.base}{self.api["endpoint_sf"]}/data/v37.0/sobjects/Account/{self.account}/Device__r',
                 {"Authorization": "Bearer " + self.tok_sf, "Security": self.sec})
        return r.get("records", r if isinstance(r, list) else [])

    def telemetry(self, dev):
        """Wake the device (Giordano) and read telemetry from ThingsBoard. Values already unpacked."""
        hdr = {"X-Authorization": "Bearer " + self.tok_iot, "Security": self.sec}
        mac, dtype, iot = dev.get("Mac_Address__c"), dev.get("Tecnologia_IOT__c"), dev.get("IoT_Id__c")
        if (dtype or "").startswith("GIOR") and mac:
            http("GET", f'{self.base}{self.api["gio_base_url"]}/commands/init/'
                 + urllib.parse.quote(mac.lower()) + "?type=" + urllib.parse.quote(dtype), hdr)
        if not iot:
            return {}
        raw = http("GET", f'{self.base}{self.api["base_url_tb"]}/api/plugins/telemetry/DEVICE/{iot}/values/timeseries', hdr)
        out = {}
        for k, v in (raw.items() if isinstance(raw, dict) else []):
            out[k] = v[0]["value"] if isinstance(v, list) and v and isinstance(v[0], dict) else v
        return out

    def set_zone_setpoint(self, dev, celsius, mode="WINTER", green_x10=200):
        """Write the MANUAL zone-1 setpoint to the SIME cloud (room-temperature-set-man-z1).
        Like the app: body with command+value (°C x10), plus query params: type (see device_type:
        PLUS devices need GIORDANOPLUS; with the wrong type the device IGNORES the command while still
        answering OK), temperature = 'green' x10 (room_temperature_set_def_z1, fallback 200), mode, cid.
        value = °C x10 as a string (e.g. 24.0 -> '240')."""
        mac = (dev.get("Mac_Address__c") or "").lower()
        if not mac or not self.tok_brt:
            raise RuntimeError("missing mac or token_brt for the write")
        value = str(int(round(float(celsius) * 10)))[:3]
        body = [{"command": "room-temperature-set-man-z1", "values": [value]}]
        q = {"type": self.device_type(dev), "temperature": int(green_x10), "cid": uuid.uuid4().hex}
        if mode:
            q["mode"] = mode
        url = (f'{self.base}{self.api["gio_base_url"]}/commands/send/write/'
               + urllib.parse.quote(mac) + "?" + urllib.parse.urlencode(q))
        return http("POST", url, {"Authorization": "Bearer " + self.tok_brt, "Security": self.sec}, body)

    def set_dhw_setpoint(self, dev, celsius):
        """Write the DHW (domestic hot water) setpoint to the SIME cloud (DHW_SETPOINT).
        Unlike the room setpoint, the value is PLAIN °C (NOT ×10) and the write carries
        neither 'mode' nor the 'green' temperature. 'type' still must match the real gateway
        (PLUS -> GIORDANOPLUS) or the device answers OK but silently ignores the command.
        Allowed range 10-60 °C, integer. value = °C as a string (e.g. 50.0 -> '50')."""
        mac = (dev.get("Mac_Address__c") or "").lower()
        if not mac or not self.tok_brt:
            raise RuntimeError("missing mac or token_brt for the write")
        value = str(int(round(float(celsius))))
        body = [{"command": "DHW_SETPOINT", "values": [value]}]
        q = {"type": self.device_type(dev), "cid": uuid.uuid4().hex}
        url = (f'{self.base}{self.api["gio_base_url"]}/commands/send/write/'
               + urllib.parse.quote(mac) + "?" + urllib.parse.urlencode(q))
        return http("POST", url, {"Authorization": "Bearer " + self.tok_brt, "Security": self.sec}, body)

    def control(self, ha, dev, telem):
        """OPTIONAL, opt-in. With input_boolean.caldaia_controllo_auto ON, raise/lower the thermostat
        setpoint based on whether any room is calling for heat (binary_sensor.caldaia_richiesta_calore),
        with a minimum on/off hold. Does nothing if the helper entities do not exist."""
        auto = ha.get("input_boolean.caldaia_controllo_auto")
        if not auto or auto.get("state") != "on":
            # MANUAL: keep the thermostat setpoint = input_number.caldaia_setpoint_manuale.
            # Writes ONLY when you move the slider (tracked via self._man_sp): if you change it from the
            # thermostat/app the connector does not interfere until you move the slider again.
            self._cmd = None
            sp = num((ha.get("input_number.caldaia_setpoint_manuale") or {}).get("state"))
            if sp is None:
                self._man_sp = None
                return "manual (no setpoint helper)"
            if self._man_sp is None:
                # first cycle (startup or re-entering manual): adopt the value as reference WITHOUT
                # writing. A write is a device action: it happens only when you move the slider.
                self._man_sp = sp
                return f"manual: reference {sp}°C (startup, no write)"
            if self._man_sp == sp:
                return f"manual: setpoint {sp}°C"
            green = num(telem.get("room_temperature_set_def_z1")) or 200
            try:
                self.set_zone_setpoint(dev, sp, green_x10=green)
                self._man_sp = sp
                return f"manual: wrote setpoint {sp}°C"
            except urllib.error.HTTPError as e:
                if e.code == 400:                  # value already set: treat as reached
                    self._man_sp = sp
                    return f"manual: setpoint {sp}°C already ok"
                raise
        self._man_sp = None                        # back to auto: forget the last manual value
        dem = ha.get("binary_sensor.caldaia_richiesta_calore")
        if not dem or dem.get("state") in (None, "unavailable", "unknown"):
            return "demand unknown: leaving it alone"
        want = "on" if dem.get("state") == "on" else "off"
        sp_on = num((ha.get("input_number.caldaia_setpoint_on") or {}).get("state")) or 23.0
        sp_off = num((ha.get("input_number.caldaia_setpoint_off") or {}).get("state")) or 16.0
        target = sp_on if want == "on" else sp_off
        now = time.time()
        # respect the minimum hold before flipping state
        if self._cmd and want != self._cmd:
            held = (now - self._cmd_ts) / 60
            need = MIN_ON_MIN if self._cmd == "on" else MIN_OFF_MIN
            if held < need:
                return f"want {want} but holding {self._cmd} for {need - held:.0f} more min"
        # write ONLY when the state changes: avoids rewriting the same value (the cloud rejects an
        # unchanged setpoint with "Value not available") and the telemetry-delay problem.
        # Note: works only if the SIME zone is in MANUAL (otherwise the manual setpoint is not active).
        if want == self._cmd:
            return f"already {want} (setpoint {target}°C)"
        green = num(telem.get("room_temperature_set_def_z1")) or 200   # 'green' temperature x10
        try:
            self.set_zone_setpoint(dev, target, green_x10=green)
            self._cmd, self._cmd_ts = want, now
            return f"wrote setpoint {target}°C ({want})"
        except urllib.error.HTTPError as e:
            if e.code == 400:
                self._cmd, self._cmd_ts = want, now
                return f"setpoint {target}°C already ok ({want})"
            raise

    def control_dhw(self, ha, dev, telem):
        """OPTIONAL, opt-in. Keep the DHW (hot water) setpoint = input_number.caldaia_setpoint_acs.
        Writes ONLY when you move the slider (tracked via self._acs_sp), clamped to 10-60 °C; like
        the zone control it adopts the value as a reference on startup WITHOUT writing. Does nothing
        if the helper does not exist, or if input_boolean.caldaia_controllo_acs exists and is off."""
        gate = ha.get("input_boolean.caldaia_controllo_acs")
        if gate and gate.get("state") != "on":
            self._acs_sp = None
            return "disabled"
        sp = num((ha.get("input_number.caldaia_setpoint_acs") or {}).get("state"))
        if sp is None:
            self._acs_sp = None
            return "no setpoint helper"
        sp = int(round(sp))
        if not (10 <= sp <= 60):
            return f"{sp}°C out of range 10-60, ignored"
        if self._acs_sp is None:
            self._acs_sp = sp
            return f"reference {sp}°C (startup, no write)"
        if self._acs_sp == sp:
            return f"setpoint {sp}°C"
        try:
            self.set_dhw_setpoint(dev, sp)
            self._acs_sp = sp
            return f"wrote setpoint {sp}°C"
        except urllib.error.HTTPError as e:
            if e.code == 400:                  # value already set: treat as reached
                self._acs_sp = sp
                return f"setpoint {sp}°C already ok"
            raise


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def publish(ha, t):
    """Write the caldaia_* / termostato_sime_* entities + a summary sensor with the full telemetry."""
    for key, ent, name, unit, dclass, binary in SENSORS:
        if key not in t:
            continue
        if binary:
            state = "on" if num(t[key]) not in (None, 0) else "off"
            attrs = {"friendly_name": name, "device_class": dclass}
        else:
            val = num(t[key])
            state = val if val is not None else t[key]
            attrs = {"friendly_name": name}
            if unit:
                attrs["unit_of_measurement"] = unit
            if dclass:
                attrs["device_class"] = dclass
                attrs["state_class"] = "measurement"
        ha.set_state(ent, state, attrs)
    # summary: state = room temperature, full telemetry in the attributes (for diagnostics)
    ha.set_state("sensor.sime_caldaia", t.get("room_temperature", "unknown"),
                 {**t, "friendly_name": "SIME boiler", "icon": "mdi:water-boiler",
                  "unit_of_measurement": "°C", "device_class": "temperature"})


def main() -> None:
    ap = argparse.ArgumentParser(description="SIME Connect -> Home Assistant connector")
    ap.add_argument("--every", type=float, default=3, help="minutes between reads (0 = run once)")
    ap.add_argument("--credentials", help="credentials file (otherwise the default search path)")
    ap.add_argument("--no-ha", action="store_true", help="do not write to HA (print only)")
    a = ap.parse_args()
    sime = Sime(a.credentials)
    ha = None if a.no_ha else HA()
    while True:
        try:
            sime.auth()
            devs = sime.devices()
            for d in devs:
                t = sime.telemetry(d)
                name = d.get("App_Nome__c") or d.get("Name")
                if ha:
                    publish(ha, t)
                ctrl = ""
                if ha and (d.get("Tecnologia_IOT__c") or "").startswith("GIOR"):
                    try:
                        res = sime.control(ha, d, t)
                        ctrl = " | control: " + res
                    except Exception as e:
                        res = f"error: {e}"
                        ctrl = " | control " + res
                    # status entity: so you can always see what the last cycle did
                    ha.set_state("sensor.caldaia_controllo_stato", (sime._cmd or "idle"),
                                 {"friendly_name": "Boiler control: last cycle",
                                  "icon": "mdi:cog-clockwise", "last_result": res,
                                  "updated": time.strftime("%H:%M:%S")})
                    # optional DHW (hot water) setpoint control, independent of the zone control
                    try:
                        res_acs = sime.control_dhw(ha, d, t)
                        ctrl += " | acs: " + res_acs
                    except Exception as e:
                        res_acs = f"error: {e}"
                        ctrl += " | acs " + res_acs
                    ha.set_state("sensor.caldaia_controllo_acs_stato", (sime._acs_sp or "idle"),
                                 {"friendly_name": "Boiler DHW control: last cycle",
                                  "icon": "mdi:water-thermometer", "last_result": res_acs,
                                  "updated": time.strftime("%H:%M:%S")})
                log(f"{name}: room {t.get('room_temperature')}°C set {t.get('room_temperature_set')} "
                    f"flow {t.get('heating_temperature')} DHW {t.get('hot_water_temperature')} "
                    f"flame {t.get('flame')} fault {t.get('fault_code')} p {t.get('water_pressure')}{ctrl}")
        except Exception as e:
            log(f"error: {e}")
        if a.every <= 0:
            break
        time.sleep(a.every * 60)


if __name__ == "__main__":
    main()
