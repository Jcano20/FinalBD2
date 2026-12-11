"""Agente corrector: valida (sqlglot + motor real) y repara con Gemini hasta que pase."""
import sqlglot
from sqlglot.errors import SqlglotError

from app.dominio import ErrorFlujo
from app.texto_sql import dividir, sin_markdown, tablas_declaradas

INSTRUCCION = """Eres un DBA experto en {motor}. Corrige el script para que se ejecute sin errores en {motor}.
Reglas: conserva todas las tablas, columnas y relaciones; no cambies de dialecto; cambia lo mínimo.
Elimina las órdenes administrativas rechazadas por falta de permisos.
Devuelve solo el script SQL completo.

Errores:
{errores}

Script:
{script}"""


def validar_estatico(sql: str, dialecto: str) -> list[str]:
    errores = []
    for numero, sentencia in enumerate(dividir(sql), 1):
        try:
            sqlglot.parse_one(sentencia, read=dialecto)
        except SqlglotError as error:
            errores.append(f"sqlglot, sentencia {numero}: {str(error).splitlines()[0]}")
    return errores


class Corrector:
    def __init__(self, llm, intentos: int = 5):
        self._llm = llm
        self._intentos = intentos

    def corregir(self, sql: str, motor, log) -> tuple[str, list[str]]:
        """Devuelve (script válido, errores del script original). El motor real decide."""
        actual, iniciales = sql, []
        for intento in range(self._intentos + 1):
            avisos = validar_estatico(actual, motor.dialecto)
            sentencias = dividir(actual)
            errores = motor.validar(sentencias) if sentencias else ["El script no tiene sentencias."]
            perdidas = tablas_declaradas(sql) - tablas_declaradas(actual)
            if perdidas:
                errores.append(f"Faltan tablas del original: {', '.join(sorted(perdidas))}")
            if intento == 0:
                iniciales = avisos + errores
            if not errores:
                log(f"Validación real con ROLLBACK: OK ({len(sentencias)} sentencias)")
                return actual, iniciales
            if intento == self._intentos:
                break
            log(f"{len(errores)} error(es). Agente corrector (Gemini), intento {intento + 1}...")
            instruccion = INSTRUCCION.format(motor=motor.dialecto, errores="\n".join(avisos + errores), script=actual)
            actual = sin_markdown(self._llm.generar(instruccion))
        raise ErrorFlujo("No se logró corregir el script:\n" + "\n".join(errores))
