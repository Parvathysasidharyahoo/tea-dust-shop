"""Start the TeaBot API locally: loads api/.env, then runs uvicorn on http://127.0.0.1:8000."""

import os
from pathlib import Path

import uvicorn

ENV_FILE = Path(__file__).with_name(".env")

if ENV_FILE.exists():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())

if __name__ == "__main__":
    uvicorn.run("teabot_api.main:app", host="127.0.0.1", port=int(os.environ.get("PORT", "8000")),
                app_dir=str(Path(__file__).parent))
