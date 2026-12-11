"""Cliente del modelo de lenguaje. Los agentes solo conocen generar()."""
from app.dominio import ErrorFlujo


class Gemini:
    def __init__(self, clave: str, modelo: str):
        self._clave = clave
        self._modelo = modelo
        self._cliente = None

    def generar(self, instruccion: str) -> str:
        if not self._clave:
            raise ErrorFlujo("Falta GEMINI_API_KEY en el archivo .env")
        if self._cliente is None:
            from google import genai

            self._cliente = genai.Client(api_key=self._clave)
        try:
            respuesta = self._cliente.models.generate_content(model=self._modelo, contents=instruccion)
        except Exception as error:  # el SDK lanza varios tipos: se muestran tal cual
            raise ErrorFlujo(f"Gemini ({self._modelo}): {error}") from error
        return respuesta.text or ""
