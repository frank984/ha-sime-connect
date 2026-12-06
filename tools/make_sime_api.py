"""Generate sime_api.json from your own copy of the SIME app bundle.

The SIME gateway constants (base URL, WSO2 Basic auth header, service-user query, endpoint
paths) are embedded in the SIME Connect mobile app and are the same for every SIME user. They
are NOT distributed with this project. Extract them from your own installed app:

  1. Obtain the app bundle you are entitled to use (e.g. the `www/main.js` of the Cordova/Ionic
     app from your own device or an .apk you downloaded yourself).
  2. Run:
         python tools/make_sime_api.py path/to/main.js
     This writes sime_connect/sime_api.json (git-ignored). For the add-on, copy that file to
     /share/sime_api.json on the Home Assistant host; for standalone use it is already next to the
     connector.

Nothing is printed to the console. This script only reads the file you point it at; it does not
download anything and ships no credentials of its own.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "sime_connect" / "sime_api.json"


def build(main_js: Path) -> dict:
    js = main_js.read_text(encoding="utf-8", errors="replace")
    env = js[js.index('BASE_URL: "https://api.sime.it"') - 40:][:1600]

    def v(k):
        m = re.search(k + r'\s*:\s*["\']([^"\']+)["\']', env)
        return m.group(1) if m else None

    q = re.search(r'PATH_AUTH_WSO2 \+ (\'|")(\?grant_type=password[^"\']+)', js).group(2)
    api = {"base": v("BASE_URL"), "port": v("PORT"), "endpoint_users": v("ENDPOINT_USERS"),
           "endpoint_sf": v("ENDPOINT_SF"), "base_url_tb": v("BASE_URL_TB"),
           "gio_base_url": v("GIO_BASE_URL"), "auth_basic_wso2": v("AUTH_BASIC_WSO2"), "wso2_query": q}
    if not all(api.values()):
        sys.exit("could not find the gateway constants in the bundle (is this the app's main.js?)")
    return api


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python tools/make_sime_api.py path/to/main.js")
    src = Path(sys.argv[1])
    if not src.exists():
        sys.exit(f"file not found: {src}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build(src), indent=2), encoding="utf-8")
    print(f"wrote {OUT}  -- keep it private (git-ignored). For the add-on, copy it to /share/sime_api.json")


if __name__ == "__main__":
    main()
