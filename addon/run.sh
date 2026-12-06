#!/usr/bin/with-contenv sh
# with-contenv: SUPERVISOR_TOKEN and TZ come from the s6 container environment.
# SIME Connect connector: reads the boiler from the SIME cloud every 3 minutes and updates the
# sensor.caldaia_* / sensor.termostato_sime_* entities in Home Assistant.
# User account credentials: /share/sime_credentials.json  (create it over Samba/SSH).
# SIME gateway constants: /app/sime_api.json  (generated with tools/make_sime_api.py, see README).
if [ ! -f /share/sime_credentials.json ]; then
  echo "WARNING: /share/sime_credentials.json missing  { \"email\": ..., \"password\": ... }"
fi
if [ ! -f /app/sime_api.json ]; then
  echo "ERROR: /app/sime_api.json missing -- generate it with tools/make_sime_api.py before building"
fi
cd /app
exec python3 -u /app/sime_connector.py --every 3
