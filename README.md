# ha-sime-connect

[![CI](https://github.com/frank984/ha-sime-connect/actions/workflows/ci.yml/badge.svg)](https://github.com/frank984/ha-sime-connect/actions/workflows/ci.yml)
[![Add-on version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Ffrank984%2Fha-sime-connect%2Fmain%2Fsime_connect%2Fconfig.yaml&query=%24.version&label=add-on&prefix=v&color=1d9bf0)](https://github.com/frank984/ha-sime-connect/blob/main/sime_connect/config.yaml)
[![License: MIT](https://img.shields.io/github/license/frank984/ha-sime-connect?color=green)](LICENSE)
![Architectures](https://img.shields.io/badge/arch-aarch64%20%7C%20amd64-informational)
[![Home Assistant forum](https://img.shields.io/badge/community-forum-41bdf5?logo=home-assistant&logoColor=white)](https://community.home-assistant.io/t/sime-connect-boiler-integration-add-on/1038336)

[![Open your Home Assistant instance and add this add-on repository.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Ffrank984%2Fha-sime-connect)

<img alt="SIME Connect → Home Assistant: telemetry by default, optional opt-in room-setpoint and DHW (hot water) setpoint control" src="images/banner.svg" width="100%">

Bring your **SIME Connect** boiler into **Home Assistant**. The connector logs in to the SIME
cloud, reads the boiler and room-thermostat telemetry, and publishes it as `sensor.caldaia_*` and
`sensor.termostato_sime_*` entities. It can run as a Home Assistant add-on or as a plain Python
script. Optionally, and only if you opt in, it can also set the room setpoint.


> **Unofficial project — disclaimer and limitation of liability.** This project is an independent,
> community effort. It is not affiliated with, endorsed by, or supported by SIME (Fonderie SIME
> S.p.A.) or any of its subsidiaries, and all product names and trademarks belong to their
> respective owners. It communicates with the same private cloud API used by the official SIME
> Connect application; doing so may conflict with SIME's terms of service, and it remains the sole
> responsibility of each user to verify whether such use is permitted in their own circumstances.
>
> The software is provided "as is", without warranty of any kind, express or implied, including but
> not limited to the warranties of merchantability, fitness for a particular purpose and
> non-infringement. To the maximum extent permitted by applicable law, the authors and contributors
> accept no responsibility and shall not be held liable for any direct, indirect, incidental or
> consequential damage, malfunction, loss of data, service interruption, or any effect on the
> heating appliance or on third parties, arising from the installation, configuration or use of this
> software, including the optional setpoint-control feature. By installing or using it you
> acknowledge that you do so entirely at your own risk and under your own responsibility.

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
entitled to use. The script writes `sime_connect/sime_api.json` and prints nothing sensitive. See
[`sime_api.example.json`](sime_api.example.json) for the shape. For the add-on, copy that file to
`/share/sime_api.json` on the Home Assistant host.

### 2. `sime_credentials.json` — your account

```json
{ "email": "you@example.com", "password": "..." }
```

- Add-on: put it at `/share/sime_credentials.json` on the Home Assistant host (Samba/SSH).
- Standalone: put it next to the connector, or set `SIME_CREDENTIALS=/path/to/file`.

## Install as a Home Assistant add-on (custom repository)

This is a Home Assistant **add-on**, so it installs from the **Add-on Store**, not from HACS
(HACS manages custom integrations, Lovelace cards and themes — not add-ons). Adding this repo as a
custom add-on repository is the add-on equivalent of a "custom repository".

1. Put the two files on the HA host, in `/share` (over the Samba add-on, SSH, or the File editor):
   - `/share/sime_api.json` — generated as above.
   - `/share/sime_credentials.json` — your account.
2. In Home Assistant go to **Settings → Add-ons → Add-on Store**.
3. Open the **⋮** menu (top right) → **Repositories**, paste
   `https://github.com/frank984/ha-sime-connect` and **Add**.
4. The **SIME Connect** add-on appears in the store. Install it, then **Start** it. The Supervisor
   builds the image on your device (a couple of minutes the first time) and it reads every 3 minutes.

The add-on authenticates to Home Assistant through the Supervisor, so no token is needed there. No
secrets are baked into the image — it reads them from `/share` at runtime.

## Run it standalone (PC, server, cron…)

```sh
export HA_URL="http://homeassistant.local:8123"
export HA_TOKEN="<a long-lived access token>"            # or HA_TOKEN_FILE=/path/to/token.txt
python sime_connect/sime_connector.py --every 3          # minutes; use --every 0 for a single read
```

Keep `sime_api.json` in `sime_connect/` (where `make_sime_api.py` writes it) and
`sime_credentials.json` next to it, or point at them with `SIME_API_FILE` / `SIME_CREDENTIALS`.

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

### Optional: controlling the DHW (hot water) setpoint

The connector can also set the **domestic hot water** setpoint. Create these helpers and it will
drive it:

- `input_number.caldaia_setpoint_acs` — the DHW setpoint, **min 10, max 60, step 1** (°C). On
  startup the connector adopts its value as a reference **without writing**; it only writes when you
  change it.
- `input_boolean.caldaia_controllo_acs` *(optional)* — if present, it gates the feature: the
  connector drives the DHW setpoint only while this is **on**.

Unlike the room setpoint, the DHW setpoint needs **no** MANUAL zone mode — it is a direct device
parameter. The device must still be addressed with the right gateway type (SmartPlus =
`GIORDANOPLUS`). The connector reports each cycle on `sensor.caldaia_controllo_acs_stato`.

## Community Discussion

For questions, feedback, troubleshooting, and sharing experiences, join the discussion on the 
[**Home Assistant Community Forum**](https://community.home-assistant.io/t/sime-connect-boiler-integration-add-on/1038336?u=frank984)

## License

[MIT](LICENSE).
