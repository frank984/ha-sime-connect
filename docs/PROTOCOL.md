# SIME Connect — protocol notes

Backend = **ThingsBoard** behind a **WSO2 API gateway** at `https://api.sime.it:8243`.

The secrets embedded in the SIME app (the WSO2 Basic auth, a service user, service tokens)
are **not** reproduced here or anywhere in this repository. They live in the app's own bundle and
are read at runtime from your locally generated `sime_api.json` (see the README). They are SIME's
credentials, the same for every user, not yours.

Placeholders below (`<...>`) stand for values your `sime_api.json` supplies.

## Read sequence

1. **WSO2 gateway token**
   `POST /token<WSO2_QUERY>` with header `Authorization: <AUTH_BASIC_WSO2>`.
   `<WSO2_QUERY>` is the service-user grant query (`?grant_type=password&username=<APP_USER>&password=<APP_USER_PASSWORD>&scope=...`).
   Response: `access_token` → send it as header `Security: Bearer <access_token>` on EVERY call.

2. **User login** (the account credentials you entered)
   `POST <ENDPOINT_USERS>/login` with header `Security` and JSON body `{ "email": ..., "password": ... }`.
   Response: `{ Id, App_Stato__c, App_Tokens: { token_brt, token_iot, token_sf } }`.

3. **The account's devices**
   `GET <ENDPOINT_SF>/data/v37.0/sobjects/Account/<Id>/Device__r`
   headers `Authorization: Bearer <token_sf>` + `Security`.
   Each record carries the device's MAC (`Mac_Address__c`), IoT type (`Tecnologia_IOT__c`) and
   ThingsBoard id (`IoT_Id__c`).

4. **Telemetry** — two steps for Giordano-type devices:
   - **Wake:** `GET <GIO_BASE_URL>/commands/init/<mac lowercase>?type=<Tecnologia_IOT__c>`
     headers `X-Authorization: Bearer <token_iot>` + `Security` → `{ status: OK }`.
   - **Data:** `GET <BASE_URL_TB>/api/plugins/telemetry/DEVICE/<IoT_Id__c>/values/timeseries`
     same headers → the time series (each value `[{ts, value}]`).

## Writing (optional control)

**Room setpoint (zone 1):**
`<GIO_BASE_URL>/commands/send/write/<mac>?type=<...>&temperature=<green x10>&mode=WINTER&cid=<uuid>`
body `[{"command":"room-temperature-set-man-z1","values":["<°C x10>"]}]`,
headers `Authorization: Bearer <token_brt>` + `Security`.

**DHW (domestic hot water) setpoint:** same endpoint, but simpler —
`<GIO_BASE_URL>/commands/send/write/<mac>?type=<...>&cid=<uuid>` (NO `mode`, NO `temperature`)
body `[{"command":"DHW_SETPOINT","values":["<°C>"]}]`.
The DHW value is **plain °C, not ×10** (e.g. `"50"`), integer, allowed range **10–60 °C**. It is
independent of the heating season/zone mode (no MANUAL precondition). `type` still has to match the
gateway (SmartPlus = `GIORDANOPLUS`). Verified against a SmartPlus device: the cloud answered
`{status: OK}` and `hot_water_set` followed on the next telemetry read.

Two gotchas learned the hard way:
- **`type` must match the real gateway.** SmartPlus devices report `gateway_type = PLUS` on their
  ThingsBoard attributes and must be written as `GIORDANOPLUS`. With the wrong `type` the gateway
  answers `OK` but the device **silently ignores** the command.
- Writing the **same** value the device already holds returns **HTTP 400** ("Value not available").
  The connector treats 400 as "already set".
- The manual setpoint only takes effect when the SIME **zone is in MANUAL** mode.

## Useful telemetry keys

`room_temperature`, `room_temperature_set`, `room_temperature_set_def_z1` (the "green"/comfort
setpoint, ×10), `sanitary_mode`, `hot_water_temperature` / `hot_water_set`,
`heating_temperature` (flow), `heating_temperature_return`, `flame`, `heating_on`, `lockout`,
`fault_code`, `fault_indication`, `water_pressure`, `exhaust_temperature`, `fan_speed` / `rpm_supply`,
`flame_current` / `flame_level`, `*_operation_hours`, `outdoor_temperature` (−40.96 = no probe),
`QM` / `Qm` (max/min kW), `wifi_signal_level`, `timestamp`.

Some `*_z1` values are ×10 (`room_temperature_set_z1 = 200` → 20.0 °C). The WSO2 token expires
(`expires_in`) — re-authenticate each cycle (the connector does).
