"""Ejecución de CQL con el cqlsh del contenedor (no requiere driver)."""
import re
import subprocess

from app.dominio import ErrorFlujo


class AlmacenCassandra:
    def __init__(self, contenedor: str = "poli-cassandra"):
        self.contenedor = contenedor

    def ejecutar(self, cql: str) -> str:
        orden = ["docker", "exec", "-i", "-e", "LANG=C.UTF-8", self.contenedor,
                 "cqlsh", "--encoding=utf8", "--request-timeout=60"]
        resultado = subprocess.run(
            orden, input=cql, capture_output=True, encoding="utf-8", errors="replace", timeout=600,
        )
        if resultado.returncode != 0 or re.search(r"^<stdin>:\d+:", resultado.stderr, re.MULTILINE):
            raise ErrorFlujo(f"Cassandra: {resultado.stderr.strip()[:1500]}")
        return resultado.stdout.strip()
