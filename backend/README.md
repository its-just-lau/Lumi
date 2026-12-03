# Backend de Lumi

API REST del proyecto Lumi. Implementa el contrato `api/openapi.yaml` (v1.4.0) bajo el prefijo `/api/v1`. Esta guía se actualiza en cada fase del plan (`PLAN_EJECUTOR_LUMI.md`).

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

La migración inicial está en `alembic/versions/8eb960bc77f1_esquema_inicial.py`. Crea las tablas de autenticación, perfil, núcleo académico, tienda y logros. El correo de `users` es único sin distinguir mayúsculas mediante el índice `uq_users_email_lower`. La migración de la Fase 4 (`b1f4c7d2e9a3_fase4_nucleo_academico.py`) agrega `study_sessions` e `idempotency_keys` y los índices `(user_id, updated_at, id)` que usan las listas sincronizables.

### Modelo de datos

Diagrama de las tablas implementadas hasta la Fase 5. Las tablas de materiales, cuestionarios y notificaciones se agregan en las fases 6 y 7 con sus propias migraciones.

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

### Comparación con el contrato

```powershell
python scripts/diff_openapi.py          # informa diferencias y sale con 0
python scripts/diff_openapi.py --strict # sale con 1 si hay diferencias
```

Compara rutas, métodos y `operationId`; los esquemas se validan con Schemathesis (siguiente apartado) y la integración en CI llega en la Fase 8. Al cerrar la Fase 4 informa 72 operaciones en el contrato y 39 implementadas (salud, auth, perfil, núcleo académico, sesiones de estudio y sincronización); las 33 restantes son materiales, IA, progreso, tienda y notificaciones.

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
- `rewardResult` viaja como `null` hasta la Fase 5, aunque `RewardResult` no sea anulable en el contrato. Está aprobado por el equipo y se corrige cuando la Fase 5 devuelva recompensas reales.

## Estructura actual

```text
backend/
├── README.md
├── .env.example
├── alembic.ini
├── alembic/
│   ├── env.py                  # lee DATABASE_URL y registra los modelos
│   └── versions/               # migración inicial, Fase 4 y Fase 5
├── docs/
│   └── modelo-datos.md         # diagrama ER en Mermaid
├── pyproject.toml              # configuración de ruff y pytest
├── requirements.txt
├── requirements-dev.txt
├── scripts/
│   ├── diff_openapi.py
│   ├── seed_demo.py
│   └── warmup.ps1
├── tests/
│   ├── unit/                   # salud, errores, idioma, tokens, ETag, Google, sync, cursores, esquemas y recompensas
│   └── integration/            # migraciones, semilla, health, auth, académicos, tareas, estudio, sync y gamificación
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
    │   └── google.py           # verificación de ID tokens de Google
    ├── shared/
    │   ├── pagination.py       # cursor firmado y orden (updated_at, id)
    │   ├── sync.py             # syncRunToken, syncToken y contexto incremental
    │   ├── idempotency.py      # Idempotency-Key y respuestas guardadas
    │   └── rewards.py          # esquemas de recompensa (Fase 5)
    └── modules/
        ├── academics/          # semestres y materias
        ├── achievements/       # catálogo de logros
        ├── auth/               # registro, login, tokens, resets y Google
        ├── gamification/       # billetera, recompensas, racha, progreso y logros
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
- **Preferencias:** `PUT /users/me/preferences` no lleva `If-Match` (así lo define el contrato v1.4.0). Los campos omitidos conservan su valor actual.
- **Eliminación:** `DELETE /users/me` responde `202`, marca `deleted_at` y revoca las sesiones. El periodo de gracia sigue pendiente de confirmar.
- **Recuperación de contraseña:** `POST /auth/password/forgot` responde siempre `202` para no revelar si el correo existe. El envío de correo no está implementado: en desarrollo el token de un solo uso (30 minutos) se escribe en el log de `lumi.auth`; en producción solo se registra que falta el servicio de correo. `POST /auth/password/reset` consume el token y cierra todas las sesiones de la cuenta.
- **Google:** `POST /auth/google` verifica firma, expiración, emisor, `email_verified` y audiencia con `google-auth`. Si el correo no existe se crea la cuenta con zona horaria `UTC` (Google no la entrega); si existe, se vincula y se conserva la contraseña local.
- **Códigos de error añadidos:** `INVALID_CREDENTIALS`, `EMAIL_ALREADY_EXISTS`, `TOKEN_EXPIRED` y `REFRESH_TOKEN_INVALID`. El cliente Android ya los reconoce; el contrato los admite porque su lista de códigos es abierta.

## Núcleo académico y sincronización (Fase 4)

- **Recursos:** `semesters`, `subjects`, `tasks` (con `subtasks`) y `study-sessions`, más `GET /sync/state`. Son 25 operaciones nuevas: `listSemesters`, `createSemester`, `getSemester`, `updateSemester`, `deleteSemester`, las equivalentes de materias y tareas, `createSubtask`/`updateSubtask`/`deleteSubtask`, `completeTask`/`reopenTask`, `listStudySessions`/`createStudySession`/`getStudySession`/`getStudyStatistics` y `getSyncState`.
- **IDs del cliente:** semestres, materias, tareas, subtareas y sesiones reciben el `id` en el cuerpo. Si ya existe en cualquier cuenta se responde `409 CONFLICT` con `details.reason = ID_ALREADY_EXISTS`; así el reintento de un `POST` no duplica filas.
- **Concurrencia:** las lecturas `GET /{id}` devuelven `ETag: "<version>"`. Los `PUT` exigen `If-Match`; si la versión cambió responden `409 VERSION_CONFLICT` con el recurso actual en `details.resource`. El `DELETE` es lógico y **no** lleva `If-Match` (así lo define `openapi.yaml` v1.4.0). Sin `If-Match` se responde `422`.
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
- **Billetera:** `wallets` guarda el saldo vigente y `wallet_transactions` el libro mayor de solo inserción (`task_reward`, `study_reward`, `purchase`, `admin_adjustment`, `welcome_bonus`). Ambos se escriben en la misma transacción, con `CHECK >= 0` en XP y gemas. Las cuentas anteriores a la Fase 5 reciben una billetera en cero en la migración.
- **Nivel:** `level = 1 + xp // 100`; el XP es acumulado y no se gasta. Las gemas sí se gastan en la tienda.

### Reglas de recompensa (provisionales)

Estos valores están **pendientes de confirmación con el equipo**. Se implementan así para poder probar la economía de extremo a extremo y se ajustan en un solo lugar (`app/modules/gamification/rewards.py`).

| Acción | XP | Gemas | Condición |
|---|---|---|---|
| Primera finalización de una tarea | 20 | 10 | Una sola vez por tarea (`tasks.rewarded_at`); reabrir y volver a completar no duplica el premio (`ALREADY_REWARDED`). |
| Sesión de estudio | 2 por minuto neto | 1 por minuto neto | Mínimo 5 minutos (`SESSION_TOO_SHORT`); la sesión no puede terminar más de 5 minutos en el futuro (`SESSION_INCOMPLETE`) ni cruzarse con otra vigente (`SESSION_OVERLAP`). |
| Tope diario | 600 | 300 | Se aplica al premio de sesiones de estudio; al alcanzarlo se responde `DAILY_LIMIT_REACHED`. |

- **Sesiones:** el minuto neto es `(endedAt - startedAt - pausedSeconds) // 60`, el mismo que ya calcula la Fase 4. Las sesiones creadas con `Idempotency-Key` repetida devuelven el mismo `rewardResult` sin volver a premiar.
- **Tareas:** el premio se otorga al pasar a `completed`; si la tarea ya estaba completada y se repite la operación con otra llave, también responde `ALREADY_REWARDED` sin sumar.
- **Motivos del contrato:** se usan `ALREADY_REWARDED`, `DAILY_LIMIT_REACHED`, `SESSION_TOO_SHORT`, `SESSION_INCOMPLETE` y `SESSION_OVERLAP`. `NOT_ELIGIBLE` y `OUTSIDE_OFFLINE_WINDOW` quedan reservados para las fases 6 y 7 (contenido generado y ventana sin conexión).

### Racha

- Se calcula con los días locales (`users.time_zone`) que tienen al menos una sesión de estudio vigente y duración mayor que cero.
- `current` cuenta días consecutivos hacia atrás. Si la última actividad fue ayer, la racha sigue viva hasta que termine el día de hoy; si fue antes de ayer, vale 0.
- `longest` es el tramo más largo registrado. La fila `streaks` guarda una foto (`current`, `longest`, `last_active_date`) que se recalcula desde las sesiones, por lo que se puede reconstruir.
- Los logros `streak_3` y `streak_7` se desbloquean con la racha más larga.

### Progreso y logros

- `GET /progress` devuelve `totalStudyMinutes`, `completedTasks`, `currentStreak`, `longestStreak`, `level`, `xp` y `completedLessons`. Este último se acordó con el equipo (2026-11-25) y vale 0 hasta que la Fase 6 implemente las lecciones.
- `GET /progress/weekly` devuelve exactamente 7 días hasta hoy en la zona del usuario, con `date`, `minutes` y `xp` por día, más `totalMinutes`, `weeklyXp` y `goalMinutes`. `goalMinutes` es la meta diaria de `user_preferences.daily_goal_minutes` multiplicada por 7. El registro crea la preferencia con 30 minutos, así que la meta semanal por defecto es 210; se respeta el valor guardado del usuario (el borrador del plan mencionaba 60 minutos por defecto, pero la preferencia real manda).
- Los minutos se agrupan por la fecha local de `startedAt`; el XP por la fecha local del movimiento en `wallet_transactions`.
- `GET /progress/achievements` devuelve el catálogo sembrado con `code`, `title`, `description`, `unlocked`, `unlockedAt` y `progress { current, target }`. Los logros de materiales, lecciones y cuestionarios (`first_material`, `first_lesson`, `quiz_pass`, `quiz_perfect`) quedan bloqueados con avance 0 hasta la Fase 6.
- El desbloqueo es idempotente: cada premio reevalúa el catálogo y solo inserta en `user_achievements` lo que aún falta.

### Tienda e inventario

- `GET /store/items` lista el catálogo activo ordenado por precio. El catálogo lo siembra `scripts/seed_demo.py` (4 artículos de 60, 80, 100 y 250 gemas); no hay endpoint de administración.
- `POST /store/purchases` exige `Idempotency-Key` y bloquea la fila de la billetera (`SELECT ... FOR UPDATE`) antes de descontar. Si no alcanza responde `422 INSUFFICIENT_GEMS` con `details.required` y `details.available`; en ese caso no descuenta, no crea la compra y no entrega inventario.
- La compra guarda el precio unitario del momento (`unit_price_gems`) y el total (`total_gems`). Repetir la misma llave con el mismo cuerpo devuelve la misma compra; con otro cuerpo responde `409 CONFLICT` (`IDEMPOTENCY_KEY_REUSED`).
- `GET /store/inventory` solo devuelve artículos con cantidad mayor que cero. `POST /store/inventory/{itemId}/use` exige `Idempotency-Key`, descuenta unidades y registra el uso con el efecto del artículo; si no hay unidades responde `422 VALIDATION_ERROR` sin modificar el inventario.
- **Concurrencia:** dos compras simultáneas con saldo para una sola unidad dan una `200` y una `422`, nunca un saldo negativo. Está cubierto por una prueba de integración con dos hilos.


El archivo real `backend/.env` está ignorado por Git. Se versiona `.env.example` con marcadores, sin secretos.

| Variable | Fase | Uso |
|---|---|---|
| `APP_ENV` | 1 | Entorno (`development`, `production`). |
| `APP_BASE_URL` | 1 | URL pública del API. |
| `CORS_ORIGINS` | 1 | Orígenes permitidos, separados por coma. |
| `DATABASE_URL` | 2 | PostgreSQL con `postgresql+psycopg://` y `sslmode=require` en producción. |
| `MONGODB_URI`, `MONGODB_DB` | 6 | MongoDB Atlas para contenido generado. |
| `RABBITMQ_URL`, `WORKER_ENABLED` | 6 | Cola de procesamiento de materiales. |
| `JWT_SECRET` | 3 | Clave HS256 de al menos 32 caracteres. Obligatoria en producción. |
| `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS` | 3 | Vigencia del access token (15 min) y del refresh (30 días). |
| `PASSWORD_RESET_MINUTES` | 3 | Vigencia del token de restablecimiento (30 min). |
| `GOOGLE_WEB_CLIENT_ID` | 3 | Audiencia esperada en los ID tokens de Google. |
| `SYNC_RUN_MINUTES`, `SYNC_TOKEN_DAYS`, `CURSOR_HOURS`, `IDEMPOTENCY_HOURS` | 4 | Vigencias de sincronización (30 min / 30 días), cursores (24 h) e idempotencia (24 h). Tienen valores por defecto y no son secretos. |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `AI_DAILY_LIMIT_PER_USER` | 6 | Generación con IA. |
| `REMINDER_CRON_TOKEN`, `FCM_SERVICE_ACCOUNT_JSON_PATH` | 7 | Recordatorios opcionales. |

En Render, estas variables se configuran en el panel del servicio, nunca en el repositorio.

## Despliegue en Render

**Opción rápida (blueprint):** en Render, `New > Blueprint`, conectar el repositorio, elegir la rama `develop` y aplicar el `render.yaml` de la raíz. Crea el servicio `lumi-api` en el plan **Free**, desde `develop`, con el build, el arranque, el health check y el auto deploy ya configurados. Solo hay que completar `DATABASE_URL` con la cadena de Neon.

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
9. Auto deploy: **desde `develop` mientras el proyecto está en desarrollo**. El plan original decía `main`, pero la regla de Git acordada mantiene `main` intacta hasta la entrega final; en la Fase 8 se cambia a `main`.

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

## Documentación relacionada

- `README.md` (raíz): visión general del repositorio y arranque de la app Android.
- `AGENTS.md`: comandos y convenciones para agentes de IA.
- `PLAN_EJECUTOR_LUMI.md`: fases, criterios de aceptación y estado del proyecto.
- `docs/ia/`: bitácora de uso de IA (excepción versionada).
