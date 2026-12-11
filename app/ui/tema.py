"""Paleta: gris oscuro de fondo y morado en los detalles."""
import tkinter as tk
from tkinter import ttk

CABECERA = "#222222"
FONDO = "#2B2B2B"
PANEL = "#333333"
BORDE = "#4A4A4A"
TEXTO = "#F0F0F0"
TENUE = "#B0B0B0"
ACENTO = "#7C4DDB"        # rellenos (texto blanco encima)
ACENTO_CLARO = "#B79CFF"  # líneas y texto sobre gris

FUENTE = ("Segoe UI", 10)
NEGRITA = ("Segoe UI", 10, "bold")
TITULO = ("Segoe UI", 16, "bold")
CODIGO = ("Consolas", 10)


def aplicar(raiz: tk.Tk) -> None:
    raiz.configure(bg=FONDO)
    estilo = ttk.Style(raiz)
    estilo.theme_use("clam")
    estilo.configure(".", background=FONDO, foreground=TEXTO, font=FUENTE, bordercolor=BORDE,
                     lightcolor=BORDE, darkcolor=BORDE, troughcolor=PANEL)
    estilo.configure("Cabecera.TFrame", background=CABECERA)
    estilo.configure("Titulo.TLabel", background=CABECERA, font=TITULO)
    estilo.configure("Sub.TLabel", background=CABECERA, foreground=TENUE)
    estilo.configure("Tenue.TLabel", foreground=TENUE)

    estilo.configure("TButton", background=FONDO, foreground=TEXTO, bordercolor=ACENTO,
                     font=NEGRITA, padding=(14, 6))
    estilo.map("TButton", background=[("active", PANEL)], foreground=[("disabled", TENUE)])
    estilo.configure("Principal.TButton", background=ACENTO, foreground=TEXTO)
    estilo.map("Principal.TButton", background=[("disabled", BORDE), ("active", "#8F63EA")],
               foreground=[("disabled", TENUE)])

    estilo.configure("TSpinbox", fieldbackground=PANEL, foreground=TEXTO, arrowcolor=ACENTO_CLARO,
                     insertcolor=TEXTO, padding=4)
    estilo.configure("Horizontal.TProgressbar", background=ACENTO, lightcolor=ACENTO, darkcolor=ACENTO)
    estilo.configure("TNotebook", background=FONDO, borderwidth=0)
    estilo.configure("TNotebook.Tab", background=CABECERA, foreground=TENUE, padding=(14, 7), font=NEGRITA)
    estilo.map("TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", ACENTO_CLARO)],
               lightcolor=[("selected", ACENTO), ("!selected", CABECERA)])
    estilo.configure("TScrollbar", background=BORDE, arrowcolor=ACENTO_CLARO)
    estilo.map("TScrollbar", background=[("disabled", PANEL), ("active", ACENTO)],
               arrowcolor=[("disabled", TENUE)])


def area_texto(padre) -> tuple[ttk.Frame, tk.Text]:
    """Área de solo lectura con barras de desplazamiento."""
    marco = ttk.Frame(padre)
    texto = tk.Text(marco, wrap="none", bg=PANEL, fg=TEXTO, insertbackground=TEXTO, selectbackground=ACENTO,
                    selectforeground=TEXTO, font=CODIGO, relief="flat", padx=10, pady=8,
                    width=40, height=10, state="disabled")
    vertical = ttk.Scrollbar(marco, orient="vertical", command=texto.yview)
    horizontal = ttk.Scrollbar(marco, orient="horizontal", command=texto.xview)
    texto.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    texto.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    marco.rowconfigure(0, weight=1)
    marco.columnconfigure(0, weight=1)
    return marco, texto
