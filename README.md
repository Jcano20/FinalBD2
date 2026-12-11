# Persistencia Políglota

Recibe un script SQL (MySQL o PostgreSQL) con errores, lo corrige, lo llena de datos y lo migra a MongoDB, Cassandra y Neo4j.

## Flujo

```
 .sql ──► 1 Detectar y corregir ──► 2 Inspeccionar ──► 3 Poblar
                                                          │
                          ┌───────────────────────────────┼───────────────────────────────┐
                          ▼                               ▼                               ▼
                    4 MongoDB                       5 Cassandra                       6 Neo4j
```

La interfaz muestra cada fase en tiempo real y deja una pestaña por resultado: Original, Consola, Dialecto, Corrección, Esquema, MongoDB, Cassandra y Neo4j.

## Fases

### 1. Detectar y corregir

`detector.py` · `corrector.py` · `gemini.py` · `texto_sql.py` · `db/sql.py`

- **Detecta el motor:** quita comentarios y textos entre comillas, y suma puntos por patrones propios de cada motor (`AUTO_INCREMENT`, `SERIAL`, `::cast`...). Gana el mayor puntaje. En empate, prueba el script en ambos motores y elige el que da menos errores.
- **Valida de dos formas:** `sqlglot` revisa la sintaxis y avisa; el script se ejecuta sentencia por sentencia en el motor real, en una base desechable y dentro de una transacción con ROLLBACK. **El motor decide.**
- **Corrige:** si hay errores, Gemini recibe el script y todos los errores, devuelve una versión nueva y se vuelve a validar (máximo 5 intentos). Si pierde una tabla del original, cuenta como error.
- **Omite** `CREATE/DROP DATABASE`, `USE`, `BEGIN/COMMIT` y comandos de `psql`, para no salir de la base de prueba.
- **Salida:** script válido y lista de errores del original.

### 2. Inspeccionar

`inspector.py`

- Aplica solo el DDL del script (no sus `INSERT`, para que el conteo final sea exacto).
- Lee `information_schema`: tablas, tipos, nulabilidad, longitud, `ENUM`, llaves primarias, únicas, foráneas y `CHECK`.
- **Salida:** un esquema en memoria que usan todas las fases siguientes.

### 3. Poblar

`poblador.py` · `generador.py`

- **Orden:** padres antes que hijos. Si hay un ciclo (A→B→A), deja nula una FK opcional y la completa al final.
- **Valores:** según tipo y longitud; respeta `ENUM` y los `CHECK` simples (listas de valores y rangos). Las fechas y números de columnas posteriores salen mayores (para `fin > inicio`).
- **Llaves foráneas:** toma filas padre ya insertadas, sin repetir combinaciones en tablas puente.
- **Si el motor rechaza una fila,** Gemini propone filas nuevas; las FK las pone siempre la aplicación.
- **Verifica** que cada tabla tenga exactamente N filas (1 a 50).

### 4. MongoDB

`modelador_mongo.py` · `db/mongo_db.py`

| Caso | Decisión |
|---|---|
| Un solo padre obligatorio y nadie la referencia | **Embebida** como arreglo dentro del padre |
| Tabla puente (N:M) | **Colección** con los identificadores de ambos lados |
| Resto | **Colección** con referencias por identificador |

La PK pasa a ser `_id`. Reemplaza la base `poliglota` y muestra el conteo y un documento leído del motor.

### 5. Cassandra

`modelador_cassandra.py` · `db/cassandra_db.py`

- **Una tabla por consulta**, sin JOIN ni FK: `<tabla>_por_id` y un listado `<tabla>_por_<relación>` por cada FK.
- **Claves:** la partición es el valor por el que se busca; el agrupamiento ordena las filas dentro de la partición.
- **Desnormaliza:** cada listado trae los atributos del padre.
- Crea el keyspace `poliglota` y carga con el `cqlsh` del contenedor. Muestra el CQL, un `COUNT` y 3 filas por tabla.

### 6. Neo4j

`modelador_neo4j.py` · `db/neo4j_db.py`

- **Tabla → nodo,** con etiqueta en PascalCase y sus columnas como propiedades.
- **FK → relación dirigida** `TIENE_<ROL>`, con la columna como propiedad.
- **Tabla puente → relación** con el nombre de la tabla y sus columnas como propiedades.
- Borra solo los nodos que creó la aplicación (`_origen: 'poliglota'`) y muestra el conteo de nodos y relaciones.

## Ejecutar

Requisitos: Docker Desktop, Python 3.11+.

```powershell
copy .env.example .env        # escribir DB_PASSWORD (8+ letras y números) y GEMINI_API_KEY
docker compose up -d --wait   # 5 motores
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe main.py
```

API Key: <https://aistudio.google.com/apikey>. Prueba paso a paso: [GUIA_PRUEBA.md](GUIA_PRUEBA.md).

## Módulos

| Capa | Módulo | Función |
|---|---|---|
| Raíz | `main.py` | `construir()`: conecta las piezas |
| Base | `app/config.py` | `leer_config()`: lee `.env` |
| | `app/dominio.py` | `Tabla`: modela el esquema |
| | `app/texto_sql.py` | `dividir()`: separa sentencias |
| Vista | `app/ui/ventana.py` | `Ventana`: interfaz sin bloqueos |
| | `app/ui/tema.py` | `aplicar()`: colores |
| Lógica | `app/agentes/orquestador.py` | `ejecutar()`: corre las 6 fases |
| | `detector.py`, `corrector.py`, `gemini.py` | Fase 1 |
| | `inspector.py` | Fase 2 |
| | `poblador.py`, `generador.py` | Fase 3 |
| | `modelador_mongo.py`, `_cassandra.py`, `_neo4j.py` | Fases 4 a 6 |
| Datos | `app/db/sql.py` | `MotorSql`: PostgreSQL y MySQL |
| | `mongo_db.py`, `cassandra_db.py`, `neo4j_db.py` | Un archivo por motor |

## Decisiones

| Tema | Regla |
|---|---|
| Modelado NoSQL | Reglas fijas: explicable y repetible. Gemini solo corrige SQL y resuelve restricciones difíciles |
| ROLLBACK en MySQL | No revierte DDL: se valida en una base desechable |
| Seguridad SQL | El script corre como `poli_app`, sin permisos de administrador |
| Borrado | Solo lo propio: base, keyspace y nodos `poliglota` |
| Alcance | Local (`127.0.0.1`); no es para producción |
| Datos hacia Gemini | Recibe el script: no cargar volcados con datos reales |

## SOLID, KISS, YAGNI

| Principio | Dónde |
|---|---|
| S | Un módulo, una tarea |
| O | Nuevo destino = nuevo modelador en `construir()` |
| L | `MotorPostgres` y `MotorMySql` intercambiables |
| I | Interfaces mínimas: `generar()`, `migrar()` |
| D | Agentes reciben motor, LLM y almacén desde fuera |
| KISS | `cqlsh` en vez de driver; reglas antes que IA |
| YAGNI | Solo lo que pide la guía |
