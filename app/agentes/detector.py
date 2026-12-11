"""Agente detector: puntúa patrones propios de cada motor."""
import re
from dataclasses import dataclass

from app.texto_sql import limpiar

# (nombre visible, expresión, peso)
PATRONES = {
    "mysql": [
        ("AUTO_INCREMENT", r"\bAUTO_INCREMENT\b", 5),
        ("ENGINE=", r"\bENGINE\s*=", 5),
        ("`backticks`", r"`[^`]+`", 4),
        ("USE base", r"\bUSE\s+`?\w+`?\s*;", 3),
        ("CHARSET", r"\b(DEFAULT\s+)?CHARSET\b|\bCHARACTER\s+SET\b", 3),
        ("UNSIGNED", r"\bUNSIGNED\b", 3),
        ("TINYINT/MEDIUMINT/LONGTEXT", r"\b(TINYINT|MEDIUMINT|LONGTEXT|MEDIUMTEXT)\b", 3),
        ("ENUM en línea", r"(?<!AS )\bENUM\s*\(", 2),
        ("DATETIME", r"\bDATETIME\b", 2),
        ("IFNULL()", r"\bIFNULL\s*\(", 2),
        ("LIMIT a,b", r"\bLIMIT\s+\d+\s*,\s*\d+", 2),
    ],
    "postgres": [
        ("SERIAL", r"\b(SMALL|BIG)?SERIAL\b", 5),
        ("IDENTITY", r"\bGENERATED\s+(ALWAYS|BY\s+DEFAULT)\s+AS\s+IDENTITY\b", 5),
        ("CREATE EXTENSION", r"\bCREATE\s+EXTENSION\b", 5),
        ("CREATE TYPE AS ENUM", r"\bAS\s+ENUM\b", 5),
        ("::cast", r"::\s*[a-zA-Z_]\w*", 4),
        ("JSONB/BYTEA/TIMESTAMPTZ", r"\b(JSONB|BYTEA|TIMESTAMPTZ)\b", 4),
        ("ON CONFLICT", r"\bON\s+CONFLICT\b", 4),
        ("arreglo []", r"\b\w+\s*(\(\d+\))?\[\]", 4),
        ("$$ bloque", r"\$\$", 3),
        ("ILIKE", r"\bILIKE\b", 3),
        ("WITH TIME ZONE", r"\bWITH\s+TIME\s+ZONE\b", 3),
        ("RETURNING", r"\bRETURNING\b", 2),
        ("UUID", r"\bUUID\b", 2),
        ("BOOLEAN", r"\bBOOLEAN\b", 1),
    ],
}


@dataclass
class Deteccion:
    puntajes: dict[str, int]
    hallazgos: list[str]

    @property
    def dialecto(self) -> str | None:
        """None si hay empate: decide la prueba contra los motores."""
        mysql, postgres = self.puntajes["mysql"], self.puntajes["postgres"]
        if mysql == postgres:
            return None
        return "mysql" if mysql > postgres else "postgres"


def detectar(sql: str) -> Deteccion:
    limpio = limpiar(sql)
    puntajes, hallazgos = {"mysql": 0, "postgres": 0}, []
    for motor, patrones in PATRONES.items():
        for nombre, expresion, peso in patrones:
            if re.search(expresion, limpio, re.IGNORECASE):
                puntajes[motor] += peso
                hallazgos.append(f"{motor:<9} +{peso}  {nombre}")
    return Deteccion(puntajes, hallazgos)
