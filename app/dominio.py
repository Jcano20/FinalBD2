"""Modelo del esquema relacional y reglas compartidas por los agentes."""
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


MARCA_GRAFO = "poliglota"  # propiedad _origen: Neo4j solo borra lo marcado


class ErrorFlujo(Exception):
    """Error que detiene el flujo y se muestra al usuario."""


@dataclass
class Columna:
    nombre: str
    tipo: str
    nula: bool = True
    auto: bool = False  # la genera el motor: no se inserta
    longitud: int | None = None
    digitos: int | None = None
    escala: int | None = None
    opciones: tuple[str, ...] = ()  # valores de un ENUM


@dataclass(frozen=True)
class LlaveForanea:
    columnas: tuple[str, ...]
    tabla: str
    referidas: tuple[str, ...]


@dataclass
class Tabla:
    esquema: str
    nombre: str
    columnas: list[Columna] = field(default_factory=list)
    pk: tuple[str, ...] = ()
    fks: list[LlaveForanea] = field(default_factory=list)
    unicas: list[tuple[str, ...]] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    filas: list[dict] = field(default_factory=list)

    def columna(self, nombre: str) -> Columna:
        return next(c for c in self.columnas if c.nombre == nombre)

    @property
    def columnas_fk(self) -> set[str]:
        return {c for fk in self.fks for c in fk.columnas}


Esquema = dict[str, Tabla]


def esta_referenciada(tabla: Tabla, esquema: Esquema) -> bool:
    return any(fk.tabla == tabla.nombre for t in esquema.values() for fk in t.fks)


def es_puente(tabla: Tabla, esquema: Esquema) -> bool:
    """N:M: dos FK obligatorias que juntas identifican la fila."""
    if len(tabla.fks) != 2 or esta_referenciada(tabla, esquema):
        return False
    columnas = tabla.columnas_fk
    if any(tabla.columna(c).nula for c in columnas):
        return False
    return any(set(clave) == columnas for clave in [tabla.pk, *tabla.unicas])


def rol(fk: LlaveForanea) -> str:
    """id_cliente / cliente_id -> cliente."""
    return "_".join(re.sub(r"^(id|cod)_|_(id|cod)$", "", c, flags=re.I) for c in fk.columnas)


def a_basico(valor):
    """Reduce los tipos de los drivers SQL a tipos que entienden los destinos NoSQL."""
    if valor is None or isinstance(valor, (bool, int, float, str, bytes, Decimal, date, datetime)):
        return valor
    if isinstance(valor, (bytearray, memoryview)):
        return bytes(valor)
    if isinstance(valor, (list, tuple, set)):
        return [a_basico(v) for v in valor]
    if isinstance(valor, dict):
        return {str(k): a_basico(v) for k, v in valor.items()}
    return str(valor)  # time, timedelta, UUID, inet...
