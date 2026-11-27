"""Crear las credenciales del entorno local."""

import os
import secrets
from pathlib import Path

env_path = Path(__file__).resolve().parents[1] / ".env"
try:
    descriptor = os.open(env_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
except FileExistsError:
    print("Se conserva la configuración local de .env")
else:
    with os.fdopen(descriptor, "w") as stream:
        for key in ("POSTGRES_PASSWORD", "RSNA_DB_PASSWORD"):
            stream.write(f"{key}={secrets.token_hex(24)}\n")
    print("Configuración local creada en .env")
