"""Agente inspector: reconstruye el esquema desde information_schema."""
import re

from app.dominio import Columna, ErrorFlujo, Esquema, LlaveForanea, Tabla

_CLAVES = """
    SELECT tc.table_name AS tabla, tc.constraint_name AS nombre, tc.constraint_type AS clase,
           k.column_name AS columna, k.ordinal_position AS posicion
      FROM information_schema.table_constraints tc
      JOIN information_schema.key_column_usage k
        ON k.constraint_schema = tc.constraint_schema AND k.constraint_name = tc.constraint_name
       AND k.table_name = tc.table_name
     WHERE tc.constraint_type IN ('PRIMARY KEY', 'UNIQUE') AND tc.table_schema {filtro}
     ORDER BY tabla, nombre, posicion
"""
_CHECKS = """
    SELECT tc.table_name AS tabla, cc.check_clause AS clausula
      FROM information_schema.table_constraints tc
      JOIN information_schema.check_constraints cc
        ON cc.constraint_schema = tc.constraint_schema AND cc.constraint_name = tc.constraint_name
     WHERE tc.constraint_type = 'CHECK' AND tc.table_schema {filtro}
"""


def _texto(valor) -> str:
    return valor.decode() if isinstance(valor, bytes) else str(valor)


def _agrupar(filas: list[dict]) -> dict[tuple, list[dict]]:
    grupos: dict[tuple, list[dict]] = {}
    for fila in filas:
        grupos.setdefault((_texto(fila["tabla"]), _texto(fila["nombre"])), []).append(fila)
    return grupos


def inspeccionar(motor) -> Esquema:
    esquema: Esquema = {}
    for f in motor.consultar(motor.sql_columnas):
        nombre, espacio = _texto(f["tabla"]), _texto(f["esquema"])
        tabla = esquema.setdefault(nombre, Tabla(espacio, nombre))
        if tabla.esquema != espacio:
            raise ErrorFlujo(f"Hay dos tablas llamadas {nombre} en esquemas distintos.")
        opciones = re.findall(r"'((?:[^']|'')*)'", _texto(f["opciones"])) if f["opciones"] else []
        tabla.columnas.append(Columna(
            _texto(f["columna"]), _texto(f["tipo"]).lower(), bool(f["nula"]), bool(f["auto"]),
            f["longitud"], f["digitos"], f["escala"], tuple(o.replace("''", "'") for o in opciones),
        ))

    for (nombre, _), filas in _agrupar(motor.consultar(_CLAVES.format(filtro=motor.filtro_esquema))).items():
        columnas = tuple(_texto(f["columna"]) for f in filas)
        if _texto(filas[0]["clase"]) == "PRIMARY KEY":
            esquema[nombre].pk = columnas
        else:
            esquema[nombre].unicas.append(columnas)

    for (nombre, _), filas in _agrupar(motor.consultar(motor.sql_foraneas)).items():
        esquema[nombre].fks.append(LlaveForanea(
            tuple(_texto(f["columna"]) for f in filas),
            _texto(filas[0]["tabla_ref"]),
            tuple(_texto(f["columna_ref"]) for f in filas),
        ))

    for f in motor.consultar(_CHECKS.format(filtro=motor.filtro_esquema)):
        if _texto(f["tabla"]) in esquema:
            esquema[_texto(f["tabla"])].checks.append(_texto(f["clausula"]))

    for tabla in esquema.values():  # FK en el orden de sus columnas
        orden = [c.nombre for c in tabla.columnas]
        tabla.fks.sort(key=lambda fk: orden.index(fk.columnas[0]))
    return esquema


def describir(esquema: Esquema) -> str:
    bloques = []
    for t in esquema.values():
        filas = f"  ({len(t.filas)} registros)" if t.filas else ""
        lineas = [f"TABLA {t.nombre}{filas}", f"  PK: {', '.join(t.pk) or 'sin PK'}"]
        lineas += [f"  FK: {', '.join(k.columnas)} -> {k.tabla}({', '.join(k.referidas)})" for k in t.fks]
        lineas += [f"    {c.nombre:<22} {c.tipo:<28} {'NULL' if c.nula else 'NOT NULL'}" for c in t.columnas]
        bloques.append("\n".join(lineas))
    total_fk = sum(len(t.fks) for t in esquema.values())
    return f"{len(esquema)} tablas, {total_fk} llaves foráneas\n\n" + "\n\n".join(bloques)
