"""Vista Tkinter. El flujo corre en un hilo y habla con la ventana por una cola."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.dominio import ErrorFlujo
from app.ui import tema

MINIMO, MAXIMO = 1, 50
PESTANAS = {"dialecto": "Dialecto", "esquema": "Esquema", "MongoDB": "MongoDB",
            "Cassandra": "Cassandra", "Neo4j": "Neo4j"}


def _escribir(area: tk.Text, contenido: str, agregar: bool = False) -> None:
    area.configure(state="normal")
    if not agregar:
        area.delete("1.0", "end")
    area.insert("end", contenido)
    area.configure(state="disabled")
    if agregar:
        area.see("end")


class Ventana(ttk.Frame):
    def __init__(self, raiz: tk.Tk, orquestador):
        super().__init__(raiz)
        self._orquestador = orquestador
        self._eventos: queue.Queue = queue.Queue()
        self._sql = ""
        self._corregido = ""
        self._areas: dict[str, tk.Text] = {}
        raiz.title("Persistencia Políglota")
        raiz.geometry("1100x650")
        raiz.minsize(900, 520)
        self.pack(fill="both", expand=True)
        self._crear_cabecera()
        self._crear_controles()
        self._crear_pestanas()
        self.after(100, self._atender)

    def _crear_cabecera(self):
        cabecera = ttk.Frame(self, style="Cabecera.TFrame", padding=(18, 12))
        cabecera.pack(fill="x")
        ttk.Label(cabecera, text="PERSISTENCIA POLÍGLOTA", style="Titulo.TLabel").pack(side="left")
        ttk.Label(cabecera, text="SQL  →  MongoDB · Cassandra · Neo4j", style="Sub.TLabel").pack(side="right")
        tk.Frame(self, height=3, bg=tema.ACENTO).pack(fill="x")

    def _crear_controles(self):
        fila = ttk.Frame(self, padding=(18, 12, 18, 6))
        fila.pack(fill="x")
        self._boton_cargar = ttk.Button(fila, text="Cargar .sql", command=self._cargar)
        self._boton_cargar.pack(side="left")
        self._archivo = ttk.Label(fila, text="Sin archivo", style="Tenue.TLabel")
        self._archivo.pack(side="left", padx=12)
        self._boton_ejecutar = ttk.Button(fila, text="Ejecutar flujo", style="Principal.TButton",
                                          command=self._ejecutar, state="disabled")
        self._boton_ejecutar.pack(side="right")
        self._cantidad = tk.StringVar(value="10")
        solo_digitos = (self.register(lambda t: t == "" or (t.isdigit() and len(t) <= 2)), "%P")
        ttk.Spinbox(fila, from_=MINIMO, to=MAXIMO, width=5, textvariable=self._cantidad,
                    validate="key", validatecommand=solo_digitos).pack(side="right", padx=12)
        ttk.Label(fila, text=f"Registros por tabla ({MINIMO}-{MAXIMO})").pack(side="right")

        estado = ttk.Frame(self, padding=(18, 4, 18, 10))
        estado.pack(fill="x")
        self._barra = ttk.Progressbar(estado, maximum=6)
        self._barra.pack(side="left", fill="x", expand=True)
        self._estado = ttk.Label(estado, text="Listo", style="Tenue.TLabel", width=34, anchor="e")
        self._estado.pack(side="right")

    def _crear_pestanas(self):
        self._pestanas = ttk.Notebook(self)
        self._pestanas.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        self._agregar("original", "Original")
        self._agregar("log", "Consola")
        self._agregar("dialecto", PESTANAS["dialecto"])
        self._crear_comparador()
        for clave, titulo in list(PESTANAS.items())[1:]:
            self._agregar(clave, titulo)

    def _agregar(self, clave: str, titulo: str):
        marco, self._areas[clave] = tema.area_texto(self._pestanas)
        self._pestanas.add(marco, text=titulo)

    def _crear_comparador(self):
        marco = ttk.Frame(self._pestanas, padding=(0, 8))
        self._boton_guardar = ttk.Button(marco, text="Guardar SQL corregido", command=self._guardar, state="disabled")
        self._boton_guardar.pack(anchor="e", pady=(0, 8))
        lados = ttk.Frame(marco)
        lados.pack(fill="both", expand=True)
        for columna, (clave, titulo) in enumerate([("antes", "Original"), ("corregido", "Corregido")]):
            ttk.Label(lados, text=titulo, style="Tenue.TLabel").grid(row=0, column=columna, sticky="w")
            panel, self._areas[clave] = tema.area_texto(lados)
            panel.grid(row=1, column=columna, sticky="nsew", padx=(0, 6))
            lados.columnconfigure(columna, weight=1, uniform="lado")
        lados.rowconfigure(1, weight=1)
        self._pestanas.add(marco, text="Corrección")

    def _cargar(self):
        ruta = filedialog.askopenfilename(filetypes=[("Script SQL", "*.sql"), ("Todos", "*.*")])
        if not ruta:
            return
        datos = Path(ruta).read_bytes()
        try:
            self._sql = datos.decode("utf-8-sig")
        except UnicodeDecodeError:
            self._sql = datos.decode("latin-1")
        self._limpiar()
        self._archivo.configure(text=Path(ruta).name)
        _escribir(self._areas["original"], self._sql)
        _escribir(self._areas["antes"], self._sql)
        self._boton_ejecutar.configure(state="normal")
        self._pestanas.select(0)

    def _limpiar(self):
        for clave, area in self._areas.items():
            if clave not in ("original", "antes"):
                _escribir(area, "")
        self._corregido = ""
        self._boton_guardar.configure(state="disabled")
        self._barra.configure(value=0)
        self._estado.configure(text="Listo")

    def _ejecutar(self):
        texto = self._cantidad.get()
        if not texto or not MINIMO <= int(texto) <= MAXIMO:
            messagebox.showwarning("Cantidad", f"Escribe un número entre {MINIMO} y {MAXIMO}.")
            return
        self._limpiar()
        self._ocupado(True)
        self._pestanas.select(1)
        threading.Thread(target=self._trabajar, args=(self._sql, int(texto)), daemon=True).start()

    def _trabajar(self, sql: str, cantidad: int):
        """Corre fuera del hilo de la interfaz: solo escribe en la cola."""
        def emitir(canal, dato):
            self._eventos.put((canal, dato))

        try:
            self._orquestador.ejecutar(sql, cantidad, emitir)
        except ErrorFlujo as error:
            emitir("error", str(error))
        except Exception as error:  # conexión, driver...: se informa sin cerrar la app
            emitir("error", f"{type(error).__name__}: {error}")
        finally:
            emitir("fin", None)

    def _atender(self):
        while not self._eventos.empty():
            canal, dato = self._eventos.get()
            if canal == "log":
                _escribir(self._areas["log"], dato + "\n", agregar=True)
            elif canal == "progreso":
                self._barra.configure(value=dato[0])
                self._estado.configure(text=dato[1])
            elif canal == "corregido":
                self._corregido = dato
                _escribir(self._areas["corregido"], dato)
                self._boton_guardar.configure(state="normal")
            elif canal == "error":
                _escribir(self._areas["log"], f"\nERROR: {dato}\n", agregar=True)
                self._estado.configure(text="Detenido por error")
                self._pestanas.select(1)
            elif canal == "fin":
                self._ocupado(False)
            else:
                _escribir(self._areas[canal], dato)
        self.after(100, self._atender)

    def _ocupado(self, ocupado: bool):
        estado = "disabled" if ocupado else "normal"
        self._boton_ejecutar.configure(state=estado)
        self._boton_cargar.configure(state=estado)

    def _guardar(self):
        ruta = filedialog.asksaveasfilename(defaultextension=".sql", initialfile="script_corregido.sql")
        if ruta:
            Path(ruta).write_text(self._corregido, encoding="utf-8")
