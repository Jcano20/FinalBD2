"""Agente documental: decide qué se embebe y qué se referencia."""
from datetime import date, datetime
from decimal import Decimal

from bson.decimal128 import Decimal128

from app.dominio import Esquema, Tabla, a_basico, es_puente, esta_referenciada


def _bson(valor):
    if isinstance(valor, Decimal):
        return Decimal128(valor)
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return datetime(valor.year, valor.month, valor.day)
    if isinstance(valor, list):
        return [_bson(v) for v in valor]
    if isinstance(valor, dict):
        return {k: _bson(v) for k, v in valor.items()}
    return valor


def es_embebible(tabla: Tabla, esquema: Esquema) -> bool:
    """1:N fuerte: un solo padre obligatorio y nadie más la referencia."""
    if len(tabla.fks) != 1 or esta_referenciada(tabla, esquema):
        return False
    fk = tabla.fks[0]
    return fk.tabla != tabla.nombre and all(not tabla.columna(c).nula for c in fk.columnas)


def _documento(tabla: Tabla, fila: dict) -> dict:
    documento = {k: _bson(a_basico(v)) for k, v in fila.items() if k not in tabla.pk}
    if tabla.pk:
        clave = {c: _bson(a_basico(fila[c])) for c in tabla.pk}
        documento = {"_id": clave[tabla.pk[0]] if len(tabla.pk) == 1 else clave, **documento}
    return documento


def disenar(esquema: Esquema) -> tuple[dict[str, list[dict]], list[str]]:
    """Devuelve (colecciones, justificación). No toca la base de datos."""
    embebidas = [t for t in esquema.values() if es_embebible(t, esquema)]
    propias = [t for t in esquema.values() if t not in embebidas]
    colecciones = {t.nombre: [_documento(t, f) for f in t.filas] for t in propias}
    notas = []

    for t in propias:
        destinos = ", ".join(fk.tabla for fk in t.fks)
        if es_puente(t, esquema):
            notas.append(f"{t.nombre}: REFERENCIA (N:M). Colección con los identificadores de {destinos}.")
        elif t.fks:
            motivo = "tiene hijos propios" if esta_referenciada(t, esquema) else "FK opcional o varios padres"
            notas.append(f"{t.nombre}: REFERENCIA a {destinos} por identificador ({motivo}).")
        else:
            notas.append(f"{t.nombre}: COLECCIÓN independiente.")

    for hija in embebidas:
        fk = hija.fks[0]
        padre = esquema[fk.tabla]
        grupos: dict[tuple, list[dict]] = {}
        for fila in hija.filas:
            datos = {k: _bson(a_basico(v)) for k, v in fila.items() if k not in fk.columnas}
            grupos.setdefault(tuple(fila[c] for c in fk.columnas), []).append(datos)
        for fila, documento in zip(padre.filas, colecciones[padre.nombre]):
            documento[hija.nombre] = grupos.get(tuple(fila[c] for c in fk.referidas), [])
        notas.append(f"{hija.nombre}: EMBEBIDA en {padre.nombre} (1:N fuerte: no existe sin su padre).")
    return colecciones, notas


class ModeladorMongo:
    nombre = "MongoDB"

    def __init__(self, almacen):
        self._almacen = almacen

    def migrar(self, esquema: Esquema) -> str:
        colecciones, notas = disenar(esquema)
        datos = self._almacen.cargar(colecciones)
        return "\n".join(["JUSTIFICACIÓN", *notas, "", "DATOS EN EL MOTOR", datos])
