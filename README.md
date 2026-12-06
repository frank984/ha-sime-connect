# ha-sime-connect
<img width="1536" height="1024" alt="image" src="https://github.com/user-attachments/assets/2d152894-f424-4db1-803d-b99564696aaa" />

Bring your **SIME Connect** boiler into **Home Assistant**. The connector logs in to the SIME
cloud, reads the boiler and room-thermostat telemetry, and publishes it as `sensor.caldaia_*` and
`sensor.termostato_sime_*` entities. It can run as a Home Assistant add-on or as a plain Python
script. Optionally, and only if you opt in, it can also set the room setpoint.

> **Unofficial.** This project is not affiliated with SIME. It talks to the same private cloud API
> the SIME Connect app uses. That may be against SIME's terms of service — whether to use it is your
> call. No warranty; use at your own risk.

Tested with a SmartPlus (Giordano `PLUS` gateway) boiler. Other Giordano-based SIME devices use the
same protocol and should work; the connector discovers whatever devices are on your account.

## What you need

- A SIME Connect account (the email + password you use in the app), with your boiler already paired.
- Python 3.9+ (standard library only — no pip dependencies). The add-on brings its own Python.
- Network access from wherever the connector runs to both Home Assistant and `api.sime.it`.

## Two files you provide (never committed)

The connector reads its secrets from two files that stay on your machine. Neither is in this repo,
and `.gitignore` keeps them out.

### 1. `sime_api.json` — the SIME gateway constants

The SIME app embeds the gateway's base URL, the WSO2 Basic-auth header and a service-user login
query. These are the **same for every SIME user** and are **not** shipped here. Generate the file
from your own copy of the app bundle:

```sh
python tools/make_sime_api.py /path/to/main.js
```

`main.js` is the Cordova/Ionic bundle of the SIME app (`www/build/main.js`) from a copy you are
entitled to use. The script writes `sime_api.json` next to the connector and prints nothing
sensitive. See [`sime_api.example.json`](sime_api.example.json) for the shape.

### 2. `sime_credentials.json` — your account

```json
{ "email": "you@example.com", "password": "..." }
```

- Add-on: put it at `/share/sime_credentials.json` on the Home Assistant host (Samba/SSH).
- Standalone: put it next to the connector, or set `SIME_CREDENTIALS=/path/to/file`.

## Run it as a Home Assistant add-on

1. Copy the `addon/` folder to your HA add-ons share (e.g. `\\homeassistant.local\addons\sime_connect`).
2. Put the build payload in `addon/app/` (see [`addon/app/README.md`](addon/app/README.md)):
   - `sime_connector.py` (copy of the repo root file)
   - `sime_api.json` (the one you generated)
3. Create `/share/sime_credentials.json` with your account.
4. In Home Assistant → **Settings → Add-ons → Add-on store → ⋮ → Reload**, then install
   **SIME Connect** and start it. It reads every 3 minutes.

The add-on authenticates to Home Assistant through the Supervisor, so no token is needed there.

## Run it standalone (PC, server, cron…)

```sh
export HA_URL="http://homeassistant.local:8123"
export HA_TOKEN="<a long-lived access token>"     # or HA_TOKEN_FILE=/path/to/token.txt
python sime_connector.py --every 3                 # minutes; use --every 0 for a single read
```

Handy flags:

- `--no-ha` — read and print only, don't write to Home Assistant (good for a first test).
- `--credentials /path/to/sime_credentials.json` — override the credentials location.

## Entities it creates

A `sensor.caldaia_*` / `binary_sensor.caldaia_*` set (flow/return temperature, flow setpoint,
modulation, water pressure, DHW temperature and setpoint, fan speed, flame current, exhaust
temperature, fault code, operating hours, flame/heating/DHW/fault states), the thermostat
(`sensor.termostato_sime_temperatura`, `sensor.termostato_sime_setpoint`), and a summary
`sensor.sime_caldaia` whose attributes carry the full raw telemetry for diagnostics.

## Optional: controlling the setpoint

Reading is the default and the connector never writes unless you set it up. If you create these
Home Assistant helpers, the connector will drive the **manual** zone-1 setpoint:

- `input_boolean.caldaia_controllo_auto` — off = you steer it with a manual slider; on = the
  connector follows demand.
- `input_number.caldaia_setpoint_manuale` — the manual setpoint. On startup the connector adopts
  its value as a reference **without writing**; it only writes when you move the slider.
- When `...controllo_auto` is on: `binary_sensor.caldaia_richiesta_calore` (your "any room wants
  heat" sensor) plus `input_number.caldaia_setpoint_on` / `..._setpoint_off` (defaults 23 / 16 °C),
  with a 10-minute minimum on/off hold.

Writing only works when the **SIME zone is in MANUAL** mode on the app/thermostat, and the device
**must** be addressed with the right gateway type (SmartPlus = `GIORDANOPLUS`) or it silently
ignores the command. Details in [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## What is deliberately not in this repo

No credentials, tokens or personal data of any kind: no SIME gateway secrets, no account
email/password, no Home Assistant URL or token, no device MAC / IoT id / serial number, and no app
bundle or APK. You supply those locally; `.gitignore` keeps them out of git.

## License

[MIT](LICENSE).
