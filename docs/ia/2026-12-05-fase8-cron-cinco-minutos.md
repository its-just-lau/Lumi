# Bitácora de uso de IA

## 2026-12-05 — Fase 8: cron cada 5 minutos y selector de hora unificado

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash Free (agente de código).
- **Instrucción (resumen):** bajar el cron de recordatorios a cada 5 minutos aceptando el retraso de GitHub Actions; limitar la hora de los avisos a intervalos de 5 minutos para que no se pueda elegir, por ejemplo, las 14:27; usar formato de 12 horas en los dos relojes (estudio y racha); añadir el trabajo a la Fase 8 e iniciarla.
- **Resultado:**
  1. **Workflow.** `.github/workflows/reminders-cron.yml` pasa a `cron: "*/5 * * * *"`, el mínimo que admite `schedule` en GitHub. Se añade un grupo de concurrencia para no solapar pasadas y el `timeout` sube a 10 minutos; los comentarios documentan que los runners pueden retrasar la ejecución y que GitHub pausa los `schedule` tras 60 días sin actividad.
  2. **Deduplicación.** `REMINDER_DEDUPLICATION_ENABLED` pasa a `true` por defecto en `backend/app/core/config.py` y en `.env.example`. Con una pasada cada 5 minutos, dejarlo en `false` enviaría un push cada 5 minutos.
  3. **Reenvío al cambiar la hora.** `DeliveryRepository.forget_day` borra el registro de envío del día para los tipos cuya hora cambió; `NotificationService.update_settings` lo llama usando la fecha local del perfil. Así, con la deduplicación activa, el aviso vuelve a salir a la hora nueva el mismo día.
  4. **Selector de hora.** Nuevo `app/src/main/java/com/lumi/app/core/components/LumiTimePicker.kt` con `LumiTimePickerDialog`: tres `NumberPicker` (hora 1-12, minutos en múltiplos de 5 y a. m./p. m.). `NotificationsScreen` lo usa para el recordatorio de estudio y para el aviso de racha, y muestra las horas con `FORMATO_HORA_VISIBLE` (`h:mm a`). El contrato no cambia: se sigue enviando `HH:mm`.
  5. **Textos.** `el_aviso_llega_en_la_siguiente` ahora habla de 5 minutos; se añaden `antes_del_mediodia`, `despues_del_mediodia` y `confirmar_hora` en español e inglés.
  6. **Pruebas y documentación.** Prueba de integración del reenvío al cambiar la hora (con deduplicación activa y sin reabrir el aviso si la hora no cambia) y pruebas de las conversiones 12/24 h y del redondeo a 5 minutos. Se actualizan `backend/README.md`, `.env.example` y `PLAN_EJECUTOR_LUMI.md` (F8-09 a F8-11).
- **Corrección manual:** el usuario revisa y ejecuta el commit y el push; el agente no ejecutó commits, push, merges ni Pull Requests. En Render hay que poner `REMINDER_DEDUPLICATION_ENABLED=true` (valor que ya trae el código) para que el cron de cada 5 minutos no repita el aviso.
- **Errores detectados:**
  1. **Valor por defecto peligroso.** La primera propuesta mantenía la deduplicación en `false` «para probar», sin considerar que el cron pasaba a correr cada 5 minutos: habría enviado un push cada 5 minutos. Se corrigió el valor por defecto a `true` antes de dar el trabajo por terminado.
  2. **Anclaje ambiguo en una edición.** La primera edición del enum de la pantalla coincidía con el final de dos composables y falló; se repitió con más contexto.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de la Fase 8 sobre `feature/RaMaik`.
