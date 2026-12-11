"""Punto de entrada: arma las dependencias y abre la interfaz."""
import tkinter as tk
from tkinter import messagebox

from app.agentes.corrector import Corrector
from app.agentes.gemini import Gemini
from app.agentes.modelador_cassandra import ModeladorCassandra
from app.agentes.modelador_mongo import ModeladorMongo
from app.agentes.modelador_neo4j import ModeladorNeo4j
from app.agentes.orquestador import Orquestador
from app.agentes.poblador import Poblador
from app.config import Config, leer_config
from app.db.cassandra_db import AlmacenCassandra
from app.db.mongo_db import AlmacenMongo
from app.db.neo4j_db import AlmacenNeo4j
from app.db.sql import MotorMySql, MotorPostgres
from app.ui import tema
from app.ui.ventana import Ventana


def construir(config: Config) -> Orquestador:
    llm = Gemini(config.clave_gemini, config.modelo_gemini)
    motores = {
        "postgres": MotorPostgres(config.host, config.puerto_postgres, "postgres", config.clave_db),
        "mysql": MotorMySql(config.host, config.puerto_mysql, "root", config.clave_db),
    }
    migradores = [
        ModeladorMongo(AlmacenMongo(config.host, config.puerto_mongo, config.clave_db)),
        ModeladorCassandra(AlmacenCassandra()),
        ModeladorNeo4j(AlmacenNeo4j(config.host, config.puerto_neo4j, config.clave_db)),
    ]
    return Orquestador(motores, Corrector(llm), Poblador(llm), migradores)


def main():
    config = leer_config()
    raiz = tk.Tk()
    tema.aplicar(raiz)
    Ventana(raiz, construir(config))
    if not config.clave_valida:
        messagebox.showwarning("Revisa .env", "DB_PASSWORD: mínimo 8, solo letras y números (ver .env.example)")
    raiz.mainloop()


if __name__ == "__main__":
    main()
