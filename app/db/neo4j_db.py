"""Escritura y lectura en Neo4j."""
from neo4j import GraphDatabase

from app.dominio import MARCA_GRAFO

_PROPIO = f"{{_origen: '{MARCA_GRAFO}'}}"
_BORRAR = f"MATCH (n {_PROPIO}) DETACH DELETE n"
_CONTEO_NODOS = f"MATCH (n {_PROPIO}) RETURN labels(n)[0] AS etiqueta, count(*) AS total ORDER BY etiqueta"
_CONTEO_RELACIONES = (
    f"MATCH (a {_PROPIO})-[r]->(b) "
    "RETURN labels(a)[0] AS origen, type(r) AS tipo, labels(b)[0] AS destino, "
    "count(*) AS total ORDER BY origen, tipo"
)


class AlmacenNeo4j:
    def __init__(self, host: str, puerto: int, clave: str):
        self._uri = f"bolt://{host}:{puerto}"
        self._acceso = ("neo4j", clave)

    def cargar(self, consultas: list[tuple[str, list[dict]]]) -> str:
        """Borra solo sus nodos, ejecuta las cargas y devuelve el conteo leído del motor."""
        with GraphDatabase.driver(self._uri, auth=self._acceso) as driver, driver.session() as sesion:
            sesion.run(_BORRAR).consume()
            for cypher, filas in consultas:
                sesion.run(cypher, filas=filas).consume()
            nodos = [f"(:{r['etiqueta']}) = {r['total']}" for r in sesion.run(_CONTEO_NODOS)]
            relaciones = [
                f"(:{r['origen']})-[:{r['tipo']}]->(:{r['destino']}) = {r['total']}"
                for r in sesion.run(_CONTEO_RELACIONES)
            ]
        return "\n".join(["NODOS", *nodos, "", "RELACIONES", *relaciones])
