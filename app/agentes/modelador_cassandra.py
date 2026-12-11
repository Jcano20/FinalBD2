"""Agente columnar: una tabla por consulta, sin JOIN ni llaves foráneas."""
import json
import re
import unicodedata
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timezone

from app.dominio import Esquema, Tabla, a_basico, rol

KEYSPACE = "poliglota"


def _tipo_cql(tipo: str) -> str:
    if tipo in {"int", "integer", "bigint", "smallint", "mediumint", "tinyint", "year"}:
        return "bigint"
    if tipo in {"decimal", "numeric"}:
        return "decimal"
    if tipo in {"float", "double", "double precision", "real"}:
        return "double"
    if tipo == "datetime" or tipo.startswith("timestamp"):
        return "timestamp"
    if tipo in {"boolean", "date", "uuid"}:
        return tipo
    if tipo.endswith("blob") or tipo in {"bytea", "binary", "varbinary"}:
        return "blob"
    return "text"


def _literal(valor, tipo: str) -> str:
    if tipo == "boolean":
        return "true" if valor else "false"
    if tipo in {"bigint", "decimal", "double", "uuid"}:
        return str(valor)
    if tipo == "blob":
        return "0x" + bytes(valor).hex()
    if tipo == "timestamp" and isinstance(valor, datetime):
        if valor.tzinfo:
            valor = valor.astimezone(timezone.utc)
        return f"'{valor:%Y-%m-%dT%H:%M:%S}+0000'"
    if tipo == "date" and isinstance(valor, date):
        return f"'{valor.isoformat()}'"
    if isinstance(valor, (dict, list)):
        valor = json.dumps(valor, default=str, ensure_ascii=False)
    return "'" + str(valor).replace("'", "''") + "'"


def _nombre_tabla(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    texto = re.sub(r"\W", "_", texto)
    return texto if len(texto) <= 48 else f"{texto[:39]}_{zlib.crc32(texto.encode()):08x}"


def _col(nombre: str) -> str:
    return '"' + nombre.lower().replace('"', '""') + '"'


@dataclass
class TablaCql:
    nombre: str
    columnas: dict[str, str]  # columna -> tipo CQL
    particion: tuple[str, ...]
    agrupamiento: tuple[str, ...]
    filas: list[dict]
    consulta: str

    def crear(self) -> str:
        columnas = ", ".join(f"{_col(c)} {t}" for c, t in self.columnas.items())
        clave = "(" + ", ".join(map(_col, self.particion)) + ")"
        clave += "".join(f", {_col(c)}" for c in self.agrupamiento)
        return f"CREATE TABLE {KEYSPACE}.{self.nombre} ({columnas}, PRIMARY KEY ({clave}));"

    def insertar(self) -> list[str]:
        sentencias = []
        for fila in self.filas:
            datos = {c: v for c, v in fila.items() if v is not None}
            nombres = ", ".join(map(_col, datos))
            valores = ", ".join(_literal(v, self.columnas[c]) for c, v in datos.items())
            sentencias.append(f"INSERT INTO {KEYSPACE}.{self.nombre} ({nombres}) VALUES ({valores});")
        return sentencias


def _desnormalizar(tabla: Tabla, esquema: Esquema) -> tuple[dict[str, str], list[dict]]:
    """Añade a cada fila los atributos de sus padres."""
    columnas = {c.nombre: _tipo_cql(c.tipo) for c in tabla.columnas}
    filas = [{k: a_basico(v) for k, v in f.items()} for f in tabla.filas]
    for fk in tabla.fks:
        padre = esquema[fk.tabla]
        extra = [c for c in padre.columnas if c.nombre not in padre.pk and c.nombre not in padre.columnas_fk]
        indice = {tuple(a_basico(p[r]) for r in fk.referidas): p for p in padre.filas}
        for columna in extra:
            nombre = f"{rol(fk)}_{columna.nombre}"
            nombre = f"ref_{nombre}" if nombre in columnas else nombre
            columnas[nombre] = _tipo_cql(columna.tipo)
            for fila in filas:
                origen = indice.get(tuple(fila[c] for c in fk.columnas))
                fila[nombre] = a_basico(origen[columna.nombre]) if origen else None
    return columnas, filas


def disenar(esquema: Esquema) -> list[TablaCql]:
    """Por entidad: búsqueda por id, más un listado por cada relación."""
    diseno = []
    for tabla in esquema.values():
        columnas, filas = _desnormalizar(tabla, esquema)
        clave = tabla.pk
        if not clave:
            clave, columnas["fila_id"] = ("fila_id",), "bigint"
            for numero, fila in enumerate(filas, 1):
                fila["fila_id"] = numero
        propias = [TablaCql(
            _nombre_tabla(f"{tabla.nombre}_por_id"), columnas, clave[:1], clave[1:], filas,
            f"buscar {tabla.nombre} por {', '.join(clave)}",
        )]
        for fk in tabla.fks:
            nombre = _nombre_tabla(f"{tabla.nombre}_por_{rol(fk)}")
            if any(t.nombre == nombre for t in propias):
                nombre = _nombre_tabla(f"{tabla.nombre}_por_{'_'.join(fk.columnas)}_fk")
            nueva = TablaCql(
                nombre, columnas, fk.columnas, tuple(c for c in clave if c not in fk.columnas),
                [f for f in filas if all(f[c] is not None for c in fk.columnas)],
                f"listar {tabla.nombre} de un {rol(fk)}",
            )
            # En tablas puente la búsqueda por PK ya es este listado: no se duplica.
            propias = [t for t in propias if (t.particion, t.agrupamiento) != (nueva.particion, nueva.agrupamiento)]
            propias.append(nueva)
        diseno += propias
    return diseno


class ModeladorCassandra:
    nombre = "Cassandra"

    def __init__(self, almacen):
        self._almacen = almacen

    def migrar(self, esquema: Esquema) -> str:
        diseno = disenar(esquema)
        cql = [
            f"DROP KEYSPACE IF EXISTS {KEYSPACE};",
            f"CREATE KEYSPACE {KEYSPACE} WITH replication = {{'class': 'SimpleStrategy', 'replication_factor': 1}};",
        ]
        cql += [t.crear() for t in diseno]
        for tabla in diseno:
            cql += tabla.insertar()
        self._almacen.ejecutar("\n".join(cql))

        notas = [
            f"{t.nombre}: consulta '{t.consulta}'. Partición ({', '.join(t.particion)}), "
            f"agrupamiento ({', '.join(t.agrupamiento) or '-'})."
            for t in diseno
        ]
        verificacion = "\n".join(
            f"SELECT COUNT(*) FROM {KEYSPACE}.{t.nombre};\nSELECT * FROM {KEYSPACE}.{t.nombre} LIMIT 3;"
            for t in diseno
        )
        datos = self._almacen.ejecutar(verificacion)
        return "\n".join(["JUSTIFICACIÓN", *notas, "", "CQL", *[t.crear() for t in diseno], "",
                          "DATOS EN EL MOTOR (conteo y muestra, en el orden anterior)", datos])
