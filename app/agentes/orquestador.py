"""Orquestador: ejecuta las seis fases y publica eventos para la interfaz."""
from app.agentes.detector import Deteccion, detectar
from app.agentes.inspector import describir, inspeccionar
from app.dominio import ErrorFlujo
from app.texto_sql import dividir, es_ddl

FASES = 6


class Orquestador:
    def __init__(self, motores: dict, corrector, poblador, migradores: list):
        self._motores = motores
        self._corrector = corrector
        self._poblador = poblador
        self._migradores = migradores

    def ejecutar(self, sql: str, cantidad: int, emitir) -> None:
        def log(mensaje):
            emitir("log", mensaje)

        def fase(numero, agente):
            emitir("progreso", (numero - 1, agente))
            log(f"[{numero}/{FASES}] {agente}")

        fase(1, "Agente detector y corrector")
        deteccion = detectar(sql)
        dialecto = deteccion.dialecto or self._desempatar(sql, log)
        emitir("dialecto", self._informe(deteccion, dialecto))
        motor = self._motores[dialecto]
        try:
            corregido, errores = self._corrector.corregir(sql, motor, log)
            emitir("corregido", corregido)
            emitir("dialecto", self._informe(deteccion, dialecto, errores))

            fase(2, "Agente inspector")
            motor.materializar([s for s in dividir(corregido) if es_ddl(s)])
            esquema = inspeccionar(motor)
            if not esquema:
                raise ErrorFlujo("El script no crea ninguna tabla.")
            emitir("esquema", describir(esquema))

            fase(3, "Agente poblador")
            self._poblador.poblar(motor, esquema, cantidad, log)
            for tabla in esquema.values():
                tabla.filas = motor.leer(tabla)
            emitir("esquema", describir(esquema))
        finally:
            motor.cerrar()

        for numero, migrador in enumerate(self._migradores, 4):
            fase(numero, f"Agente {migrador.nombre}")
            emitir(migrador.nombre, migrador.migrar(esquema))
        emitir("progreso", (FASES, "Flujo completado"))
        log("Flujo completado.")

    def _desempatar(self, sql: str, log) -> str:
        log("Empate de patrones: se prueba el script en ambos motores.")
        errores = {d: len(m.validar(dividir(sql))) for d, m in self._motores.items()}
        return min(errores, key=errores.get)

    @staticmethod
    def _informe(deteccion: Deteccion, dialecto: str, errores: list[str] | None = None) -> str:
        puntos = deteccion.puntajes
        lineas = [
            f"Dialecto detectado: {dialecto.upper()}",
            f"Puntaje: MySQL {puntos['mysql']} | PostgreSQL {puntos['postgres']}",
            "", "Patrones encontrados:", *(deteccion.hallazgos or ["ninguno (SQL estándar)"]),
        ]
        if errores is not None:
            lineas += ["", "Errores del script original:", *(errores or ["ninguno"])]
        return "\n".join(lineas)
