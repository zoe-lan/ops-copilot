"""Start the Outlook add-in server: task pane + Copilot API on https://localhost:3000.

Outlook only loads add-ins over HTTPS with a certificate the computer trusts. Create one once with
Microsoft's developer tool (needs Node.js):

    npx office-addin-dev-certs install --days 365

That writes localhost.crt and localhost.key to ~/.office-addin-dev-certs and trusts its CA. Then run:

    python scripts/run_outlook_addin.py

Override the paths with ADDIN_CERT / ADDIN_KEY, or the port with ADDIN_PORT (the manifest expects 3000).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CERT_DIR = Path.home() / ".office-addin-dev-certs"


def main() -> int:
    cert = Path(os.getenv("ADDIN_CERT", CERT_DIR / "localhost.crt"))
    key = Path(os.getenv("ADDIN_KEY", CERT_DIR / "localhost.key"))
    port = int(os.getenv("ADDIN_PORT", "3000"))
    if not (cert.exists() and key.exists()):
        print("No development certificate found.\n"
              "Run once:  npx office-addin-dev-certs install --days 365\n"
              f"(looked for {cert} and {key})")
        return 1
    print(f"Ops Copilot add-in server: https://localhost:{port}/taskpane.html  (Ctrl+C to stop)")
    uvicorn.run("api.server:app", host="localhost", port=port, ssl_certfile=str(cert), ssl_keyfile=str(key),
                app_dir=str(ROOT), log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
