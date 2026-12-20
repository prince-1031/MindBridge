"""Run an isolated real HTTP smoke test, with no model calls or existing data."""

import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
python = sys.executable
url = "http://127.0.0.1:18018"
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    env = dict(
        os.environ,
        DATABASE_URL="sqlite:///" + Path(tmp).as_posix() + "/app.db",
        VECTOR_DIR=str(Path(tmp) / "vec"),
        REDIS_URL="",
        CHROMA_HOST="",
        LLM_API_KEY="",
        APP_ENV="local",
        APP_TOKEN=secrets.token_hex(24),
        MB_SMOKE_PASSWORD=secrets.token_urlsafe(24),
        TRUST_PROXY="0",
    )
    subprocess.run(
        [python, "-m", "alembic", "upgrade", "head"],
        check=True,
        env=env,
        cwd=root / "backend",
    )
    after = []
    for _ in range(2):
        service = subprocess.Popen(
            [
                python,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "18018",
                "--no-access-log",
                "--no-proxy-headers",
            ],
            cwd=root / "backend",
            env=env,
        )
        try:
            for attempt in range(40):
                if service.poll() is not None:
                    raise RuntimeError("service exited")
                try:
                    urllib.request.urlopen(url + "/health", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.25)
            else:
                raise RuntimeError("service startup timeout")
            output = subprocess.check_output(
                [python, "scripts/smoke.py", url, "--local", *after],
                cwd=root,
                env=env,
                text=True,
            )
            print(output)
            after = ["--after", output.split()[4]]
        finally:
            service.terminate()
            service.wait(timeout=10)
