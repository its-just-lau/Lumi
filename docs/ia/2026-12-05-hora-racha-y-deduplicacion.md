# Bitácora de uso de IA

## 2026-12-05 — Hora del aviso de racha y deduplicación configurable

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash Free (agente de código).
- **Instrucción (resumen):** hacer configurable por usuario la hora del aviso de `streak_at_risk`, igual que la del recordatorio de estudio, y añadir una variable booleana que permita desactivar la deduplicación diaria para probar el cron. Si la variable no existía, crearla con valor `false`.
- **Resultado:**
  1. **Contrato v1.5.0.** `NotificationSettings` incorpora `streakReminderTime` (`HH:mm`, opcional) junto a `reminderTime`. Es una adición compatible: los clientes que no lo envían conservan la hora guardada.
  2. **Base de datos.** Migración `f4a7c1e9b2d6` que añade `notification_settings.streak_reminder_time` (`TIME`, no nula, `18:00` por defecto). La entidad, el repositorio y los esquemas de entrada/salida se actualizaron.
  3. **Reglas del cron.** `should_send_streak_warning` recibe `streak_time` en lugar de un entero de hora; `run_reminders` usa la hora guardada por el usuario y cae en `18:00` si no hay ajustes. Se retiró `REMINDER_STREAK_FROM_HOUR`, que era global y provisional.
  4. **Deduplicación configurable.** Nueva variable `REMINDER_DEDUPLICATION_ENABLED` (por defecto `false`). Con `false` el cron reenvía en cada ejecución y registra una sola fila por tipo y día para no violar la clave única; con `true` mantiene el comportamiento anterior de un aviso por tipo y día local.
  5. **App Android.** El modelo `NotificationSettings` incluye `streakReminderTime`; el ViewModel carga, guarda, revierte y expone la hora de racha; la pantalla muestra una segunda fila de hora con `TimePickerDialog`. Textos nuevos en español e inglés.
  6. **Pruebas.** Reglas unitarias con hora personalizada, ajustes con `streakReminderTime`, integración de la hora de racha, reenvío con la deduplicación desactivada y pruebas del ViewModel. Resultado: 173 pruebas backend (unitarias e integración) y 64 Android, sin fallos; `ruff`, `lintDebug` y `assembleDebug` pasan.
- **Corrección manual:** el usuario revisa y ejecuta el commit y el push; el agente no ejecutó commits, push, merges ni Pull Requests. Falta activar `REMINDER_DEDUPLICATION_ENABLED=true` en Render antes de la entrega final y probar en el dispositivo que la hora de racha se conserva.
- **Errores detectados:**
  1. **Pruebas de integración frágiles cerca de medianoche.** El helper `_crear_sesion` usaba `now - 1 hora`; al ejecutar la suite a las 00:33 locales la sesión caía en el día anterior y dos pruebas fallaron. Se ancló la sesión a las 00:05 del día local.
  2. **Conteo global en una prueba nueva.** La prueba de deduplicación desactivada comparaba `notificationsSent == 1`, pero la base compartida conservaba dispositivos de pruebas anteriores y el cron envió a más de un usuario. Se cambió a contar los avisos del token de la prueba.
  3. **Línea demasiado larga.** La descripción del `GET` de ajustes superaba 100 caracteres y `ruff` la rechazó; se partió en dos cadenas.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de la extensión sobre `feature/RaMaik`.
