# Guía de prueba

> **Estado:** probado sin Docker. PostgreSQL se verificó con un motor en memoria (PGlite).
> **MySQL (incluido su usuario limitado `poli_app`), MongoDB, Cassandra, Neo4j y Gemini aún no se han ejecutado.** Esta es la primera prueba completa.
> Los "resultados esperados" salen de la lógica del programa.

## 0. Necesitas

- Docker Desktop abierto, Python 3.11+
- Cerca de 6 GB libres en disco y 8 GB de RAM (estimado)
- API Key de Gemini: <https://aistudio.google.com/apikey>

## 1. Preparar (PowerShell, dentro de la carpeta del proyecto)

```powershell
copy .env.example .env
notepad .env
```

Llenar `DB_PASSWORD` (8+ letras y números) y `GEMINI_API_KEY`.

```powershell
docker compose up -d --wait
docker compose ps
```

Esperado: 5 contenedores `(healthy)`: `poli-postgres`, `poli-mysql`, `poli-mongo`, `poli-cassandra`, `poli-neo4j`.
La primera vez descarga imágenes y tarda varios minutos.

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe main.py
```

## 2. Prueba MySQL

**Cargar .sql** → `ejemplos_sql/mysql_tienda.sql` → registros `10` → **Ejecutar flujo**.

Errores puestos a propósito: coma sobrante en `telefono`, falta `)` en `DECIMAL(10,2`, tabla `clientes` no existe.

### Consola

```text
[1/6] Agente detector y corrector
N error(es). Agente corrector (Gemini), intento 1...
Validación real con ROLLBACK: OK (5 sentencias)
[2/6] Agente inspector
[3/6] Agente poblador
Orden de carga: cliente -> producto -> pedido -> telefono -> detalle_pedido
  cliente: 10 registros
  ...
[4/6] Agente MongoDB
[5/6] Agente Cassandra
[6/6] Agente Neo4j
Flujo completado.
```

Puede haber más de un intento del corrector.

### Pestañas

| Pestaña | Debe mostrar |
|---|---|
| Dialecto | `MYSQL`, puntaje `MySQL 17 \| PostgreSQL 0`, errores originales |
| Corrección | Original y corregido lado a lado |
| Esquema | 5 tablas, 4 llaves foráneas, 10 registros cada una |
| MongoDB | 4 colecciones; `telefono` EMBEBIDA en `cliente` |
| Cassandra | 8 tablas con partición y agrupamiento |
| Neo4j | 40 nodos, 30 relaciones |

## 3. Prueba PostgreSQL

Cargar `ejemplos_sql/postgres_biblioteca.sql` → `10` → **Ejecutar flujo**.

Errores: `PRIMARY KY`, `autor(id)` no existe, falta una coma en `socio`.

| Pestaña | Debe mostrar |
|---|---|
| Dialecto | `POSTGRES`, puntaje `MySQL 0 \| PostgreSQL 9` |
| Esquema | 7 tablas, 6 llaves foráneas |
| MongoDB | 6 colecciones; `multa` EMBEBIDA en `prestamo` |
| Cassandra | 12 tablas |
| Neo4j | 60 nodos, 50 relaciones; `LIBRO_AUTOR` como relación |

Referencia visual:

![Script cargado](guia_img/1_script_cargado.png)
![Dialecto](guia_img/2_dialecto.png)
![Esquema](guia_img/3_esquema.png)

## 4. Verificar en los motores

Correr **después de la prueba MySQL (paso 2)**; cada ejecución reemplaza los datos. Las claves se piden al ejecutar.

**MySQL**

```powershell
docker exec -it poli-mysql mysql -uroot -p poliglota -e "SELECT COUNT(*) FROM pedido;"
```

```text
+----------+
| COUNT(*) |
+----------+
|       10 |
+----------+
```

**PostgreSQL** (después del paso 3)

```powershell
docker exec -it poli-postgres psql -U postgres -d poliglota -c "SELECT COUNT(*) FROM prestamo;"
```

```text
 count
-------
    10
```

**MongoDB**

```powershell
docker exec -it poli-mongo mongosh -u root -p --authenticationDatabase admin poliglota --eval "db.cliente.findOne()"
```

```text
{
  _id: 1,
  nombre: 'nombre_1',
  correo: 'usuario1@ejemplo.com',
  telefono: [ { id_telefono: 1, numero: 'numero_1' } ]
}
```

**Cassandra**

```powershell
docker exec -it poli-cassandra cqlsh -e "SELECT id_cliente, id_pedido, estado FROM poliglota.pedido_por_cliente WHERE id_cliente = 1;"
```

```text
 id_cliente | id_pedido | estado
------------+-----------+-----------
          1 |         1 | PENDIENTE
```

**Neo4j**: abrir <http://localhost:7474> (URL `bolt://localhost:7687`, usuario `neo4j`).

```cypher
MATCH (n) RETURN n LIMIT 200
```

Esperado: grafo con `Cliente`, `Pedido`, `Producto`, `Telefono` unidos.

## 5. Capturas para el informe

Guardar en `evidencias/` con estos nombres; [INFORME.md](INFORME.md) ya los enlaza.

| Archivo | Qué capturar |
|---|---|
| `01_interfaz.png` | App con "Flujo completado" |
| `02_correccion.png` | Pestaña Corrección |
| `03_esquema.png` | Pestaña Esquema |
| `04_dbeaver.png` | DBeaver: MySQL `localhost:3307`, base `poliglota` |
| `05_mongo.png` | Compass o `mongosh` |
| `06_cassandra.png` | Salida de `cqlsh` |
| `07_neo4j.png` | Grafo en Neo4j Browser |

Compass: `mongodb://root:CLAVE@localhost:27018/?authSource=admin`.
DBeaver MySQL: propiedad `allowPublicKeyRetrieval = true`.

## 6. Ensayo de sustentación

Probar 2 o 3 scripts propios con otros errores y otra cantidad (1, 25, 50).

## 7. Si algo falla

| Síntoma | Solución |
|---|---|
| `connection refused` | `docker compose ps`; esperar `(healthy)` |
| Error de clave en un motor | Cambiaste `DB_PASSWORD`: `docker compose down -v` y subir de nuevo |
| Gemini `404` / modelo no existe | Cambiar `GEMINI_MODEL` en `.env` |
| Gemini `429` | Esperar un minuto |
| `permission denied` en la consola | Esperado: el script corre sin permisos de administrador (`GRANT`, `OWNER TO`...). Gemini elimina esa orden |
| Puerto ocupado | Cerrar el programa que usa 5433, 3307, 27018, 9042, 7474 o 7687 |

Reportar un fallo: copiar la pestaña **Consola** completa y adjuntar el `.sql`.

Apagar y liberar espacio: `docker compose down -v` (las imágenes: `docker compose down -v --rmi all`).
