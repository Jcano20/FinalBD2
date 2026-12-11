"""Valores sintéticos según tipo, longitud, ENUM y CHECK simples."""
import json
import re
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.dominio import Columna, Tabla

ENTEROS = {"int", "integer", "bigint", "smallint", "mediumint", "tinyint"}
DECIMALES = {"decimal", "numeric"}
REALES = {"float", "double", "double precision", "real"}
BINARIOS = {"bytea", "blob", "tinyblob", "mediumblob", "longblob", "binary", "varbinary"}


def _normalizar(clausula: str) -> str:
    """Iguala la escritura de un CHECK en PostgreSQL y MySQL."""
    clausula = re.sub(r"_utf8\w*(?=\\?')", "", clausula).replace("\\", "")
    clausula = re.sub(r"::\s*(character varying|double precision|timestamp \w+ time zone|\w+)(\[\])?", "", clausula)
    return re.sub(r"[()\"`]", " ", clausula)


def pistas(columna: Columna, tabla: Tabla) -> tuple[list[str], float | None, float | None]:
    """(valores permitidos, mínimo, máximo) de los CHECK que solo usan esta columna."""
    opciones, minimo, maximo = [], None, None
    for clausula in tabla.checks:
        texto = _normalizar(clausula)
        sin_literales = re.sub(r"'[^']*'", " ", texto)
        usadas = {c.nombre for c in tabla.columnas
                  if re.search(rf"(?<!\w){re.escape(c.nombre)}(?!\w)", sin_literales, re.I)}
        if usadas != {columna.nombre}:
            continue
        if re.search(r"=|\bin\b", sin_literales, re.I) and not re.search(r"<|>|!|~|\b(not|like)\b", sin_literales, re.I):
            opciones += re.findall(r"'([^']*)'", texto)
        rango = re.search(r"between\s+'?(-?[\d.]+)'?\s+and\s+'?(-?[\d.]+)", texto, re.I)
        if rango:
            minimo, maximo = float(rango[1]), float(rango[2])
        for signo, numero in re.findall(r"(>=|<=|>|<)\s*'?\s*(-?\d+(?:\.\d+)?)", texto):
            if signo.startswith(">"):
                minimo = float(numero) + (signo == ">")
            else:
                maximo = float(numero) - (signo == "<")
    return opciones, minimo, maximo


def _base36(numero: int) -> str:
    digitos, salida = "0123456789abcdefghijklmnopqrstuvwxyz", ""
    while numero:
        numero, resto = divmod(numero, 36)
        salida = digitos[resto] + salida
    return salida or "0"


def _numero(i: int, posicion: int, minimo: float | None, maximo: float | None) -> int:
    if maximo is not None:
        base = int(minimo) if minimo is not None else min(1, int(maximo))
        return base + (i - 1) % (int(maximo) - base + 1)
    if minimo is not None:
        return int(minimo) + i - 1 + posicion
    return i + posicion


def valor(columna: Columna, posicion: int, i: int, tabla: Tabla):
    """Valor de la fila i. La posición hace que columnas posteriores sean mayores."""
    opciones, minimo, maximo = pistas(columna, tabla)
    opciones = list(columna.opciones) or opciones
    if opciones:
        return opciones[(i - 1) % len(opciones)]
    tipo = columna.tipo
    if tipo in ENTEROS or tipo in {"int2", "int4", "int8"}:
        return _numero(i, posicion, minimo, maximo)
    if tipo == "year":
        return 2000 + i % 30
    if tipo in DECIMALES:
        numero = _numero(i * 10, posicion, minimo, maximo)
        if columna.digitos:
            tope = 10 ** (columna.digitos - (columna.escala or 0))
            numero = numero % tope or 1
        return Decimal(numero)
    if tipo in REALES:
        return float(_numero(i * 10, posicion, minimo, maximo))
    if tipo in {"boolean", "bool", "bit"}:
        return i % 2 == 0
    if tipo == "date":
        return date(2025, 1, 1) + timedelta(days=i + posicion)
    if tipo == "datetime" or tipo.startswith("timestamp"):
        return datetime(2025, 1, 1, 8) + timedelta(days=i + posicion, minutes=i)
    if tipo.startswith("time"):
        return f"{8 + i % 10:02d}:{(i + posicion) % 60:02d}:00"
    if tipo == "interval":
        return f"{i} days"
    if tipo == "uuid":
        return str(uuid.uuid5(uuid.NAMESPACE_OID, f"{tabla.nombre}.{columna.nombre}.{i}"))
    if tipo in {"json", "jsonb"}:
        return json.dumps({"n": i})
    if tipo in BINARIOS:
        return str(i).encode()
    if tipo == "inet":
        return f"10.0.0.{i}"
    if tipo.startswith("_"):  # arreglo de PostgreSQL
        return [i] if tipo.startswith("_int") else [f"{columna.nombre}_{i}"]

    nombre = columna.nombre.lower()
    if "mail" in nombre or "correo" in nombre:
        texto = f"usuario{i}@ejemplo.com"
    elif re.search("telefono|celular|phone", nombre):
        texto = f"300{i:07d}"
    else:
        texto = f"{columna.nombre}_{i}"
    if columna.longitud and len(texto) > columna.longitud:
        marca = _base36(i)[-columna.longitud:]
        texto = texto[:columna.longitud - len(marca)] + marca
    return texto
