# Bitácora de uso de IA

## 2026-12-05 — Fiabilidad del cron y registro FCM

- **Herramienta:** OpenCode con el modelo GPT-5.6 Luna (agente de código).
- **Instrucción (resumen):** analizar por qué no llegaba un recordatorio, revisar los logs de Render, corregir los fallos necesarios y añadir el trabajo a la Fase 8.
- **Resultado:**
  1. Los logs de Render demostraron que el servicio recibía `GET /api/v1/health`, pero el dato operativo relevante era `POST /api/v1/internal/jobs/reminders -> 200`. Se añadió salida explícita del HTTP y del JSON al workflow.
  2. Se confirmó que `AuthRepository` guardaba la sesión pero no registraba el token FCM. El registro dependía de que Firebase ejecutara `onNewToken()` después del login. La app ahora registra el token al observar una sesión autenticada, incluyendo sesiones restauradas, y deja el login intacto si Firebase falla.
  3. El backend registra el resumen del cron (`usersEvaluated`, `notificationsSent`, `failures`) sin imprimir tokens.
  4. `render.yaml` y la documentación pasan a declarar `main` como rama de despliegue y la deduplicación como activa.
  5. Se actualiza el plan local con F8-12 a F8-15: fiabilidad FCM, observabilidad, despliegue coherente y diagnóstico operativo.
  6. Tras comprobar que el segundo workflow devolvía `notificationsSent=0` después de un envío correcto, se confirma que la deduplicación activa bloqueaba el segundo aviso. `REMINDER_DEDUPLICATION_ENABLED` vuelve a `false` por defecto y el Blueprint de Render lo declara explícitamente para permitir reenvíos cada cinco minutos.
  7. Como GitHub Actions ejecutaba el `schedule` de forma intermitente, se prepara cron-job.org como scheduler principal gratuito, se elimina el `schedule` del workflow para evitar envíos duplicados y se conserva `workflow_dispatch` como respaldo manual. La configuración queda documentada en `docs/cron-externo.md`.
  8. cron-job.org rechazó la prueba por exceso de salida. Se añade `?compact=true` al endpoint: ejecuta el mismo trabajo, registra los contadores en Render y responde `204 No Content`; el JSON queda disponible sin ese parámetro para depuración.
  9. Como `/health` ya devolvía una respuesta pequeña pero cron-job.org también la rechazaba, se añade `/api/v1/health/ping`, oculto del contrato y con `204 No Content`, para el calentamiento opcional de Render.
- **Corrección manual:** el usuario debe revisar, probar y ejecutar commit, push y PR; el agente no ejecuta operaciones Git remotas. Debe lanzar el workflow manual y revisar el JSON, y comprobar en Render el `POST` correspondiente.
- **Errores detectados:**
  1. El análisis inicial identificó correctamente la ausencia del registro FCM tras login, pero no se había corregido todavía porque la primera implementación solo cubría la rotación del token.
  2. Los health checks de Render podían confundirse con ejecuciones del cron; se documentó que `GET /health` no envía recordatorios y que hay que buscar el `POST /internal/jobs/reminders`.
  3. La deduplicación se había dejado activa por defecto aunque el requisito operativo pasó a ser permitir varios avisos al día; se corrigieron el valor por defecto y la configuración del Blueprint.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de la Fase 8 sobre `feature/RaMaik`.
