"""Agente poblador: cantidad exacta por tabla, padres antes que hijos."""
import json

from app.agentes.generador import valor
from app.dominio import ErrorFlujo, Esquema, LlaveForanea, Tabla
from app.texto_sql import sin_markdown

INSTRUCCION = """Genera {faltan} filas nuevas para la tabla {tabla} ({motor}) que cumplan todas las restricciones.
Columnas (nombre, tipo, admite NULL): {columnas}
PK: {pk}. UNIQUE: {unicas}. CHECK: {checks}
Último error del motor: {error}
Filas ya insertadas: {ejemplos}
Devuelve solo un arreglo JSON de objetos columna->valor."""


def orden_de_carga(esquema: Esquema) -> tuple[list[Tabla], list[tuple[str, LlaveForanea]]]:
    """Orden topológico. En un ciclo, pospone una FK que admita NULL."""
    pendientes, orden, diferidas = dict(esquema), [], []
    while pendientes:
        listas = [
            t for t in pendientes.values()
            if all(fk.tabla == t.nombre or fk.tabla not in pendientes or (t.nombre, fk) in diferidas for fk in t.fks)
        ]
        if listas:
            for tabla in listas:
                orden.append(pendientes.pop(tabla.nombre))
            continue
        candidatas = [
            (t.nombre, fk) for t in pendientes.values() for fk in t.fks
            if fk.tabla in pendientes and (t.nombre, fk) not in diferidas
            and all(t.columna(c).nula for c in fk.columnas)
        ]
        if not candidatas:
            raise ErrorFlujo(f"Ciclo de FK obligatorias entre: {', '.join(pendientes)}")
        diferidas.append(candidatas[0])
    return orden, diferidas


class Poblador:
    def __init__(self, llm):
        self._llm = llm

    def poblar(self, motor, esquema: Esquema, cantidad: int, log) -> None:
        orden, diferidas = orden_de_carga(esquema)
        log("Orden de carga: " + " -> ".join(t.nombre for t in orden))
        for tabla in orden:
            omitidas = [fk for nombre, fk in diferidas if nombre == tabla.nombre]
            self._poblar_tabla(motor, esquema, tabla, cantidad, omitidas, log)
            log(f"  {tabla.nombre}: {motor.contar(tabla)} registros")
        for nombre, fk in diferidas:
            self._enlazar(motor, esquema[nombre], esquema[fk.tabla], fk)
        distintas = [f"{t.nombre}={motor.contar(t)}" for t in orden if motor.contar(t) != cantidad]
        if distintas:
            raise ErrorFlujo(f"Cantidad distinta de {cantidad}: {', '.join(distintas)}")

    def _poblar_tabla(self, motor, esquema, tabla, cantidad, omitidas, log):
        error = ""
        # 1) Generador local: rápido y determinista.
        for i in range(1, cantidad * 5 + 20):
            if motor.contar(tabla) >= cantidad:
                return
            fila = {
                c.nombre: valor(c, posicion, i, tabla)
                for posicion, c in enumerate(tabla.columnas)
                if not c.auto and c.nombre not in tabla.columnas_fk
            }
            fila.update(self._foraneas(motor, esquema, tabla, i, omitidas))
            try:
                motor.insertar(tabla, fila)
            except motor.ERROR as fallo:
                error = str(fallo)
        # 2) Restricciones que el generador no entiende: las resuelve Gemini.
        for ronda in range(3):
            faltan = cantidad - motor.contar(tabla)
            if faltan <= 0:
                return
            log(f"  {tabla.nombre}: restricción violada ({error.strip()[:120]}). Consultando a Gemini...")
            for n, propuesta in enumerate(self._filas_ia(motor, tabla, faltan, error), 1):
                validas = {c.nombre for c in tabla.columnas if not c.auto}
                fila = {k: v for k, v in propuesta.items() if k in validas}
                fila.update(self._foraneas(motor, esquema, tabla, cantidad * (ronda + 1) + n, omitidas))
                try:
                    motor.insertar(tabla, fila)
                except motor.ERROR as fallo:
                    error = str(fallo)
        if motor.contar(tabla) < cantidad:
            raise ErrorFlujo(f"No se pudo completar {tabla.nombre}: {error}")

    def _foraneas(self, motor, esquema, tabla, i, omitidas) -> dict:
        """Toma llaves existentes del padre sin repetir combinaciones en tablas puente."""
        valores, k, primero = {}, i - 1, 0
        for j, fk in enumerate(tabla.fks):
            padres = [] if fk in omitidas else motor.leer(esquema[fk.tabla])
            if not padres:
                valores.update(dict.fromkeys(fk.columnas))
                continue
            primero = primero or len(padres)
            padre = padres[(k + j + j * (k // primero)) % len(padres)]
            valores.update({c: padre[r] for c, r in zip(fk.columnas, fk.referidas)})
        return valores

    def _enlazar(self, motor, hija: Tabla, padre: Tabla, fk: LlaveForanea):
        if not hija.pk:
            return
        padres = motor.leer(padre)
        for k, fila in enumerate(motor.leer(hija)):
            cambios = {c: padres[k % len(padres)][r] for c, r in zip(fk.columnas, fk.referidas)}
            motor.actualizar(hija, cambios, {c: fila[c] for c in hija.pk})

    def _filas_ia(self, motor, tabla, faltan, error) -> list[dict]:
        respuesta = self._llm.generar(INSTRUCCION.format(
            faltan=faltan, tabla=tabla.nombre, motor=motor.dialecto, error=error,
            columnas=[(c.nombre, c.tipo, c.nula) for c in tabla.columnas if not c.auto],
            pk=tabla.pk, unicas=tabla.unicas, checks=tabla.checks,
            ejemplos=json.dumps(motor.leer(tabla)[-3:], default=str),
        ))
        try:
            filas = json.loads(sin_markdown(respuesta))
        except json.JSONDecodeError:
            return []
        return [f for f in filas if isinstance(f, dict)][:faltan] if isinstance(filas, list) else []
