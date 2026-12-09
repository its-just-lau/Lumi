# Backend de Lumi

API REST del proyecto Lumi. Implementa el contrato `api/openapi.yaml` (v1.5.0) bajo el prefijo `/api/v1`. Esta guía se actualiza en cada fase del plan (`PLAN_EJECUTOR_LUMI.md`).

> **Estado actual: Fase 4 implementada, en revisión.** Sobre la Fase 3 (autenticación completa y despliegue en Render) se agregó el núcleo académico: semestres, materias, tareas con subtareas y sesiones de estudio, con `ETag`/`If-Match`, paginación por cursor, idempotencia y sincronización incremental con lápidas. Los premios llegan en la Fase 5 y la IA en la Fase 6.
>
> **URL pública de desarrollo:** `https://lumi-api-e9hw.onrender.com` (plan Free, auto deploy desde `develop`).

## Requisitos

- Python 3.12 (local, CI y Render usan la misma versión).
- PowerShell en Windows.
- Git.
- PostgreSQL 17 (Neon, una instancia local o Docker).

## Arranque en Windows (PowerShell)

```powershell
# Desde la raíz del repositorio
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt

# Copiar variables de entorno (nunca subir el .env real)
Copy-Item .env.example .env
# Editar .env y colocar DATABASE_URL real

# Crear el esquema y cargar la demo
alembic upgrade head
python scripts/seed_demo.py

# Levantar el servidor de desarrollo
uvicorn app.main:app --reload
```

Abre:

- Swagger: `http://localhost:8000/docs`
- Especificación generada: `http://localhost:8000/openapi.json`
- Salud: `http://localhost:8000/api/v1/health`

Respuesta esperada con la base configurada y disponible:

```json
{
  "status": "ok",
  "version": "0.1.0",
  "database": "ok",
  "queue": "not_configured",
  "time": "2026-11-26T15:04:05Z"
}
```

Si `DATABASE_URL` está vacía, `database` se omite. Si la base no responde, `/health` devuelve `200` con `status: degraded` y `database: down` para que el monitoreo lo distinga. El contrato `Health` solo admite `ok` o `down` en ese campo (no existe `not_configured` para la base).

Las funciones de la Fase 6 (materiales con IA) necesitan MongoDB Atlas, RabbitMQ y Gemini. Si `MONGODB_URI` o `RABBITMQ_URL` siguen con los marcadores de `.env.example`, el API arranca igual en `development`: usa almacenes en memoria y procesa el material en un hilo local (`app/workers/local_publisher.py`). Ese modo sirve para probar el flujo, pero el contenido se pierde al reiniciar y no hay cola visible en RabbitMQ. En `production` esas rutas responden `503 SERVICE_UNAVAILABLE` hasta configurar los servicios.

## Base de datos

El backend usa **SQLAlchemy 2.0** con el driver **psycopg 3** y migraciones con **Alembic**. La URL se lee de `DATABASE_URL`; en producción debe incluir `sslmode=require`.

### Opción A: Neon (recomendada)

1. Crear un proyecto en [neon.tech](https://neon.tech).
2. Copiar la cadena de conexión del panel (incluye `sslmode=require`).
3. Adaptarla al driver de Lumi:

   ```text
   postgresql+psycopg://USUARIO:CONTRASENA@HOST/BD?sslmode=require
   ```

4. Pegarla en `backend/.env`.

> Para Alembic conviene la cadena **directa** de Neon (el host sin `-pooler`). Si se usa la cadena agrupada, añade `prepare_threshold=0` a la URL para evitar problemas de sentencias preparadas con PgBouncer.

### Opción B: PostgreSQL local en Windows

Con el servicio de PostgreSQL 17 instalado:

```powershell
# Crear una base dedicada al desarrollo
& "C:\Program Files\PostgreSQL\17\bin\createdb.exe" -U postgres lumi_dev
```

```text
DATABASE_URL=postgresql+psycopg://postgres:TU_CLAVE@localhost:5432/lumi_dev
```

### Opción C: Docker (entorno completo)

Con Docker Desktop arrancado, desde `backend/`:

```powershell
docker compose up --build
```

Levanta PostgreSQL 17 en `localhost:5433` (usuario y base `lumi`, contraseña `lumi`) y el API en `http://localhost:8000`. Se usa el puerto 5433 para no chocar con un PostgreSQL instalado en Windows. Al arrancar, el contenedor del API aplica `alembic upgrade head`. La base de pruebas `lumi_test` se crea sola en el primer arranque.

Si existe `backend/.env`, el contenedor también lo lee para MongoDB, RabbitMQ, Gemini y los límites de materiales; `DATABASE_URL` se fuerza a la base del contenedor, así que el `.env` puede apuntar a Neon sin riesgo. Sin `.env`, el API usa los almacenes en memoria y el publicador local.

```powershell
# Cargar la demo (idempotente)
docker compose exec api python scripts/seed_demo.py --password "CAMBIAR_CLAVE_DEMO"

# Pruebas de integración contra la base dedicada
docker compose exec -e TEST_DATABASE_URL="postgresql+psycopg://lumi:lumi@db:5432/lumi_test" api python -m pytest

# Detener sin borrar datos, o borrarlo todo
docker compose down
docker compose down -v
```

La contraseña `lumi` y la del usuario demo son solo para el entorno local; nunca se usan en Neon ni en Render.

### Migraciones

```powershell
cd backend
alembic upgrade head          # aplica todo el esquema desde cero
alembic current               # revisión aplicada
alembic check                 # detecta si los modelos y la base difieren
alembic downgrade base        # borra el esquema (solo desarrollo)
alembic revision --autogenerate -m "describe el cambio"
```

La migración inicial está en `alembic/versions/8eb960bc77f1_esquema_inicial.py`. Crea las tablas de autenticación, perfil, núcleo académico, tienda y logros. El correo de `users` es único sin distinguir mayúsculas mediante el índice `uq_users_email_lower`. La migración de la Fase 4 (`b1f4c7d2e9a3_fase4_nucleo_academico.py`) agrega `study_sessions` e `idempotency_keys` y los índices `(user_id, updated_at, id)` que usan las listas sincronizables. La Fase 5 (`c7d2e9a4f6b1_fase5_gamificacion.py`) añade billetera, libro mayor, racha, inventario y compras. La Fase 6 (`d9e1f4b7c2a5_fase6_materiales.py`) añade `materials`, `processing_jobs`, `lesson_progress`, `flashcard_reviews` y `quiz_attempts`, y amplía el `CHECK` de `wallet_transactions` con `lesson_reward` y `quiz_reward`. La Fase 9 (`c8e4a6b2d9f1_avatares_perfil.py`) añade `users.avatar_id` y siembra los 11 avatares del catálogo con `ON CONFLICT (code) DO NOTHING`; su `downgrade` no borra artículos que ya tengan compras o inventario. El paso `d1f5b8c4e2a7_avatar_primeros_pasos.py` renombra el avatar de regalo de `avatar_regalo` a `avatar_primeros_pasos` sin cambiar su UUID, para que las bases donde ya se aplicó la migración anterior conserven inventario y compras.

### Modelo de datos

Diagrama de las tablas implementadas hasta la Fase 6. Las tablas de notificaciones se agregan en la Fase 7 con su propia migración.

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "emite"
    users ||--o{ password_resets : "solicita"
    users ||--|| user_preferences : "configura"
    users ||--o{ semesters : "organiza"
    users ||--o{ subjects : "cursa"
    users ||--o{ tasks : "crea"
    users ||--o{ study_sessions : "registra"
    users ||--o{ idempotency_keys : "reintenta"
    users ||--o{ user_achievements : "desbloquea"
    users ||--|| wallets : "acumula"
    users ||--o{ wallet_transactions : "registra"
    users ||--o| streaks : "mantiene"
    users ||--o{ store_inventory : "posee"
    users ||--o{ store_purchases : "compra"
    users ||--o{ inventory_uses : "usa"
    users ||--o{ materials : "sube"
    users ||--o{ processing_jobs : "encola"
    users ||--o{ lesson_progress : "avanza"
    users ||--o{ flashcard_reviews : "repasa"
    users ||--o{ quiz_attempts : "responde"
    materials ||--o{ processing_jobs : "se procesa"
    materials ||--o{ lesson_progress : "contiene"
    materials ||--o{ flashcard_reviews : "contiene"
    materials ||--o{ quiz_attempts : "contiene"
    store_items ||--o{ store_inventory : "inventaría"
    store_items ||--o{ store_purchases : "se compra"
    store_items ||--o{ inventory_uses : "se usa"
    semesters ||--o{ subjects : "agrupa"
    subjects ||--o{ tasks : "clasifica"
    subjects ||--o{ study_sessions : "clasifica"
    tasks ||--o{ subtasks : "contiene"
    achievements ||--o{ user_achievements : "se obtiene"

    users {
        uuid id PK
        varchar email UK
        varchar password_hash
        varchar auth_provider
        varchar locale
        varchar time_zone
        integer version
        timestamptz deleted_at
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        varchar token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
        uuid replaced_by_id FK
    }
    password_resets {
        uuid id PK
        uuid user_id FK
        varchar token_hash UK
        timestamptz expires_at
        timestamptz used_at
    }
    user_preferences {
        uuid user_id PK
        json selected_goals
        integer daily_goal_minutes
        varchar locale
        boolean notifications_enabled
        integer version
    }
    semesters {
        uuid id PK
        uuid user_id FK
        varchar name
        date start_date
        date end_date
        integer version
        timestamptz deleted_at
    }
    subjects {
        uuid id PK
        uuid user_id FK
        uuid semester_id FK
        varchar name
        varchar color
        varchar status
        integer version
        timestamptz deleted_at
    }
    tasks {
        uuid id PK
        uuid user_id FK
        uuid subject_id FK
        varchar title
        date due_date
        time due_time
        boolean all_day
        varchar priority
        varchar status
        timestamptz completed_at
        timestamptz rewarded_at
        integer version
        timestamptz deleted_at
    }
    subtasks {
        uuid id PK
        uuid task_id FK
        varchar title
        boolean completed
        integer version
        timestamptz deleted_at
    }
    achievements {
        uuid id PK
        varchar code UK
        varchar title
        text description
        integer target
    }
    user_achievements {
        uuid user_id PK
        uuid achievement_id PK
        timestamptz unlocked_at
    }
    store_items {
        uuid id PK
        varchar code UK
        varchar name
        integer price_gems
        varchar type
        json effects
        boolean active
    }
    wallets {
        uuid user_id PK
        integer xp
        integer gems
    }
    wallet_transactions {
        uuid id PK
        uuid user_id FK
        varchar type
        integer xp
        integer gems
        uuid reference_id
        timestamptz created_at
    }
    streaks {
        uuid user_id PK
        integer current
        integer longest
        date last_active_date
        timestamptz updated_at
    }
    store_inventory {
        uuid user_id PK
        uuid item_id PK
        integer quantity
    }
    store_purchases {
        uuid id PK
        uuid user_id FK
        uuid item_id FK
        integer quantity
        integer unit_price_gems
        integer total_gems
        timestamptz created_at
    }
    inventory_uses {
        uuid id PK
        uuid user_id FK
        uuid item_id FK
        integer quantity
        date activity_date
        timestamptz used_at
    }
    study_sessions {
        uuid id PK
        uuid user_id FK
        uuid subject_id FK
        varchar mode
        integer planned_minutes
        integer paused_seconds
        timestamptz started_at
        timestamptz ended_at
        varchar time_zone
        integer duration_minutes
        varchar status
        integer version
        timestamptz deleted_at
    }
    idempotency_keys {
        uuid id PK
        uuid user_id FK
        varchar key
        varchar request_hash
        integer status_code
        json response
        timestamptz expires_at
    }
    materials {
        uuid id PK
        uuid user_id FK
        varchar title
        varchar type
        varchar status
        varchar language
        varchar storage_file_id
        varchar content_hash
        timestamptz processed_at
        integer version
        timestamptz deleted_at
    }
    processing_jobs {
        uuid id PK
        uuid material_id FK
        uuid user_id FK
        varchar status
        varchar stage
        integer progress_percent
        integer attempts
        boolean ai_used
        varchar language
        varchar error_code
        text error_message
        timestamptz started_at
        timestamptz finished_at
    }
    lesson_progress {
        uuid user_id PK
        uuid lesson_id PK
        uuid material_id FK
        integer progress_percent
        timestamptz completed_at
        timestamptz rewarded_at
    }
    flashcard_reviews {
        uuid id PK
        uuid user_id FK
        uuid material_id FK
        uuid flashcard_id
        varchar result
        timestamptz reviewed_at
    }
    quiz_attempts {
        uuid id PK
        uuid user_id FK
        uuid material_id FK
        uuid quiz_id
        float score
        boolean passed
        boolean perfect
        json answers
        json feedback
        timestamptz submitted_at
        timestamptz rewarded_at
        timestamptz perfect_rewarded_at
    }
```

Reglas comunes:

- `id` es UUID. En autenticación lo genera el servidor; en semestres, materias, tareas, subtareas y sesiones lo genera el cliente para que pueda reintentar sin duplicar filas.
- `version` sube en cada cambio y alimenta el `ETag`/`If-Match`.
- `deleted_at` implementa el borrado lógico; las lecturas sincronizables pueden devolver filas borradas.
- `created_at` y `updated_at` son `timestamptz` con `now()` de PostgreSQL; las listas se ordenan por `(updated_at, id)`.
- Los enums se guardan como `VARCHAR + CHECK` para que las migraciones sean portables.
- `idempotency_keys` guarda la respuesta de una operación idempotente por usuario y llave, con vencimiento de 24 horas.
- `wallets` es el saldo vigente (`xp`, `gems`) con `CHECK >= 0`; `wallet_transactions` es un libro mayor de solo inserción y se escribe en la misma transacción que el cambio de saldo.
- `streaks` guarda la última racha calculada; se recalcula desde las sesiones de estudio y se puede reconstruir si la fila falta.
- `store_inventory.quantity` tiene `CHECK >= 0`; las compras y los usos son registros históricos y no se actualizan.
- `materials.content_hash` es el SHA-256 del texto extraído y permite reutilizar una generación ya pagada. El PDF original y el contenido generado viven en MongoDB (GridFS y colecciones), no en PostgreSQL.
- `processing_jobs` guarda un historial de intentos; el estado que ve la app es el del trabajo más reciente. `ai_used` marca los trabajos que llamaron a Gemini y son los únicos que consumen la cuota diaria.
- `lesson_progress`, `flashcard_reviews` y `quiz_attempts` relacionan el avance del usuario con identificadores de contenido que viven en MongoDB; las marcas `rewarded_at` evitan premios duplicados.

### Datos de demostración

```powershell
python scripts/seed_demo.py
# o con una contraseña conocida:
python scripts/seed_demo.py --password "MiClaveSegura"
```

El script es idempotente y usa UUID estables. Crea el usuario `demo@lumi.app`, dos semestres, cuatro materias, ocho tareas con subtareas, cuatro artículos de tienda y nueve logros. Si el usuario no existe, genera una contraseña y la imprime **una sola vez**; no se guarda en el repositorio. También acepta `SEED_DEMO_PASSWORD` como variable de entorno.

Al crear la cuenta demo por primera vez, la billetera recibe 500 XP y 250 gemas de bienvenida (`welcome_bonus`) para poder probar la tienda sin completar tareas; en ejecuciones posteriores se conserva el saldo real y solo se crea en cero si faltaba. La semilla no duplica movimientos ni compras.

La contraseña del usuario demo compartido (Neon y Docker) se acuerda con el equipo y **no se versiona**: se pasa con `--password` o `SEED_DEMO_PASSWORD` al sembrar y se guarda en las notas privadas del equipo. En producción conviene rotarla antes de una demo pública, porque cualquiera que la conozca puede modificar los datos de demostración.

## Pruebas y calidad

```powershell
cd backend
pytest                          # unitarias; las de integración se omiten sin TEST_DATABASE_URL
ruff check .
ruff format --check .
```

### Pruebas de integración con PostgreSQL

`TEST_DATABASE_URL` **no es un archivo ni una variable del `.env`**: es una variable de entorno que se define en la terminal solo para esa ejecución. Si no existe, las pruebas de integración se omiten. Usan una base dedicada y **borran todo su esquema** al empezar; nunca apuntes esa variable a la base de desarrollo o producción.

Con el PostgreSQL de Docker (el `lumi_test` se crea solo en el primer arranque):

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://lumi:lumi@localhost:5433/lumi_test"
pytest tests/integration
```

Con un PostgreSQL instalado en Windows:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\createdb.exe" -U postgres lumi_test
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:TU_CLAVE@localhost:5432/lumi_test"
pytest tests/integration
```

Dentro del contenedor del API:

```powershell
docker compose exec -e TEST_DATABASE_URL="postgresql+psycopg://lumi:lumi@db:5432/lumi_test" api python -m pytest
```

El workflow `.github/workflows/backend-ci.yml` levanta un contenedor `postgres:17`, define `TEST_DATABASE_URL` y ejecuta toda la suite con Python 3.12.

Las pruebas de las fases 5 y 6 no necesitan MongoDB, RabbitMQ ni una clave real de Gemini: `tests/integration/conftest.py` reemplaza los almacenes, el publicador y el proveedor de IA por dobles en memoria (`tests/integration/fakes.py`). El publicador falso ejecuta el pipeline antes de responder, así que `POST /materials/{id}/process` termina en `completed` dentro de la misma prueba. La validación de la salida de IA y del mensaje de cola se cubre en `tests/unit/test_phase6_ai.py`.

### Comparación con el contrato

```powershell
python scripts/diff_openapi.py          # informa diferencias y sale con 0
python scripts/diff_openapi.py --strict # sale con 1 si hay diferencias
```

Compara rutas, métodos y `operationId`; los esquemas se validan con Schemathesis (siguiente apartado) y la integración en CI llega en la Fase 8. Al cerrar la Fase 6 informa 72 operaciones en el contrato y 68 implementadas; las 4 restantes son de notificaciones y ajustes de usuario de la Fase 7. La suite tiene 155 pruebas (98 unitarias y 57 de integración con PostgreSQL).

### Pruebas de contrato con Schemathesis

Schemathesis **no** está en `requirements-dev.txt`; se instala solo en el entorno local (`pip install schemathesis`) y en la Fase 8 se añadirá al CI. Se ejecuta contra un servidor local con la base de pruebas y un usuario recién registrado:

```powershell
# terminal 1: API contra la base de pruebas
$env:DATABASE_URL = "postgresql+psycopg://lumi:lumi@localhost:5433/lumi_test"
$env:JWT_SECRET = "una-clave-local-de-al-menos-32-caracteres"
uvicorn app.main:app --port 8001

# terminal 2: token real y ejecución
$body = @{ name = "Pruebas"; email = "pruebas@example.com"; password = "ClaveSegura123"; timeZone = "America/Monterrey" } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8001/api/v1/auth/register" -ContentType "application/json" -Body $body).accessToken
schemathesis run ..\api\openapi.yaml -u "http://127.0.0.1:8001/api/v1" `
  -H "Authorization: Bearer $token" `
  --include-tag-regex "^(Sync|Semesters|Subjects|Tasks|Study sessions)$" -n 5
```

Los `operationId` del contrato no coinciden con los identificadores que genera Schemathesis para filtrar por nombre; se usan las etiquetas. Resultado al cerrar la Fase 4 (25 operaciones, 5 ejemplos por caso): **sin errores 5xx**. Hallazgos que quedan documentados:

- `Semester.startDate` y `Semester.endDate` son opcionales en `SemesterInput` pero el esquema `Semester` los declara como cadena no nula. La API responde `null` cuando no se envían —el cliente Android ya los declara anulables— y se propone corregir el contrato en la v1.5.0 (`type: [string, 'null']`).
- La API responde `404` para recursos inexistentes y `409` para ids repetidos; el contrato solo enumera `200/201/204` y `410` en varias rutas. `404` y `409` siguen las convenciones del proyecto y se documentarán en el contrato.
- `422` por `cursor` inválido, `limit` fuera de 1–100, nombre vacío, color vacío, `timeZone` no IANA o `endedAt` anterior a `startedAt`. Son validaciones de negocio que el esquema laxo del contrato no expresa; se mantienen.
- `rewardResult` viaja con la recompensa real desde la Fase 5; en las rutas de aprendizaje de la Fase 6 puede ser `null` cuando la acción no otorga premio (repaso de tarjeta o intento reprobado), aunque `RewardResult` no sea anulable en el contrato. Está aprobado por el equipo y se corrige en la v1.5.0.

## Estructura actual

```text
backend/
├── README.md
├── .env.example
├── alembic.ini
├── alembic/
│   ├── env.py                  # lee DATABASE_URL y registra los modelos
│   └── versions/               # migraciones de las fases 1, 4, 5 y 6
├── pyproject.toml              # configuración de ruff y pytest
├── requirements.txt
├── requirements-dev.txt
├── scripts/
│   ├── diff_openapi.py
│   ├── seed_demo.py
│   └── warmup.ps1
├── tests/
│   ├── unit/                   # salud, errores, idioma, tokens, ETag, Google, sync, cursores, esquemas, recompensas y validación de IA
│   └── integration/            # migraciones, semilla, health, auth, académicos, tareas, estudio, sync, gamificación, materiales y aprendizaje
└── app/
    ├── __init__.py             # versión del API
    ├── models.py               # registro central de entidades para Alembic
    ├── main.py                 # app, middlewares, routers, lifespan
    ├── core/
    │   ├── config.py           # variables de entorno con pydantic-settings
    │   ├── database.py         # motor, sesiones, Base y chequeo de salud
    │   ├── errors.py           # ApiError y formato { code, message, details?, requestId }
    │   ├── etag.py             # ETag e If-Match
    │   ├── i18n.py             # mensajes es/en y negociación de Accept-Language
    │   ├── logging.py          # logs con request_id
    │   ├── request_id.py       # middleware X-Request-Id
    │   ├── schemas.py          # CamelModel, Instant, LocalTime y validación de zona horaria
    │   ├── security.py         # argon2id
    │   ├── signing.py          # tokens firmados de cursor y sincronización
    │   └── tokens.py           # JWT de acceso y refresh opacos
    ├── integrations/
    │   ├── ai.py               # proveedor Gemini, prompt, validación y reintentos
    │   ├── dependencies.py     # fábricas y dobles en memoria fuera de producción
    │   ├── google.py           # verificación de ID tokens de Google
    │   ├── interfaces.py       # protocolos BlobStore y ContentStore
    │   ├── memory.py           # almacenes en memoria para desarrollo y pruebas
    │   ├── mongodb.py          # GridFS y colecciones de contenido
    │   └── rabbitmq.py         # publicación y consumo de trabajos
    ├── shared/
    │   ├── pagination.py       # cursor firmado y orden (updated_at, id)
    │   ├── sync.py             # syncRunToken, syncToken y contexto incremental
    │   ├── idempotency.py      # Idempotency-Key y respuestas guardadas
    │   └── rewards.py          # esquemas de recompensa (Fase 5)
    ├── workers/
    │   ├── consumer.py         # consumidor de RabbitMQ con reintentos y DLQ
    │   ├── local_publisher.py  # pipeline en un hilo para desarrollo sin cola
    │   └── material_pipeline.py # validación, extracción, generación e indexación
    └── modules/
        ├── academics/          # semestres y materias
        ├── achievements/       # catálogo de logros
        ├── auth/               # registro, login, tokens, resets y Google
        ├── gamification/       # billetera, recompensas, racha, progreso y logros
        ├── learning/           # temas, lecciones, tarjetas, quizzes y avance
        ├── materials/          # materiales, carga y procesamiento
        ├── store/              # catálogo, inventario, compras y usos
        ├── study/              # sesiones de estudio y estadísticas
        ├── sync/               # GET /sync/state
        ├── system/             # controllers y schemas de /health
        ├── tasks/              # tareas y subtareas
        └── users/              # perfil y preferencias
```

Los controladores llaman a servicios, los servicios a repositorios y los repositorios a entidades: **Controllers → Services → Repositories → Entities**. Las integraciones externas se llaman solo desde servicios.

## Convenciones implementadas

- **Errores:** siempre `{ code, message, details?, requestId }`. `message` se traduce según `Accept-Language` (`es` por defecto, `en` disponible). Las excepciones no controladas se convierten en `INTERNAL_ERROR` sin filtrar trazas.
- **`X-Request-Id`:** se reutiliza si llega un UUID válido; si no, se genera uno. Viaja en la respuesta y en los logs de cada petición.
- **CORS:** se configura con `CORS_ORIGINS` (lista separada por comas) y expone `X-Request-Id` y `ETag`.
- **Middleware:** CORS queda en el exterior para que los errores también lleven sus encabezados, y el manejador de errores va dentro del de `X-Request-Id`.
- **Swagger:** es *code-first*; la fuente de verdad sigue siendo `api/openapi.yaml`.
- **Base de datos:** borrado lógico con `deleted_at`, `version` para `ETag`/`If-Match`, enums como `VARCHAR + CHECK` y UUID como clave primaria.
- **Paginación y sincronización:** listas ordenadas por `(updated_at, id)` con cursor firmado y `syncToken` de agua; las respuestas incluyen `nextCursor`, `hasMore`, `syncToken` y `serverTime`.
- **Idempotencia:** `Idempotency-Key` obligatoria en completar/reabrir tareas, registrar sesiones, comprar en la tienda y usar artículos del inventario; la respuesta se guarda en la misma transacción que el cambio.

## Autenticación (Fase 3)

- **Contraseñas:** argon2id con `argon2-cffi`. La contraseña original nunca se guarda ni se registra.
- **Registro:** `POST /auth/register` crea la cuenta y sus preferencias y responde `201` con `AuthResponse` (`accessToken`, `refreshToken`, `expiresIn`, `user`).
- **Login:** `POST /auth/login` responde `401 INVALID_CREDENTIALS` con el mismo mensaje tanto si el correo no existe como si la contraseña es incorrecta.
- **Access token:** JWT HS256 firmado con `JWT_SECRET`, emisor `lumi-api` y 15 minutos de vida (`JWT_ACCESS_MINUTES`).
- **Refresh token:** opaco, de 30 días (`JWT_REFRESH_DAYS`), guardado solo como hash SHA-256 en `refresh_tokens`. Cada uso lo rota y enlaza el anterior con `replaced_by_id`. Si se reutiliza uno revocado, se revocan todos los tokens activos de la cuenta (la familia).
- **Logout:** `POST /auth/logout` revoca el refresh token recibido. Es idempotente si el token existe; si es desconocido responde `401`.
- **Usuario actual:** `GET /auth/me` y `GET /users/me` devuelven el esquema `User`; el segundo incluye la cabecera `ETag`.
- **Perfil:** `PUT /users/me` exige `If-Match` y responde `409 VERSION_CONFLICT` si la versión cambió desde la lectura.
- **Preferencias:** `PUT /users/me/preferences` no lleva `If-Match` (así lo define el contrato v1.5.0). Los campos omitidos conservan su valor actual.
- **Eliminación:** `DELETE /users/me` responde `202`, marca `deleted_at` y revoca las sesiones. El periodo de gracia sigue pendiente de confirmar.
- **Recuperación de contraseña:** `POST /auth/password/forgot` responde siempre `202` para no revelar si el correo existe. Genera un código de 8 caracteres (se muestra como `XXXX-XXXX`, de un solo uso y 30 minutos) y lo envía por correo con la API HTTP de Brevo si `BREVO_API_KEY` está configurada; si el envío falla se registra el error y la respuesta sigue siendo `202`. Sin `BREVO_API_KEY` el correo no se envía: en desarrollo el código se escribe en el log de `lumi.auth` y en producción solo se registra el aviso. `POST /auth/password/reset` acepta el código con o sin guion y en mayúsculas o minúsculas, lo consume y cierra todas las sesiones de la cuenta.
- **Google:** `POST /auth/google` verifica firma, expiración, emisor, `email_verified` y audiencia con `google-auth`. Si el correo no existe se crea la cuenta con zona horaria `UTC` (Google no la entrega); si existe, se vincula y se conserva la contraseña local.
- **Códigos de error añadidos:** `INVALID_CREDENTIALS`, `EMAIL_ALREADY_EXISTS`, `TOKEN_EXPIRED` y `REFRESH_TOKEN_INVALID`. El cliente Android ya los reconoce; el contrato los admite porque su lista de códigos es abierta.

## Núcleo académico y sincronización (Fase 4)

- **Recursos:** `semesters`, `subjects`, `tasks` (con `subtasks`) y `study-sessions`, más `GET /sync/state`. Son 25 operaciones nuevas: `listSemesters`, `createSemester`, `getSemester`, `updateSemester`, `deleteSemester`, las equivalentes de materias y tareas, `createSubtask`/`updateSubtask`/`deleteSubtask`, `completeTask`/`reopenTask`, `listStudySessions`/`createStudySession`/`getStudySession`/`getStudyStatistics` y `getSyncState`.
- **IDs del cliente:** semestres, materias, tareas, subtareas y sesiones reciben el `id` en el cuerpo. Si ya existe en cualquier cuenta se responde `409 CONFLICT` con `details.reason = ID_ALREADY_EXISTS`; así el reintento de un `POST` no duplica filas.
- **Concurrencia:** las lecturas `GET /{id}` devuelven `ETag: "<version>"`. Los `PUT` exigen `If-Match`; si la versión cambió responden `409 VERSION_CONFLICT` con el recurso actual en `details.resource`. El `DELETE` es lógico y **no** lleva `If-Match` (así lo define `openapi.yaml` v1.5.0). Sin `If-Match` se responde `422`.
- **Subtareas:** `PUT /tasks/{id}` reemplaza la lista completa; las subtareas ausentes se marcan como borradas. Las rutas `/tasks/{id}/subtasks` permiten crear, actualizar (con `If-Match`) y borrar una subtarea suelta.
- **Completar y reabrir:** `PATCH /tasks/{id}/complete` y `/reopen` exigen `Idempotency-Key` (UUID). Completar cambia `status`, `completedAt`, `version` y `rewardedAt`, y devuelve el `rewardResult` de la Fase 5. Reabrir no retira el premio: volver a completar responde `ALREADY_REWARDED`. Una tarea borrada responde `410 RESOURCE_DELETED`.
- **Idempotencia:** la tabla `idempotency_keys` guarda la respuesta por `(user_id, key)`. Repetir la misma llave con el mismo cuerpo devuelve la respuesta original (mismo `201`/`200`); con otro cuerpo responde `409 CONFLICT` con `details.reason = IDEMPOTENCY_KEY_REUSED`. Las llaves vencen a las 24 horas.
- **Sesiones de estudio:** `POST /study-sessions` calcula `durationMinutes = max(0, (endedAt - startedAt) - pausedSeconds) // 60`, todo en segundos. La materia es opcional y debe pertenecer al usuario. `GET /study-sessions/statistics` agrega las sesiones vigentes y devuelve `totalSessions`, `totalMinutes`, `averageMinutes`, `byMode`, `bySubject` y `daily` (día local según la zona IANA de cada sesión).
- **Paginación:** todas las listas aceptan `limit` (1–100) y `cursor`. El cursor es un JWT firmado que apunta a `(updated_at, id)` y está atado al usuario y a la colección; dura 24 horas. Se pide `limit + 1` para calcular `hasMore` sin contar la tabla.
- **Sincronización:** `GET /sync/state` devuelve `serverTime`, un `syncRunToken` de 30 minutos y el orden de colecciones (`semesters`, `subjects`, `tasks`, `study-sessions`, `materials`). Sin `syncToken` las listas son completas y excluyen lo borrado. Con `syncToken` son incrementales: devuelven lo cambiado desde ese punto **incluidas las lápidas** (`deletedAt`), filtrado por `updated_at >= watermark` y ordenado por `(updated_at, id)`. El `syncToken` dura 30 días; si venció o está manipulado se responde `410 SYNC_EXPIRED`.
- **Índices:** `(user_id, updated_at, id)` en `semesters`, `subjects`, `tasks` y `study_sessions`, y `ux (user_id, key)` en `idempotency_keys`.

## Gamificación y tienda (Fase 5)

- **Operaciones:** `GET /wallet`, `GET /wallet/transactions`, `GET /progress`, `GET /progress/weekly`, `GET /progress/streak`, `GET /progress/achievements`, `GET /store/items`, `GET /store/purchases`, `POST /store/purchases`, `GET /store/inventory` y `POST /store/inventory/{itemId}/use`. Son 11 operaciones nuevas con los `operationId` del contrato.
- **Fuente del saldo:** solo el servidor otorga XP y gemas. El cliente nunca envía cantidades; `rewardResult` acompaña a `PATCH /tasks/{id}/complete` y `POST /study-sessions`.
- **Billetera:** `wallets` guarda el saldo vigente y `wallet_transactions` el libro mayor de solo inserción (`task_reward`, `study_reward`, `lesson_reward`, `quiz_reward`, `purchase`, `admin_adjustment`, `welcome_bonus`). Ambos se escriben en la misma transacción, con `CHECK >= 0` en XP y gemas. Las cuentas anteriores a la Fase 5 reciben una billetera en cero en la migración.
- **Nivel:** `level = 1 + xp // 100`; el XP es acumulado y no se gasta. Las gemas sí se gastan en la tienda.

### Reglas de recompensa (provisionales)

Estos valores están **pendientes de confirmación con el equipo**. Se implementan así para poder probar la economía de extremo a extremo y se ajustan en un solo lugar (`app/modules/gamification/rewards.py`).

| Acción | XP | Gemas | Condición |
|---|---|---|---|
| Primera finalización de una tarea | 20 | 10 | Una sola vez por tarea (`tasks.rewarded_at`); reabrir y volver a completar no duplica el premio (`ALREADY_REWARDED`). |
| Sesión de estudio | 2 por minuto neto | 1 por minuto neto | Mínimo 5 minutos (`SESSION_TOO_SHORT`); la sesión no puede terminar más de 5 minutos en el futuro (`SESSION_INCOMPLETE`) ni cruzarse con otra vigente (`SESSION_OVERLAP`). |
| Primera finalización de una lección | 10 | 5 | Una sola vez por lección (`lesson_progress.rewarded_at`). |
| Primer aprobado de un cuestionario | 15 | 5 | Puntaje ≥ 70; se premia una vez por cuestionario. |
| Cuestionario perfecto (bonus) | 10 | 5 | Todas las respuestas correctas; se suma al premio de aprobado y se paga una sola vez. |
| Tope diario | 600 | 300 | Se aplica al premio de sesiones de estudio; al alcanzarlo se responde `DAILY_LIMIT_REACHED`. |

- **Sesiones:** el minuto neto es `(endedAt - startedAt - pausedSeconds) // 60`, el mismo que ya calcula la Fase 4. Las sesiones creadas con `Idempotency-Key` repetida devuelven el mismo `rewardResult` sin volver a premiar.
- **Tareas:** el premio se otorga al pasar a `completed`; si la tarea ya estaba completada y se repite la operación con otra llave, también responde `ALREADY_REWARDED` sin sumar.
- **Lecciones y cuestionarios:** se premian desde la Fase 6. El primer aprobado paga el premio base; un cuestionario perfecto suma el bonus una sola vez aunque se repita el intento. Repetir una lección ya premiada devuelve `ALREADY_REWARDED`; reprobar un cuestionario devuelve `NOT_ELIGIBLE`. Ambos premios reevalúan los logros.
- **Motivos del contrato:** se usan `ALREADY_REWARDED`, `DAILY_LIMIT_REACHED`, `SESSION_TOO_SHORT`, `SESSION_INCOMPLETE`, `SESSION_OVERLAP` y `NOT_ELIGIBLE`. `OUTSIDE_OFFLINE_WINDOW` queda reservado para la Fase 7 (ventana sin conexión).

### Racha

- Se calcula con los días locales (`users.time_zone`) que tienen al menos una sesión de estudio vigente y duración mayor que cero.
- `current` cuenta días consecutivos hacia atrás. Si la última actividad fue ayer, la racha sigue viva hasta que termine el día de hoy; si fue antes de ayer, vale 0.
- `longest` es el tramo más largo registrado. La fila `streaks` guarda una foto (`current`, `longest`, `last_active_date`) que se recalcula desde las sesiones, por lo que se puede reconstruir.
- Los logros `streak_3` y `streak_7` se desbloquean con la racha más larga.

### Progreso y logros

- `GET /progress` devuelve `totalStudyMinutes`, `completedTasks`, `currentStreak`, `longestStreak`, `level`, `xp` y `completedLessons`. Este último se acordó con el equipo (2026-11-25) y cuenta las lecciones finalizadas por el usuario.
- `GET /progress/weekly` devuelve exactamente 7 días hasta hoy en la zona del usuario, con `date`, `minutes` y `xp` por día, más `totalMinutes`, `weeklyXp` y `goalMinutes`. `goalMinutes` es la meta diaria de `user_preferences.daily_goal_minutes` multiplicada por 7. El registro crea la preferencia con 30 minutos, así que la meta semanal por defecto es 210; se respeta el valor guardado del usuario (el borrador del plan mencionaba 60 minutos por defecto, pero la preferencia real manda).
- Los minutos se agrupan por la fecha local de `startedAt`; el XP por la fecha local del movimiento en `wallet_transactions`.
- `GET /progress/achievements` devuelve el catálogo sembrado con `code`, `title`, `description`, `unlocked`, `unlockedAt` y `progress { current, target }`. Los logros `first_material`, `first_lesson`, `quiz_pass` y `quiz_perfect` usan los materiales vigentes, las lecciones finalizadas y los cuestionarios aprobados o perfectos del usuario.
- El desbloqueo es idempotente: cada premio reevalúa el catálogo y solo inserta en `user_achievements` lo que aún falta.

### Tienda e inventario

- `GET /store/items` lista el catálogo activo ordenado por precio. Cada artículo incluye `code`, un identificador estable que usa la app para reconocerlo. El catálogo lo siembran `scripts/seed_demo.py` (4 artículos de 60, 80, 100 y 250 gemas) y la migración de avatares (9 avatares de 5 gemas); no hay endpoint de administración.
- `POST /store/purchases` exige `Idempotency-Key` y bloquea la fila de la billetera (`SELECT ... FOR UPDATE`) antes de descontar. Si no alcanza responde `422 INSUFFICIENT_GEMS` con `details.required` y `details.available`; en ese caso no descuenta, no crea la compra y no entrega inventario.
- La compra guarda el precio unitario del momento (`unit_price_gems`) y el total (`total_gems`). Repetir la misma llave con el mismo cuerpo devuelve la misma compra; con otro cuerpo responde `409 CONFLICT` (`IDEMPOTENCY_KEY_REUSED`).
- `GET /store/inventory` solo devuelve artículos con cantidad mayor que cero e incluye `itemId`, `code` y `quantity`. `POST /store/inventory/{itemId}/use` exige `Idempotency-Key`, descuenta unidades y registra el uso con el efecto del artículo; si no hay unidades responde `422 VALIDATION_ERROR` sin modificar el inventario.
- **Concurrencia:** dos compras simultáneas con saldo para una sola unidad dan una `200` y una `422`, nunca un saldo negativo. Está cubierto por una prueba de integración con dos hilos.

### Avatares de perfil (Fase 9)

- `users.avatar_id` guarda el código del avatar elegido; toda cuenta nace con `avatar_default`. El perfil devuelve `avatarId` y `PUT /users/me` lo acepta con `If-Match`.
- `avatar_default` siempre está disponible y `avatar_primeros_pasos` se entrega al desbloquear `first_task` (“Primera tarea”); se puede usar solo cuando está en el inventario. Ninguno de los dos aparece en el catálogo de la tienda.
- Los nueve avatares restantes se compran a 5 gemas y solo se pueden seleccionar si están en el inventario. Un código inexistente responde `422 INVALID_AVATAR`; uno no comprado responde `403 AVATAR_NOT_OWNED`.
- Las imágenes viven en la app Android (`app/src/main/res/drawable-nodpi/`); el backend solo guarda el código. Los nombres de archivo están en `docs/avatares.md`.

## Materiales y aprendizaje con IA (Fase 6)

- **Operaciones nuevas (18):** materiales (`listMaterials`, `createTextMaterial`, `uploadPdf`, `getMaterial`, `deleteMaterial`, `processMaterial`, `getMaterialProcessing`, `retryMaterialProcessing`) y aprendizaje (`listMaterialTopics`, `listLessons`, `listFlashcards`, `listQuizzes`, `getLesson`, `completeLesson`, `saveLessonProgress`, `reviewFlashcard`, `listQuizAttempts`, `submitQuizAttempt`).
- **Reparto de almacenamiento:** PostgreSQL guarda el estado y el historial (`materials`, `processing_jobs`, `lesson_progress`, `flashcard_reviews`, `quiz_attempts`). MongoDB guarda el texto extraído (`material_texts`), el contenido generado (`generated_content`), la caché por hash (`generated_cache`) y un índice de recursos (`learning_index`). Los PDF originales viven en GridFS.
- **Cola:** `POST /materials/{id}/process` crea un `processing_job` y publica en la cola durable `lumi.materials` el mensaje `{jobId, materialId, userId, language, attempts}`. El worker hace `ack` solo al terminar; los fallos reintentables se reencolan con espera exponencial hasta `WORKER_MAX_ATTEMPTS` y después van a `lumi.materials.dlq`. Un mensaje repetido o un material ya completo no vuelven a llamar a Gemini.
- **Etapas y avance:** `file_validation` (10 %), `text_extraction` (30 %), `segmentation` (45 %), `content_generation` (70 %) e `indexing` (90 %). `GET /materials/{id}/processing` devuelve `status`, `stage`, `progressPercent` y `processingJobId`; el material pasa a `completed` con 100 %.
- **Extracción:** los PDF se validan por firma `%PDF-` y tamaño (`MATERIAL_MAX_BYTES`, 20 MB por defecto); el texto se extrae con `pypdf` y se segmenta por párrafos en bloques de 4000 caracteres. Un PDF sin texto responde `TEXT_EXTRACTION_EMPTY` (requiere OCR, fuera de alcance). El material de texto admite hasta `MATERIAL_MAX_TEXT_CHARS` (200 000).
- **Generación:** Gemini recibe título, texto de origen e idioma (`Accept-Language`, `es` por defecto) y devuelve temas, hasta 5 lecciones, hasta 10 tarjetas y 1 cuestionario de máximo 5 preguntas. El servidor asigna UUID a lecciones, tarjetas y preguntas, y `optionId` a las opciones; la salida se valida con Pydantic y las citas textuales son obligatorias. El modelo por defecto es `gemini-3.5-flash-lite` (`gemini-2.5-flash` fue retirado para cuentas nuevas).
- **Caché y cuota:** la generación se guarda por `SHA-256(texto) + idioma`. Un acierto de caché no llama a Gemini ni consume cuota. `AI_DAILY_LIMIT_PER_USER` cuenta los trabajos con `ai_used = true` completados desde la medianoche local del usuario; al agotarse responde `429 QUOTA_EXCEEDED` con `details.limit` y `details.used`. `MATERIAL_MAX_PENDING_JOBS` limita los trabajos activos y responde `429 RATE_LIMITED`.
- **Errores propios de la fase:** `UNSUPPORTED_FILE` (415), `FILE_TOO_LARGE` (413), `TEXT_EXTRACTION_EMPTY` y `TEXT_EXTRACTION_FAILED` (fallo del trabajo), `MATERIAL_FAILED` al reintentar procesar un material fallido sin `/retry`, `MATERIAL_NOT_FAILED` al reintentar uno que no falló, y `MATERIAL_NOT_READY` / `MATERIAL_CONTENT_MISSING` cuando se pide contenido que aún no existe.
- **Lectura del contenido:** temas, lecciones, tarjetas y cuestionarios se sirven desde MongoDB solo si el material está `completed` y pertenece al usuario. Una lección o tarjeta de otro usuario responde `404`; un material borrado responde `410 RESOURCE_DELETED`. Los cuestionarios nunca exponen `correctOptionIds`.
- **Recompensas (provisionales):** completar una lección por primera vez otorga 10 XP + 5 gemas; aprobar un cuestionario (≥ 70) otorga 15 XP + 5 gemas y acertar todo suma 10 XP + 5 gemas más. Se registran como `lesson_reward` y `quiz_reward` en `wallet_transactions`; repetir la operación devuelve `ALREADY_REWARDED`. Los repasos de tarjetas no otorgan premio.
- **Idempotencia:** `completeLesson`, `reviewFlashcard` y `submitQuizAttempt` exigen `Idempotency-Key` y guardan la respuesta; repetir la llave con el mismo cuerpo devuelve el mismo resultado.
- **Desarrollo sin servicios externos:** con `APP_ENV=development` y marcadores en `MONGODB_URI`/`RABBITMQ_URL`, los almacenes son en memoria y el publicador corre el pipeline en un hilo. El 2026-12-03 se verificó el flujo completo con Gemini real (texto de fotosíntesis → 3 lecciones, 5 tarjetas y 1 cuestionario de 5 preguntas) usando el PostgreSQL de Docker. MongoDB Atlas y CloudAMQP no se pudieron probar en local porque el `.env` conserva los marcadores; queda pendiente configurarlos en Render y repetir la prueba contra los servicios reales.

## Notificaciones push y recordatorios (Fase 7)

- **Operaciones del contrato (4):** `POST /notifications/devices` (`registerDevice`), `DELETE /notifications/devices/{deviceId}` (`unregisterDevice`), `GET /users/me/notification-settings` (`getNotificationSettings`) y `PUT /users/me/notification-settings` (`updateNotificationSettings`). Con esta fase el contrato queda cubierto al 100 % (72 de 72 operaciones).
- **Dispositivos:** la tabla `devices` guarda `device_id`, `fcm_token`, plataforma, idioma y `last_seen_at`. El token FCM es único: si el mismo teléfono inicia sesión con otra cuenta, la fila se mueve a la cuenta actual para no enviar avisos a quien ya cerró sesión. La app registra el token después de cada autenticación y al restaurar una sesión, además de atender las rotaciones de Firebase; así no depende de que `onNewToken()` ocurra después del login. `DELETE` es un borrado lógico e idempotente: responde `204` aunque el dispositivo ya no exista.
- **Ajustes:** `notification_settings` guarda los tres interruptores y tres horas: `reminderTime` (estudio), `streakReminderTime` (racha) y `taskReminderTime` (tareas). Sin fila guardada, `GET` devuelve `studyReminder=true`, `taskDue=true`, `streakAtRisk=true`, `reminderTime=20:00`, `streakReminderTime=18:00` y `taskReminderTime=08:00`. El `PUT` no usa `If-Match` (así lo define `api/openapi.yaml` v1.6.0) y, si se omite una hora, conserva la actual. La app Android edita estos valores desde Perfil > Configuración > Notificaciones: envía siempre los tres interruptores y las tres horas en `HH:mm`. Al iniciar sesión, la app alinea el `timeZone` del perfil con el del dispositivo (`PUT /users/me` con `If-Match`); las cuentas de Google nacen en `UTC` y, sin esa alineación, la hora se interpretaría con el desfase del dispositivo.
- **FCM:** `app/integrations/fcm.py` usa `firebase-admin` y lee la cuenta de servicio de `FCM_SERVICE_ACCOUNT_JSON_PATH`. El JSON nunca se versiona. En desarrollo, sin archivo, se usa un enviador que solo escribe en el log; en producción, sin credenciales, el cron responde `503 SERVICE_UNAVAILABLE`. Los tokens muertos (`UnregisteredError` o `SenderIdMismatchError`) se dan de baja en el acto.
- **Cron interno:** `POST /api/v1/internal/jobs/reminders` protegido con el encabezado `X-Cron-Token` contra `REMINDER_CRON_TOKEN`. No forma parte del contrato (`include_in_schema=False`) y no aparece en Swagger: es una tarea operativa. Sin `compact` responde `{"usersEvaluated": n, "notificationsSent": n, "failures": n}`; con `?compact=true` responde `204` sin cuerpo después de ejecutar el trabajo. Sin token configurado responde `503` y con un token distinto, `401`. cron-job.org usa el modo compacto cada minuto mediante una cabecera `X-Cron-Token` y también despierta el servicio Free de Render. GitHub conserva una ejecución manual de respaldo. El backend registra el resumen para distinguir un fallo del cron, del registro de dispositivos o de FCM.
- **Calentamiento opcional:** `GET /api/v1/health/ping` es una ruta oculta que responde `204 No Content` sin consultar la base de datos. Puede llamarse cada 10 minutos desde cron-job.org para reducir la posibilidad de suspensión del servicio Free. El health check normal continúa usando `/api/v1/health`.
- **Reglas de envío:** cada tipo se evalúa únicamente cuando la hora y el minuto locales coinciden exactamente con la configuración del usuario. El recordatorio de estudio se envía si no hay sesiones hoy; las tareas se avisan si hay pendientes con `dueDate` igual al día local; la racha se avisa si la racha actual es mayor que cero y hoy no hay actividad. Las tres horas se interpretan en el `timeZone` del perfil. El scheduler externo debe ejecutarse cada minuto para poder atender cualquier minuto que seleccione el usuario.
- **Idempotencia por hora:** `notification_deliveries` evita repetir una misma combinación de usuario, tipo, fecha y minuto configurado. No se activa una deduplicación diaria: si el usuario cambia de 08:00 a 09:00 el mismo día, el aviso puede enviarse de nuevo a las 09:00. El texto se elige entre español e inglés según el idioma del dispositivo (con español por defecto).
- **Pruebas:** FCM simulado, registro y baja de dispositivos, valores por defecto, validación, token del cron, tareas del día, recordatorio de estudio, racha en peligro, idempotencia por minuto, reenvío al cambiar la hora, calentamiento opcional y baja automática de tokens inválidos. La prueba real debe verificar el JSON del workflow (`usersEvaluated`, `notificationsSent`, `failures`) y el `POST` correspondiente en los logs de Render.

## Variables de entorno

El archivo real `backend/.env` está ignorado por Git. Se versiona `.env.example` con marcadores, sin secretos.

| Variable | Fase | Uso |
|---|---|---|
| `APP_ENV` | 1 | Entorno (`development`, `production`). |
| `APP_BASE_URL` | 1 | URL pública del API. |
| `CORS_ORIGINS` | 1 | Orígenes permitidos, separados por coma. |
| `DATABASE_URL` | 2 | PostgreSQL con `postgresql+psycopg://` y `sslmode=require` en producción. |
| `MONGODB_URI`, `MONGODB_DB` | 6 | MongoDB Atlas: PDFs en GridFS y contenido generado. |
| `RABBITMQ_URL`, `RABBITMQ_QUEUE`, `RABBITMQ_DLQ` | 6 | Cola durable de trabajos y cola de mensajes muertos (`lumi.materials` y `lumi.materials.dlq` por defecto). |
| `WORKER_ENABLED`, `WORKER_MAX_ATTEMPTS` | 6 | Activa el consumidor en el proceso del API y fija los reintentos antes de la DLQ (3 por defecto). |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_BASE_URL`, `AI_DAILY_LIMIT_PER_USER` | 6 | Generación con IA y cuota diaria por usuario (20 por defecto). |
| `AI_MAX_ATTEMPTS`, `AI_RETRY_BASE_SECONDS`, `AI_TIMEOUT_SECONDS`, `AI_MAX_SOURCE_CHARS` | 6 | Reintentos, tiempo máximo y recorte del texto enviado a Gemini (40 000 caracteres por defecto). |
| `MATERIAL_MAX_BYTES`, `MATERIAL_MAX_TEXT_CHARS`, `MATERIAL_MAX_PENDING_JOBS` | 6 | Límites de carga y de trabajos activos por usuario (20 MB, 200 000 caracteres y 5 trabajos). |
| `JWT_SECRET` | 3 | Clave HS256 de al menos 32 caracteres. Obligatoria en producción. |
| `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS` | 3 | Vigencia del access token (15 min) y del refresh (30 días). |
| `PASSWORD_RESET_MINUTES` | 3 | Vigencia del token de restablecimiento (30 min). |
| `GOOGLE_WEB_CLIENT_ID` | 3 | Audiencia esperada en los ID tokens de Google. |
| `SYNC_RUN_MINUTES`, `SYNC_TOKEN_DAYS`, `CURSOR_HOURS`, `IDEMPOTENCY_HOURS` | 4 | Vigencias de sincronización (30 min / 30 días), cursores (24 h) e idempotencia (24 h). Tienen valores por defecto y no son secretos. |
| `BREVO_API_KEY` | 3 | Llave de Brevo (solo permiso de *Emails transaccionales*) para enviar el correo de recuperación de contraseña. Sin ella no se envía. `MAIL_FROM` y `MAIL_FROM_NAME` (opcionales) fijan el remitente, que debe estar verificado en Brevo. |
| `REMINDER_CRON_TOKEN` | 7 | Token compartido con el workflow de recordatorios; sin él el cron interno queda deshabilitado. |
| `FCM_SERVICE_ACCOUNT_JSON_PATH` | 7 | Ruta del JSON de la cuenta de servicio de Firebase (fuera del repositorio). |
| `REMINDER_QUIET_FROM_HOUR` | 7 | Obsoleta desde Fase 8; la hora de tareas se configura por usuario mediante `taskReminderTime`. |

En Render, estas variables se configuran en el panel del servicio, nunca en el repositorio.

## Despliegue en Render

**Opción rápida (blueprint):** en Render, `New > Blueprint`, conectar el repositorio, elegir la rama `main` y aplicar el `render.yaml` de la raíz. Crea el servicio `lumi-api` en el plan **Free**, desde `main`, con el build, el arranque, el health check y el auto deploy ya configurados. Solo hay que completar `DATABASE_URL` con la cadena de Neon.

**Servicio desplegado (2026-12-01):** `https://lumi-api-e9hw.onrender.com` — `/docs` y `/api/v1/health` públicos, con `database: ok`.

`DATABASE_URL` se declara con `sync: false` en el blueprint: Render la pide en el panel y no la crea sola. Si falta, el build falla al ejecutar `alembic upgrade head`.

`JWT_SECRET` y `GOOGLE_WEB_CLIENT_ID` se añaden a mano en el panel desde la Fase 3. El arranque en producción **falla a propósito** si `JWT_SECRET` no existe o tiene menos de 32 caracteres: sin firma no hay tokens y es preferible que Render mantenga el despliegue anterior vivo antes que servir un API insegura.

Para generar la clave sin escribirla en el repositorio:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

**Opción manual:**

1. Crear un **Web Service** conectado al repositorio de GitHub.
2. **Root Directory:** `backend` (el repositorio también contiene la app Android).
3. Runtime: **Python 3.12** (`PYTHON_VERSION=3.12.10` en las variables de entorno).
4. **Compute plan:** elegir **Free**. Si se elige un plan de pago, Render pide tarjeta.
5. Build command:

   ```text
   pip install -r requirements.txt && alembic upgrade head
   ```

6. Start command:

   ```text
   uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```

7. Health check path: `/api/v1/health`.
8. Variables del panel: `APP_ENV=production`, `APP_BASE_URL=https://<servicio>.onrender.com`, `CORS_ORIGINS=https://<servicio>.onrender.com`, `DATABASE_URL` de Neon, `PYTHON_VERSION=3.12.10`, `JWT_SECRET` (mínimo 32 caracteres aleatorios) y `GOOGLE_WEB_CLIENT_ID`, y en su fase las claves restantes.
9. Auto deploy: **desde `main`**, la rama predeterminada que contiene el workflow operativo del cron.

### Notificaciones push en Render (Fase 7)

1. En Firebase Console, crea el proyecto Android (o usa el de la app; debe ser el mismo que su `google-services.json`, o FCM no reconocerá los tokens), descarga la **cuenta de servicio** y guárdala fuera del repositorio.
2. En Render, abre el servicio `lumi-api` → **Environment** → **Secret Files** → crea `firebase-service-account.json` con el contenido del JSON. Render lo monta en `/etc/secrets/firebase-service-account.json`.
3. Añade `FCM_SERVICE_ACCOUNT_JSON_PATH=/etc/secrets/firebase-service-account.json` y `REMINDER_CRON_TOKEN=<token aleatorio>` en las variables del servicio.
4. En GitHub → **Settings → Secrets and variables → Actions**, crea `LUMI_API_URL=https://lumi-api-e9hw.onrender.com` y `REMINDER_CRON_TOKEN` con el mismo valor.
5. Guarda los cambios: Render reinicia. Configura cron-job.org siguiendo [`docs/cron-externo.md`](../docs/cron-externo.md). Para una prueba manual alternativa, usa **Run workflow** en la pestaña Actions. La salida debe mostrar el JSON del cron y Render debe registrar `POST /api/v1/internal/jobs/reminders -> 200`.

Comprobación manual del endpoint (sustituye las variables en tu terminal, no las pegues en el repositorio):

```powershell
$env:API_URL = "https://lumi-api-e9hw.onrender.com"
$env:REMINDER_CRON_TOKEN = "el-token-configurado"
Invoke-RestMethod -Method Post -Uri "$env:API_URL/api/v1/internal/jobs/reminders" `
  -Headers @{ "X-Cron-Token" = $env:REMINDER_CRON_TOKEN }
```

La respuesta trae `usersEvaluated`, `notificationsSent` y `failures`. `failures` cuenta los tokens que FCM rechazó; esos dispositivos quedan dados de baja.

### Calentar el servicio

El plan gratuito de Render duerme el servicio tras un periodo de inactividad. Antes de una demo:

```powershell
cd backend
.\scripts\warmup.ps1 -BaseUrl "https://<servicio>.onrender.com"
```

El script reintenta `GET /api/v1/health`, muestra el tiempo de respuesta y el JSON de estado.

## Solución de problemas

- **`python` abre otra versión:** usa `py -3.12 -m venv .venv`.
- **`Activate.ps1` bloqueado:** ejecuta `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
- **`alembic` no encuentra la base:** revisa `DATABASE_URL` en `backend/.env` y ejecuta desde `backend/`.
- **`alembic upgrade head` falla con `sslmode`:** la URL de Neon debe conservar `?sslmode=require`.
- **La semilla dice que faltan tablas:** ejecuta antes `alembic upgrade head`.
- **`/health` marca `database: down`:** prueba la conexión con `psql` o con `alembic current`; revisa que Neon no esté pausado.
- **`/docs` no carga:** confirma que `uvicorn` se lanzó desde `backend/`, no desde la raíz.
- **Swagger sin `/api/v1`:** las rutas se montan con el prefijo; si no aparece, revisa `app.include_router(..., prefix=API_PREFIX)` en `app/main.py`.
- **El deploy de Render falla en menos de un minuto:** casi siempre falta `DATABASE_URL` en *Environment* o empieza con `postgresql://`; debe ser `postgresql+psycopg://` y terminar en `?sslmode=require`.
- **El cron responde 401:** el encabezado `X-Cron-Token` no coincide con `REMINDER_CRON_TOKEN` en Render (o falta el secreto en GitHub).
- **El cron responde 503:** falta `REMINDER_CRON_TOKEN` o `FCM_SERVICE_ACCOUNT_JSON_PATH` en Render, o el archivo de la cuenta de servicio no existe en la ruta indicada.
- **El cron responde 200 pero `notificationsSent` es 0:** revisa que la app haya registrado el token, que los ajustes del usuario estén activos, que la hora local supere el horario de silencio y que hoy no se haya enviado ya ese mismo aviso.

## Documentación relacionada

- `README.md` (raíz): visión general del repositorio y arranque de la app Android.
- `AGENTS.md`: comandos y convenciones para agentes de IA.
- `PLAN_EJECUTOR_LUMI.md`: fases, criterios de aceptación y estado del proyecto.
- `docs/ia/`: bitácora de uso de IA (excepción versionada).
