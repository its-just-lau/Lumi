# Bitácora de uso de IA

## 2026-12-06 — Hora exacta, aviso de tareas y relojes de 12 horas

- **Herramienta:** OpenCode con el modelo GPT-5.6 Luna (agente de código).
- **Instrucción (resumen):** hacer que estudio y racha se envíen en la hora configurada, añadir una hora configurable para tareas pendientes y documentarlo en la Fase 8.
- **Resultado:**
  1. Las reglas de estudio, racha y tareas comparan exactamente la hora y el minuto local configurados. No se añade ninguna ventana de tolerancia; el scheduler externo se configura cada minuto.
  2. `NotificationSettings` incorpora `taskReminderTime`, con valor predeterminado `08:00`. El backend lo persiste mediante la migración `a6c8e2f1b4d7_fase8_hora_tareas.py`.
  3. El contrato sube a v1.6.0. La app muestra el tercer selector con el mismo formato de 12 horas y cualquier minuto.
  4. Se actualizan las reglas, pruebas, README, plan y textos en español e inglés.
  5. La idempotencia de entregas se ajusta a usuario + tipo + fecha + minuto configurado. Así una segunda ejecución del scheduler en el mismo minuto no duplica el aviso, pero cambiar de 08:00 a 09:00 permite enviar otra vez el mismo día sin activar deduplicación diaria.
- **Corrección manual:** el usuario debe ejecutar la migración durante el despliegue y probar cada aviso con una hora próxima. El agente no ejecuta commit, push, merge ni PR.
- **Errores detectados:** la regla anterior usaba `now >= hora`, por lo que un cron retrasado podía enviar el aviso varias horas después; además, las tareas dependían de una hora global `REMINDER_QUIET_FROM_HOUR` en lugar de una preferencia por usuario.
- **Corrección posterior:** se eliminó la ventana de cinco minutos y la restricción de minutos múltiplos de cinco; ahora solo coincide el minuto exacto y el scheduler externo se ejecuta cada minuto. También se restauró la línea divisoria entre el aviso de tareas y racha en peligro, y se unificaron en 12 horas los relojes de notificaciones, nueva tarea y eventos de calendario.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de Fase 8.
