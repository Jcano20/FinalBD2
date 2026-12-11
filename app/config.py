"""Configuración leída de .env: ninguna credencial vive en el código."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    clave_db: str
    clave_gemini: str
    modelo_gemini: str
    host: str = "127.0.0.1"
    puerto_postgres: int = 5433
    puerto_mysql: int = 3307
    puerto_mongo: int = 27018
    puerto_neo4j: int = 7687

    @property
    def clave_valida(self) -> bool:
        return bool(re.fullmatch(r"[A-Za-z0-9]{8,}", self.clave_db))


def leer_config(ruta: Path = RAIZ / ".env") -> Config:
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
            clave, separador, valor = linea.partition("=")
            if separador and not clave.lstrip().startswith("#"):
                os.environ.setdefault(clave.strip(), valor.strip())
    return Config(
        clave_db=os.getenv("DB_PASSWORD", ""),
        clave_gemini=os.getenv("GEMINI_API_KEY", ""),
        modelo_gemini=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash",
    )
