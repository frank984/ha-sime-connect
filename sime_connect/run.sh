#!/usr/bin/with-contenv sh
# with-contenv: SUPERVISOR_TOKEN and TZ come from the s6 container environment.
# SIME Connect connector: reads the boiler from the SIME cloud every 3 minutes and updates the
# sensor.caldaia_* / sensor.termostato_sime_* entities in Home Assistant.
# Two files you place on the HA host (over Samba/SSH), never baked into the image:
#   /share/sime_api.json          SIME gateway constants (tools/make_sime_api.py, see README)
#   /share/sime_credentials.json  { "email": ..., "password": ... }
if [ ! -f /share/sime_api.json ]; then
  echo "ERROR: /share/sime_api.json missing -- generate it with tools/make_sime_api.py and copy it to /share (see README)"
fi
if [ ! -f /share/sime_credentials.json ]; then
  echo "WARNING: /share/sime_credentials.json missing  { \"email\": ..., \"password\": ... }"
fi
cd /app
exec python3 -u /app/sime_connector.py --every 3
