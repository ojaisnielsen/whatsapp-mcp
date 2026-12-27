"""Link WhatsApp from a terminal: shows the bridge's QR codes until paired.

Run inside the container: `pair`
"""

import sys
import time

import requests
import segno

from whatsapp import WHATSAPP_API_BASE_URL, _bridge_headers


def call(method: str, path: str) -> dict:
    response = requests.request(method, f"{WHATSAPP_API_BASE_URL}{path}", headers=_bridge_headers(), timeout=10)
    response.raise_for_status()
    return response.json()


def main() -> int:
    shown = last_message = None
    while True:
        status = call("GET", "/connection")
        if status["connected"]:
            print("\nLinked and connected to WhatsApp. History keeps syncing in the background.")
            return 0
        code = status.get("qrCode")
        if code and code != shown:
            # Codes rotate; only the newest one can complete the handshake.
            print("\n" * 3 + "WhatsApp > Settings > Linked devices > Link a device\n")
            segno.make(code, error="l").terminal(compact=True)
            shown = code
        elif status["message"] != last_message:
            print(f"[{status['state']}] {status['message']}")
        last_message = status["message"]
        if status["state"] == "outdated":
            print("Update the checkout and rebuild the image, then try again.")
            return 1
        if status["state"] in ("pairing", "connecting"):
            time.sleep(1)
        else:
            call("POST", "/connection/reconnect")
            time.sleep(5)  # don't hammer WhatsApp if connecting keeps failing


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except requests.RequestException as exc:
        sys.exit(f"Bridge not reachable: {exc}")
