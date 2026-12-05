# Bitácora de uso de IA

Registro exigido por la rúbrica y por la sección 10 del plan. Cada entrada documenta fecha, herramienta, instrucción, resultado, corrección manual, errores detectados y revisor. Esta carpeta es la excepción versionada de `.gitignore`.

## 2026-12-03 — Fase 5: gamificación, progreso, logros y tienda

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash Free (agente de código).
- **Instrucción (resumen):** ejecutar la Fase 5 del plan (F5-01 a F5-11): recompensa única de tareas y sesiones, `rewardResult` real, billetera y libro mayor paginado, racha por zona horaria, progreso general y semanal, logros con desbloqueo, tienda, inventario, compras y usos idempotentes, migración, pruebas y documentación. Sin tocar la app Android ni `api/openapi.yaml` (v1.4.0). Los valores de recompensa eran provisionales hasta confirmarlos con el equipo.
- **Resultado:** se añadió el módulo `gamification` (`entities`, `repositories`, `services`, `schemas`, `controllers` y `rewards`) y se completó `store` con catálogo, inventario, historial de compras y uso de artículos. La migración `c7d2e9a4f6b1` crea `wallets`, `wallet_transactions`, `streaks`, `store_inventory`, `store_purchases` e `inventory_uses`, con `CHECK >= 0` en saldos y cantidades y una billetera en cero para las cuentas existentes. Se registraron 11 rutas nuevas y se conectaron las recompensas a `PATCH /tasks/{id}/complete` y `POST /study-sessions`. Al cierre: 137 pruebas en verde (92 unitarias y 45 de integración con PostgreSQL 17 en Docker), `ruff check`, `ruff format --check` y `alembic check` limpios; `diff_openapi.py` informa 50 de 72 operaciones implementadas y 0 `operationId` distintos (las 22 restantes son de las fases 6 y 7).
- **Corrección manual:** el usuario revisa y ejecuta la parada de Git (commit, push y PR a `develop`) y confirma los valores provisionales con el equipo antes de la demo. El agente no ejecutó commits, push, merges ni Pull Requests. No se cambió el contrato ni la app Android.
- **Errores detectados:**
  1. **El repositorio de logros tapaba el método `achievements`.** `RewardService` guardaba `AchievementRepository` en `self.achievements` y a la vez definía `def achievements(...)`. La segunda asignación ganaba y `GET /progress/achievements` terminaba en `TypeError: 'AchievementRepository' object is not callable` (500). Lo detectó la prueba de integración del catálogo. Se renombró el atributo a `self.achievement_repo`.
  2. **Faltaba un import en el fixture del catálogo.** La fixture `catalogo` usaba `get_session_factory()` sin importarlo desde `app.core.database`. Se corrigió antes de ejecutar las pruebas; el fixture ahora siembra logros y artículos en la base de pruebas.
  3. **Reglas de formato y estilo.** `ruff check` señaló una línea de más de 100 caracteres en `Index(...)` y la sugerencia `RUF007` de usar `itertools.pairwise` en el cálculo de la racha; `ruff format` reacomodó seis archivos nuevos. Se aplicaron los cambios y se repitió la suite completa.
  4. **Sustituciones de texto con acentos desde PowerShell.** Un reemplazo masivo con `Get-Content -Raw`/`Set-Content` no encontró las líneas con acentos de las casillas F5-01, F5-02 y F5-11, y dejó el archivo con una codificación distinta a la esperada. Se verificó que el archivo siguiera siendo UTF-8 válido y las tres casillas se corrigieron con la herramienta de edición del agente.
  5. **Conteo de pruebas desactualizado en la bitácora del plan.** La primera nota escribió 134 pruebas (92 + 42) sin contarlas; al ejecutar `pytest --collect-only` eran 137 (92 + 45). Se corrigió la nota.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de la Fase 5.

### Notas adicionales

- **Decisión de economía provisional:** tarea 20 XP + 10 gemas una sola vez (`tasks.rewarded_at`); sesión 2 XP + 1 gema por minuto neto con mínimo de 5 minutos; topes diarios de 600 XP y 300 gemas; nivel `1 + xp // 100`; meta semanal = `daily_goal_minutes × 7`. Todo se ajusta en `app/modules/gamification/rewards.py` y está documentado en `backend/README.md`.
- **Racha:** se calcula con los días locales de `users.time_zone` que tienen al menos una sesión vigente. Si la última actividad fue ayer, la racha sigue viva hasta terminar el día; si fue antes de ayer, vale 0. `streaks` guarda una foto reconstruible desde las sesiones.
- **Concurrencia:** `POST /store/purchases` bloquea la fila de la billetera con `SELECT ... FOR UPDATE`, valida el saldo y escribe saldo, movimiento, compra e inventario en una sola transacción. Dos compras simultáneas con saldo para una unidad dan una `200` y una `422`, sin saldo negativo; está cubierto por una prueba con dos hilos.
- **Idempotencia:** compras y usos guardan la respuesta por `Idempotency-Key` en la misma transacción. Repetir la llave devuelve la misma compra o uso; otro cuerpo con la misma llave responde `409 CONFLICT` (`IDEMPOTENCY_KEY_REUSED`).
- **Logros de la Fase 6:** `first_material`, `first_lesson`, `quiz_pass` y `quiz_perfect` se devuelven bloqueados con avance 0 hasta que existan materiales, lecciones y cuestionarios. `GET /progress` incluye `completedLessons: 0`, acordado con el equipo el 2026-11-25.
- **Semilla:** el usuario demo recibe 500 XP y 250 gemas de bienvenida solo la primera vez; después se conserva el saldo real. No se versionan secretos ni contraseñas.
- **Sin cambios en la app Android ni en el contrato:** `api/openapi.yaml` sigue en v1.4.0. Las 22 operaciones restantes son de materiales, IA, notificaciones y ajustes de usuario de las fases 6 y 7.
