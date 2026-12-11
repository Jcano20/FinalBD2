"""Agente de grafos: entidades a nodos; FK y tablas puente a relaciones dirigidas."""
from datetime import datetime
from decimal import Decimal
import json

from app.dominio import MARCA_GRAFO, Esquema, LlaveForanea, Tabla, a_basico, es_puente, rol


def _propiedad(valor):
    valor = a_basico(valor)
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, datetime) and valor.tzinfo:
        return valor.isoformat()
    if isinstance(valor, dict) or (isinstance(valor, list) and any(isinstance(v, (dict, list)) for v in valor)):
        return json.dumps(valor, default=str)
    return valor


def _cita(nombre: str) -> str:
    return "`" + nombre.replace("`", "").replace("\\", "") + "`"


def etiqueta(nombre: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in nombre.split("_") if p)


def _id(tabla: Tabla, fila: dict, numero: int) -> str:
    return "|".join(str(fila[c]) for c in tabla.pk) if tabla.pk else str(numero)


def _indice(padre: Tabla, fk: LlaveForanea) -> dict[tuple, str]:
    """Valores referidos -> id del nodo padre."""
    return {tuple(f[r] for r in fk.referidas): _id(padre, f, n) for n, f in enumerate(padre.filas)}


def _relacion(origen: str, tipo: str, destino: str) -> str:
    propio = f"_origen: '{MARCA_GRAFO}'"
    return (f"UNWIND $filas AS f MATCH (a:{_cita(origen)} {{_id: f.de, {propio}}}), "
            f"(b:{_cita(destino)} {{_id: f.a, {propio}}}) "
            f"CREATE (a)-[r:{_cita(tipo)}]->(b) SET r = f.props")


def disenar(esquema: Esquema) -> tuple[list[tuple[str, list[dict]]], list[str]]:
    """Devuelve (consultas Cypher con sus datos, justificación). Primero los nodos."""
    nodos, relaciones, notas = [], [], []
    puentes = [t for t in esquema.values() if es_puente(t, esquema)]

    for tabla in esquema.values():
        if tabla in puentes:
            continue
        label = etiqueta(tabla.nombre)
        filas = [
            {"_id": _id(tabla, f, n), **{k: _propiedad(v) for k, v in f.items() if k not in tabla.columnas_fk}}
            for n, f in enumerate(tabla.filas)
        ]
        crear = f"UNWIND $filas AS f CREATE (n:{_cita(label)}) SET n = f, n._origen = '{MARCA_GRAFO}'"
        nodos.append((crear, filas))
        notas.append(f"Nodo (:{label}) <- tabla {tabla.nombre}.")
        for fk in tabla.fks:
            tipo = f"TIENE_{rol(fk).upper()}"
            indice = _indice(esquema[fk.tabla], fk)
            enlaces = []
            for n, fila in enumerate(tabla.filas):
                destino = indice.get(tuple(fila[c] for c in fk.columnas))
                if destino is not None:
                    enlaces.append({"de": _id(tabla, fila, n), "a": destino,
                                    "props": {"columna": ", ".join(fk.columnas)}})
            relaciones.append((_relacion(label, tipo, etiqueta(fk.tabla)), enlaces))
            notas.append(f"  (:{label})-[:{tipo}]->(:{etiqueta(fk.tabla)}) <- FK {', '.join(fk.columnas)}.")

    for puente in puentes:
        desde, hacia = puente.fks
        origen, destino = _indice(esquema[desde.tabla], desde), _indice(esquema[hacia.tabla], hacia)
        tipo = puente.nombre.upper()
        enlaces = [
            {"de": origen[tuple(f[c] for c in desde.columnas)], "a": destino[tuple(f[c] for c in hacia.columnas)],
             "props": {k: _propiedad(v) for k, v in f.items() if k not in puente.columnas_fk}}
            for f in puente.filas
        ]
        relaciones.append((_relacion(etiqueta(desde.tabla), tipo, etiqueta(hacia.tabla)), enlaces))
        notas.append(f"(:{etiqueta(desde.tabla)})-[:{tipo}]->(:{etiqueta(hacia.tabla)}) "
                     f"<- tabla puente {puente.nombre} (N:M), sus columnas son propiedades.")
    return nodos + relaciones, notas


class ModeladorNeo4j:
    nombre = "Neo4j"

    def __init__(self, almacen):
        self._almacen = almacen

    def migrar(self, esquema: Esquema) -> str:
        consultas, notas = disenar(esquema)
        datos = self._almacen.cargar(consultas)
        return "\n".join(["JUSTIFICACIÓN", *notas, "", "DATOS EN EL MOTOR", datos, "",
                          "Ver en http://localhost:7474 :  MATCH (n) RETURN n LIMIT 200"])
