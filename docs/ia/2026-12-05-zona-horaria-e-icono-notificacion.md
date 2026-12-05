# Bitácora de uso de IA

Registro exigido por la rúbrica y por la sección 10 del plan. Cada entrada documenta fecha, herramienta, instrucción, resultado, corrección manual, errores detectados y revisor. Esta carpeta es la excepción versionada de `.gitignore`.

## 2026-12-05 — Zona horaria del recordatorio e icono de la notificación

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash Free (agente de código).
- **Instrucción (resumen):** tras confirmar que el perfil estaba en `UTC`, hacer que la zona horaria se tome del dispositivo y cambiar el icono por defecto de Android que mostraban las notificaciones.
- **Resultado:**
  1. **Zona horaria.** `UserRepository.syncTimeZone(timeZone)` consulta el perfil con ETag y, si el `timeZone` no coincide con el del dispositivo, envía `PUT /users/me` con `If-Match` y solo `timeZone` (`name` queda nulo y el backend no lo modifica). `LumiApp` lo ejecuta al recibir `SessionState.Authenticated`, junto al registro del dispositivo FCM, así que cubre login, registro, Google y restauración de sesión.
  2. **Texto del perfil.** Editar perfil ahora explica que el correo no se puede cambiar y que la zona horaria se toma del dispositivo.
  3. **Icono.** Se añadieron `com.google.firebase.messaging.default_notification_icon` (`@drawable/ic_notification`) y `default_notification_color` (`@color/lumi_notification`, amarillo de marca) al `AndroidManifest.xml`. El builder de primer plano también aplica el color.
  4. **Pruebas.** `UserRepositoryTimeZoneTest` cubre zona distinta, zona igual, falta de ETag/versión, error del servidor y falta de red. La suite completa queda en 63 pruebas unitarias sin fallos; `lintDebug` y `assembleDebug` pasan.
- **Corrección manual:** el usuario revisa y ejecuta el commit y el push; el agente no ejecutó commits, push, merges ni Pull Requests. Queda probar en el dispositivo que, tras instalar esta versión, el campo Zona horaria del perfil deja de estar en `UTC` y que la notificación en segundo plano muestra el icono de Lumi.
- **Errores detectados:**
  1. **Limitarse a documentar el desfase.** La entrega anterior anotó que `reminderTime` se interpretaba en el `timeZone` del perfil y que las cuentas de Google nacían en `UTC`, pero no lo corrigió. La prueba real del cron lo expuso: `usersEvaluated=1`, `notificationsSent=0`, `failures=0`. Un límite documentado que impide que la función opere debe corregirse, no solo advertirse.
  2. **Icono configurado solo en primer plano.** El builder de `LumiMessagingService` usaba `ic_notification`, pero los mensajes con `notification` que llegan con la app en segundo plano los dibuja el sistema y usan el icono por defecto del manifest. Faltaba `default_notification_icon`.
  3. **Prueba unitaria con función suspend.** El primer test de `syncTimeZone` llamaba a una función `suspend` desde un método JUnit normal y no compilaba; se envolvió en `runTest`.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de la extensión sobre `feature/RaMaik`.
