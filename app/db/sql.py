"""Conexión y ejecución sobre PostgreSQL y MySQL con una misma interfaz."""
import psycopg
import pymysql
from psycopg import sql as pg
from psycopg.rows import dict_row
from pymysql.cursors import DictCursor

from app.dominio import Tabla


class MotorSql:
    """Base común. Cada motor solo redefine lo que cambia entre dialectos."""

    dialecto = ""
    comilla = ""
    fila_vacia = ""
    filtro_esquema = ""  # condición sobre information_schema
    sql_columnas = ""
    sql_foraneas = ""
    ERROR: type[Exception] = Exception
    BASE = "poliglota"
    BASE_PRUEBA = "poliglota_validacion"
    LIMITADO = "poli_app"  # sin permisos fuera de las dos bases anteriores

    def __init__(self, host: str, puerto: int, usuario: str, clave: str):
        self._acceso = dict(host=host, port=puerto, user=usuario, password=clave)
        self._sesion = None

    def credenciales(self, base: str | None) -> dict:
        """El SQL del script nunca corre como administrador: solo base=None lo es."""
        return self._acceso if base is None else {**self._acceso, "user": self.LIMITADO}

    def conectar(self, base: str | None, autocommit: bool = True):
        raise NotImplementedError

    def recrear(self, base: str) -> None:
        raise NotImplementedError

    def ejecutar_aislada(self, cursor, sentencia: str) -> None:
        """Ejecuta sin que un fallo impida probar las sentencias siguientes."""
        cursor.execute(sentencia)

    def validar(self, sentencias: list[str]) -> list[str]:
        """Prueba real en una base desechable, dentro de una transacción con ROLLBACK."""
        self.recrear(self.BASE_PRUEBA)
        errores = []
        conexion = self.conectar(self.BASE_PRUEBA, autocommit=False)
        try:
            with conexion.cursor() as cursor:
                for numero, sentencia in enumerate(sentencias, 1):
                    try:
                        self.ejecutar_aislada(cursor, sentencia)
                    except self.ERROR as error:
                        inicio = " ".join(sentencia.split())[:60]
                        errores.append(f"Sentencia {numero} [{inicio}]: {error}")
            conexion.rollback()
        finally:
            conexion.close()
        return errores

    def materializar(self, sentencias: list[str]) -> None:
        self.cerrar()
        self.recrear(self.BASE)
        for sentencia in sentencias:
            self.consultar(sentencia)

    def consultar(self, sql: str, parametros: list | None = None) -> list[dict]:
        if self._sesion is None:
            self._sesion = self.conectar(self.BASE)
        with self._sesion.cursor() as cursor:
            cursor.execute(sql, parametros)
            return list(cursor.fetchall()) if cursor.description else []

    def cerrar(self) -> None:
        if self._sesion is not None:
            self._sesion.close()
            self._sesion = None

    def citar(self, nombre: str) -> str:
        return f"{self.comilla}{nombre.replace(self.comilla, self.comilla * 2)}{self.comilla}"

    def ruta(self, tabla: Tabla) -> str:
        return f"{self.citar(tabla.esquema)}.{self.citar(tabla.nombre)}"

    def insertar(self, tabla: Tabla, fila: dict) -> None:
        if not fila:
            self.consultar(f"INSERT INTO {self.ruta(tabla)} {self.fila_vacia}")
            return
        columnas = ", ".join(map(self.citar, fila))
        marcas = ", ".join(["%s"] * len(fila))
        self.consultar(f"INSERT INTO {self.ruta(tabla)} ({columnas}) VALUES ({marcas})", list(fila.values()))

    def actualizar(self, tabla: Tabla, cambios: dict, donde: dict) -> None:
        asignar = ", ".join(f"{self.citar(c)} = %s" for c in cambios)
        filtro = " AND ".join(f"{self.citar(c)} = %s" for c in donde)
        self.consultar(f"UPDATE {self.ruta(tabla)} SET {asignar} WHERE {filtro}", [*cambios.values(), *donde.values()])

    def leer(self, tabla: Tabla) -> list[dict]:
        orden = f" ORDER BY {', '.join(map(self.citar, tabla.pk))}" if tabla.pk else ""
        return self.consultar(f"SELECT * FROM {self.ruta(tabla)}{orden}")

    def contar(self, tabla: Tabla) -> int:
        return self.consultar(f"SELECT COUNT(*) AS total FROM {self.ruta(tabla)}")[0]["total"]


class MotorPostgres(MotorSql):
    dialecto = "postgres"
    comilla = '"'
    fila_vacia = "DEFAULT VALUES"
    filtro_esquema = "NOT IN ('pg_catalog', 'information_schema')"
    ERROR = psycopg.Error
    sql_columnas = """
        SELECT c.table_schema AS esquema, c.table_name AS tabla, c.column_name AS columna,
               CASE WHEN c.data_type IN ('USER-DEFINED', 'ARRAY') THEN c.udt_name ELSE c.data_type END AS tipo,
               c.is_nullable = 'YES' AS nula,
               c.character_maximum_length AS longitud,
               c.numeric_precision AS digitos, c.numeric_scale AS escala,
               (c.is_identity = 'YES' OR c.is_generated = 'ALWAYS'
                OR COALESCE(c.column_default, '') LIKE 'nextval(%') AS auto,
               (SELECT string_agg(quote_literal(e.enumlabel), ',' ORDER BY e.enumsortorder)
                  FROM pg_type p JOIN pg_enum e ON e.enumtypid = p.oid
                 WHERE p.typname = c.udt_name) AS opciones
          FROM information_schema.columns c
          JOIN information_schema.tables t
            ON t.table_schema = c.table_schema AND t.table_name = c.table_name
         WHERE t.table_type = 'BASE TABLE' AND c.table_schema NOT IN ('pg_catalog', 'information_schema')
         ORDER BY c.table_schema, c.table_name, c.ordinal_position
    """
    sql_foraneas = """
        SELECT DISTINCT k.table_name AS tabla, k.constraint_name AS nombre, k.column_name AS columna,
               r.table_name AS tabla_ref, r.column_name AS columna_ref, k.ordinal_position AS posicion
          FROM information_schema.referential_constraints rc
          JOIN information_schema.key_column_usage k
            ON k.constraint_schema = rc.constraint_schema AND k.constraint_name = rc.constraint_name
          JOIN information_schema.key_column_usage r
            ON r.constraint_schema = rc.unique_constraint_schema
           AND r.constraint_name = rc.unique_constraint_name
           AND r.ordinal_position = k.position_in_unique_constraint
         ORDER BY tabla, nombre, posicion
    """

    def conectar(self, base, autocommit=True):
        return psycopg.connect(
            **self.credenciales(base), dbname=base or "postgres", autocommit=autocommit,
            row_factory=dict_row, connect_timeout=10,
        )

    def recrear(self, base):
        with self.conectar(None) as conexion:
            self.asegurar_usuario(conexion)
            conexion.execute(f"DROP DATABASE IF EXISTS {self.citar(base)} WITH (FORCE)")
            conexion.execute(f"CREATE DATABASE {self.citar(base)} OWNER {self.LIMITADO}")

    def asegurar_usuario(self, conexion):
        existe = conexion.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [self.LIMITADO]).fetchone()
        conexion.execute(pg.SQL("{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
            pg.SQL("ALTER" if existe else "CREATE"), pg.Identifier(self.LIMITADO),
            pg.Literal(self._acceso["password"]),
        ))

    def ejecutar_aislada(self, cursor, sentencia):
        # En PostgreSQL un error aborta la transacción: el SAVEPOINT la mantiene viva.
        cursor.execute("SAVEPOINT prueba")
        try:
            cursor.execute(sentencia)
        except self.ERROR:
            cursor.execute("ROLLBACK TO SAVEPOINT prueba")
            raise


class MotorMySql(MotorSql):
    # El DDL de MySQL hace COMMIT implícito: por eso la validación usa una base desechable.
    dialecto = "mysql"
    comilla = "`"
    fila_vacia = "() VALUES ()"
    filtro_esquema = "= DATABASE()"
    ERROR = pymysql.MySQLError
    sql_columnas = """
        SELECT c.table_schema AS esquema, c.table_name AS tabla, c.column_name AS columna,
               CASE WHEN c.column_type = 'tinyint(1)' THEN 'boolean' ELSE c.data_type END AS tipo,
               c.is_nullable = 'YES' AS nula,
               c.character_maximum_length AS longitud,
               c.numeric_precision AS digitos, c.numeric_scale AS escala,
               (c.extra LIKE '%auto_increment%' OR c.extra LIKE '%STORED GENERATED%'
                OR c.extra LIKE '%VIRTUAL GENERATED%') AS auto,
               CASE WHEN c.data_type IN ('enum', 'set') THEN c.column_type END AS opciones
          FROM information_schema.columns c
          JOIN information_schema.tables t
            ON t.table_schema = c.table_schema AND t.table_name = c.table_name
         WHERE t.table_type = 'BASE TABLE' AND c.table_schema = DATABASE()
         ORDER BY c.table_name, c.ordinal_position
    """
    sql_foraneas = """
        SELECT table_name AS tabla, constraint_name AS nombre, column_name AS columna,
               referenced_table_name AS tabla_ref, referenced_column_name AS columna_ref,
               ordinal_position AS posicion
          FROM information_schema.key_column_usage
         WHERE table_schema = DATABASE() AND referenced_table_name IS NOT NULL
         ORDER BY tabla, nombre, posicion
    """

    def conectar(self, base, autocommit=True):
        return pymysql.connect(
            **self.credenciales(base), database=base, autocommit=autocommit,
            cursorclass=DictCursor, charset="utf8mb4", connect_timeout=10,
        )

    def recrear(self, base):
        with self.conectar(None) as conexion, conexion.cursor() as cursor:
            self.asegurar_usuario(cursor, base)
            cursor.execute(f"DROP DATABASE IF EXISTS {self.citar(base)}")
            cursor.execute(f"CREATE DATABASE {self.citar(base)}")

    def asegurar_usuario(self, cursor, base):
        cuenta = (self.LIMITADO, self._acceso["password"])
        cursor.execute("CREATE USER IF NOT EXISTS %s@'%%' IDENTIFIED BY %s", cuenta)
        cursor.execute("ALTER USER %s@'%%' IDENTIFIED BY %s", cuenta)
        # En GRANT, "_" y "%" del nombre de la base son comodines: se escapan.
        exacta = base.replace("_", r"\_")
        cursor.execute(f"GRANT ALL PRIVILEGES ON `{exacta}`.* TO %s@'%%'", (self.LIMITADO,))
