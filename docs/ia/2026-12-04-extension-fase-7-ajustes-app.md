# Bitácora de uso de IA

Registro exigido por la rúbrica y por la sección 10 del plan. Cada entrada documenta fecha, herramienta, instrucción, resultado, corrección manual, errores detectados y revisor. Esta carpeta es la excepción versionada de `.gitignore`.

## 2026-12-04 — Extensión de la Fase 7: ajustes de notificaciones desde la app

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash Free (agente de código).
- **Instrucción (resumen):** conectar Perfil > Configuración > Notificaciones con el backend, permitir ajustar la hora del recordatorio de estudio y pedir el permiso de notificaciones en Android; sin aviso de vencimiento a la hora exacta. Documentar la extensión en el plan y actualizar la documentación.
- **Resultado:**
  1. **Diagnóstico.** La pantalla guardaba tres booleanos en `SharedPreferences` y nunca llamaba al backend, así que los interruptores no afectaban a los push del cron. El backend ya soportaba `reminderTime` en `PUT /users/me/notification-settings`, por lo que no hizo falta tocar el contrato ni la base de datos.
  2. **Red.** Se añadieron `GET` y `PUT /users/me/notification-settings` a `core/network/NotificationService.kt` y el modelo `NotificationSettings` con `studyReminder`, `taskDue`, `streakAtRisk` y `reminderTime` (`HH:mm`).
  3. **Datos.** `NotificationRepository` envuelve el servicio en `Result` y se registró en `AppContainer`.
  4. **Estado.** `NotificationsViewModel` carga los ajustes, guarda de forma optimista, serializa los guardados con un `Mutex` y revierte al último estado confirmado cuando falla, mostrando `toUserMessage()`.
  5. **UI.** La pantalla usa `SettingsScaffold`, muestra un indicador de carga, un botón de reintento si la carga falla, los tres interruptores conectados al servidor y una fila de hora con `TimePickerDialog` en formato de 24 h. Se añadió el aviso de que el envío llega en la siguiente hora en punto.
  6. **Permiso.** `PedirPermisoNotificaciones` ahora solicita `POST_NOTIFICATIONS` una sola vez por instalación (Android 13+). Si el usuario lo niega, la pantalla ofrece «Permitir notificaciones» o «Abrir ajustes del sistema».
  7. **Pruebas.** `NotificationsViewModelTest` cubre carga, hora por defecto, cambio de hora, apagado de interruptor, reversión por fallo, fallo de carga y limpieza de mensajes. La tarea `testDebugUnitTest` pasa.
- **Corrección manual:** el usuario revisa y ejecuta el commit, el push y la parada de Git; el agente no ejecutó commits, push, merges ni Pull Requests. Falta probar en un dispositivo real contra el backend desplegado y confirmar que la hora guardada coincide con el `timeZone` del perfil.
- **Errores detectados:**
  1. **Suposición sobre la versión de Android.** La primera lectura del requerimiento asumió que `POST_NOTIFICATIONS` existía desde Android 12. El permiso es de Android 13 (API 33); en Android 12 y anteriores se concede al instalar. Se corrigió el texto de la pantalla y del plan.
  2. **Alcance subestimado.** Se planteó inicialmente como «agregar un selector de hora», pero el trabajo real era conectar toda la pantalla al backend: sin eso, la hora elegida no tendría ningún efecto porque el cron corre en el servidor.
  3. **API de ciclo de vida innecesaria.** El primer diseño usaba `LocalLifecycleOwner` para refrescar el permiso al volver de los ajustes; esa API está deprecada en Compose reciente y el proyecto no la usa. Se reemplazó por el callback de `StartActivityForResult`, que no requiere dependencias nuevas.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de la extensión sobre `feature/RaMaik`.
