# Add-on build payload

The Dockerfile copies this `app/` folder into the image at `/app`. Before building the add-on,
put two files here (both are git-ignored, so they are never committed):

1. `sime_connector.py` — copy it from the repository root:

   ```sh
   cp ../../sime_connector.py ./sime_connector.py
   ```

2. `sime_api.json` — generate it from your own SIME app bundle (see the top-level README):

   ```sh
   python ../../tools/make_sime_api.py /path/to/main.js
   cp ../../sime_api.json ./sime_api.json
   ```

Your SIME account credentials do **not** go here — they go in `/share/sime_credentials.json`
on the Home Assistant host.
