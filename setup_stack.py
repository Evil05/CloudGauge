"""Create a local Grafana password on first use, without replacing a real .env."""

import os
import secrets
from pathlib import Path

env = Path(__file__).resolve().parent / ".env"
try:
    fd = os.open(env, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
except FileExistsError:
    print("Existing .env unchanged. Confirm that it sets GRAFANA_PASSWORD.")
else:
    with os.fdopen(fd, "w") as out:
        out.write("GRAFANA_PASSWORD=" + secrets.token_urlsafe(24) + "\n")
    print("Created .env. Use admin and the password in that file. Keep it private.")
