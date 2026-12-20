"""Generate a private, local Compose environment once. Refuse to overwrite."""

import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent
config = (root / ".env.example").read_text(encoding="utf8")
for key in ["APP_TOKEN", "MYSQL_PASSWORD", "MYSQL_ROOT_PASSWORD"]:
    config = config.replace(key + "=\n", key + "=" + secrets.token_hex(24) + "\n")
with open(
    root / ".env", "x", encoding="utf8", opener=lambda p, f: os.open(p, f, 0o600)
) as out:
    out.write(config)
print("Created .env. Use APP_TOKEN once to set up the workspace owner.")
