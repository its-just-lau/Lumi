# Bitácora de uso de IA

Registro exigido por la rúbrica y por la sección 10 del plan. Cada entrada documenta fecha, herramienta, instrucción, resultado, corrección manual, errores detectados y revisor. Esta carpeta es la excepción versionada de `.gitignore`.

## 2026-12-03 — Fase 7: dispositivos, ajustes y recordatorios push

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash Free (agente de código).
- **Instrucción (resumen):** ejecutar la Fase 7 opcional del plan tras la autorización del usuario: registrar y dar de baja dispositivos FCM, guardar los ajustes de notificación, integrar `firebase-admin`, crear el endpoint interno de recordatorios protegido con token, el workflow horario de GitHub Actions, las reglas de envío (estudio, tareas por vencer y racha en peligro), la migración y las pruebas. Sin tocar la app Android ni `api/openapi.yaml` (v1.4.0). Los horarios de silencio son provisionales.
- **Resultado:** se añadieron `modules/notifications` (entidades, repositorios, reglas, servicios y rutas) y `integrations/fcm.py`; la migración `e7a3c9b1d5f2` crea `devices`, `notification_settings` y `notification_deliveries`. Las 4 operaciones que faltaban del contrato quedaron implementadas: `registerDevice`, `unregisterDevice`, `getNotificationSettings` y `updateNotificationSettings`; `diff_openapi.py` informa 72 de 72 operaciones, 0 sobrantes y 0 `operationId` distintos. El endpoint interno `POST /internal/jobs/reminders` queda fuera de Swagger y se protege con `X-Cron-Token`. Se agregó `.github/workflows/reminders-cron.yml`. Al cierre: 105 pruebas unitarias y 66 de integración con PostgreSQL 17 en Docker (171 en total), `ruff check`, `ruff format --check` y `alembic check` limpios.
- **Corrección manual:** el usuario revisa y ejecuta la parada de Git (commit, push y PR a `develop`). El agente no ejecutó commits, push, merges ni Pull Requests. El usuario debe crear la cuenta de servicio de Firebase, montarla como Secret File en Render, definir `REMINDER_CRON_TOKEN` en Render y en los secretos de GitHub, y probar un envío real a un dispositivo. También debe confirmar con el equipo los horarios de silencio y los textos de los avisos.
- **Errores detectados:**
  1. **Acoplamiento innecesario con FCM.** La primera versión inyectaba el enviador push en todas las rutas de notificaciones; en producción, sin credenciales de Firebase, registrar un dispositivo o leer los ajustes habría respondido `503`. Se separó: solo el cron interno recibe el `PushSender` y las rutas del contrato funcionan sin Firebase.
  2. **Prueba de estudio mal planteada.** El caso "ya estudió hoy" y el caso "no estudió" usaban la misma cuenta, así que el segundo token tampoco recibía el aviso. La prueba se corrigió con dos cuentas distintas y ahora valida ambas ramas.
  3. **Fila duplicada en la tabla de variables.** El README arrastraba una fila mal formada de `GEMINI_API_KEY` en la Fase 6. Se eliminó al agregar las variables de la Fase 7.
  4. **Dependencia sin verificar.** `firebase-admin` estaba declarado en el plan pero no instalado en el entorno local. Se fijó en `requirements.txt` (`7.8.0`), se instaló y se comprobó que existen `messaging.UnregisteredError` y `SenderIdMismatchError`, usados para dar de baja tokens muertos.
  5. **Formato y longitud de línea.** `ruff check` y `ruff format --check` señalaron dos líneas largas en las entidades y paréntesis redundantes en la condición de racha; se corrigieron antes de ejecutar las pruebas.
  6. **Sin envío real a un teléfono.** No se pudo validar la entrega final porque requiere la cuenta de servicio de Firebase y un dispositivo con la app. Las pruebas usan un enviador simulado que cubre reglas, deduplicación, idioma y baja de tokens inválidos; el envío real queda pendiente para la demo.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de la Fase 7.

### Notas adicionales

- **Reparto:** PostgreSQL guarda dispositivos, ajustes y la bitácora diaria; Firebase solo transporta el aviso. El token FCM es único y se mueve de cuenta si el mismo teléfono inicia sesión con otro usuario.
- **Idempotencia diaria:** `notification_deliveries` tiene una clave única por usuario, tipo y fecha local; el cron puede correr cada hora sin repetir avisos.
- **Reglas provisionales:** estudio a partir de la hora elegida (20:00 por defecto) si no hay sesión hoy; tareas pendientes que vencen hoy desde las 8:00; racha activa sin actividad desde las 18:00. Se documentan en `backend/README.md` para que el equipo las confirme.
- **Contrato:** `api/openapi.yaml` sigue en v1.4.0 y no se modificó. El endpoint interno no aparece en Swagger ni en el contrato; es una tarea operativa.
- **Desarrollo sin Firebase:** sin `FCM_SERVICE_ACCOUNT_JSON_PATH` se usa `LoggingPushSender` y el flujo se puede ejercitar en local; en producción el cron responde `503` hasta montar la cuenta de servicio.
