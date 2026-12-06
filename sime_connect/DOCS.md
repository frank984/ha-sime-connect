# SIME Connect add-on

Reads your SIME Connect boiler from the SIME cloud and publishes it to Home Assistant as
`sensor.caldaia_*` / `sensor.termostato_sime_*` entities, plus a summary `sensor.sime_caldaia`.
It reads every 3 minutes and authenticates to Home Assistant through the Supervisor.

## Before you start — two files in `/share`

Neither is baked into the image; put both on the HA host (Samba add-on, SSH, or the File editor),
in the `/share` folder:

1. **`/share/sime_api.json`** — the SIME gateway constants. Generate it once from your own copy of
   the SIME app bundle with `tools/make_sime_api.py` (see the repository README), then copy the
   resulting `sime_api.json` into `/share`.

2. **`/share/sime_credentials.json`** — your SIME Connect account:

   ```json
   { "email": "you@example.com", "password": "..." }
   ```

## Install

1. In Home Assistant go to **Settings → Add-ons → Add-on Store**.
2. Open the **⋮** menu (top right) → **Repositories**, paste
   `https://github.com/frank984/ha-sime-connect` and **Add**.
3. The **SIME Connect** add-on appears in the store. Install it, then **Start** it.
4. Watch the **Log** tab: it reports each read and warns if either `/share` file is missing.

## Optional: controlling the setpoint

Reading is the default; the add-on never writes to the boiler unless you create the helper entities
described in the repository README (`input_boolean.caldaia_controllo_auto`,
`input_number.caldaia_setpoint_manuale`, …) and set the SIME zone to **MANUAL**.

## Notes

- Tested with a SmartPlus (Giordano `PLUS` gateway) boiler; other Giordano-based SIME devices use
  the same protocol.
- Unofficial, not affiliated with SIME. Using non-public APIs may be against SIME's terms of
  service — your decision. No warranty.
