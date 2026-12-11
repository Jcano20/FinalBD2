"""Análisis léxico mínimo: comentarios, literales y separación de sentencias."""
import re

_TOKEN = re.compile(
    r"""
    (?P<comentario> --[^\n]* | (?<!\S)\#[^\n]* | /\*.*?\*/ )
  | (?P<literal> '(?:[^'\\]|\\.|'')*' )
  | (?P<dolar> \$(?P<marca>\w*)\$.*?\$(?P=marca)\$ )
  | (?P<identificador> "(?:[^"]|"")*" | `[^`]*` )
  | (?P<fin> ; )
    """,
    re.VERBOSE | re.DOTALL,
)

# Sentencias que cambiarían de base de datos o de transacción: no entran al sandbox.
_CONTROL = re.compile(
    r"(CREATE\s+DATABASE|DROP\s+DATABASE|USE\s|BEGIN\b|COMMIT\b|ROLLBACK\b|START\s+TRANSACTION|SET\s+AUTOCOMMIT)",
    re.IGNORECASE,
)


def limpiar(sql: str) -> str:
    """Quita comentarios y vacía literales para que no alteren la detección."""
    reemplazos = {"comentario": " ", "literal": "''", "dolar": "$$ $$"}
    return _TOKEN.sub(lambda m: reemplazos.get(m.lastgroup, m.group()), sql)


def dividir(sql: str) -> list[str]:
    """Sentencias ejecutables, sin comentarios ni órdenes de control."""
    sql = re.sub(r"(?im)^\s*(\\|DELIMITER\b).*$", "", sql)
    sentencias, actual, inicio = [], [], 0
    for token in _TOKEN.finditer(sql):
        actual.append(sql[inicio:token.start()])
        inicio = token.end()
        if token.lastgroup == "fin":
            sentencias.append("".join(actual))
            actual = []
        else:
            actual.append(" " if token.lastgroup == "comentario" else token.group())
    sentencias.append("".join(actual) + sql[inicio:])
    limpias = (s.strip() for s in sentencias)
    return [s for s in limpias if s and not _CONTROL.match(s)]


def es_ddl(sentencia: str) -> bool:
    return sentencia.split(None, 1)[0].upper() in {"CREATE", "ALTER", "DROP", "COMMENT", "SET"}


def tablas_declaradas(sql: str) -> set[str]:
    nombres = re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w\"`.]+)", limpiar(sql), re.I)
    return {n.split(".")[-1].strip('"`').lower() for n in nombres}


def sin_markdown(texto: str) -> str:
    bloque = re.search(r"```\w*\s*(.*?)```", texto, re.DOTALL)
    return (bloque.group(1) if bloque else texto).strip()
