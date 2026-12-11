"""Escritura y lectura en MongoDB."""
from bson import json_util
from pymongo import MongoClient

BASE = "poliglota"


class AlmacenMongo:
    def __init__(self, host: str, puerto: int, clave: str):
        self._acceso = dict(host=host, port=puerto, username="root", password=clave, serverSelectionTimeoutMS=8000)

    def cargar(self, colecciones: dict[str, list[dict]]) -> str:
        """Reemplaza la base y devuelve lo que quedó guardado, leído del motor."""
        with MongoClient(**self._acceso) as cliente:
            cliente.drop_database(BASE)
            base = cliente[BASE]
            salida = []
            for nombre, documentos in colecciones.items():
                if documentos:
                    base[nombre].insert_many(documentos)
                muestra = json_util.dumps(base[nombre].find_one(), indent=2, ensure_ascii=False)
                salida.append(f"db.{nombre}: {base[nombre].count_documents({})} documentos\n{muestra}")
            return "\n\n".join(salida)
