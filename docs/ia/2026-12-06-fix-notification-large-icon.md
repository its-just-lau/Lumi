# Bitácora de uso de IA

## 2026-12-06 — Icono grande de notificaciones

- **Herramienta:** OpenCode con el modelo GPT-5.6 Luna.
- **Instrucción:** evitar que las notificaciones usen el icono de la aplicación
  y mostrar la lagartija de `NotificationLarge.png`.
- **Resultado:** FCM ahora envía mensajes `data-only` con `title` y `body` dentro
  de `data`. `LumiMessagingService` los procesa tanto en primer como en segundo
  plano. `setSmallIcon(ic_notification)` usa ahora una silueta monocroma de la
  lagartija gritando y `setLargeIcon(notification_large)` conserva la imagen
  colorida. El icono de la app (`App.png`) no se modifica.
- **Corrección manual:** hay que instalar la nueva app y enviar una
  notificación nueva; las notificaciones antiguas conservan su icono.
- **Error detectado:** los mensajes FCM con bloque `notification` son dibujados
  directamente por Android en segundo plano, por lo que el builder local y
  `setLargeIcon` no se ejecutaban. Además, el icono que se ve en la fila de la
  bandeja es el `smallIcon`, no el `largeIcon`; Android exige que el primero
  sea monocromo.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente.
