# Bitácora de uso de IA

## 2026-12-06 — Ajuste de iconos y avatares con las imágenes definitivas

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash (agente de código).
- **Instrucción (resumen):** rehacer el icono de la app desde `App.png`, añadir
  el icono grande de la notificación desde `NotificationLarge.png`, renombrar
  `avatar_regalo` a `avatar_primeros_pasos` y generar los nueve avatares de
  tienda recortando la hoja `Lumi_perfiles.png`, sin reutilizar un avatar para
  varios logros.
- **Resultado:**
  1. El icono adaptativo se regeneró a partir de la fuente
     `app/src/main/IMGS/App.png` (se mantiene fuera de `res`, porque Android no
     admite subdirectorios arbitrarios dentro de `res`):
     el personaje se recorta del fondo amarillo con una clave de color suave, se
     coloca centrado sobre la zona segura de 108 dp y el fondo adaptativo usa el
     mismo amarillo (`#F6CA05`). Los `ic_launcher.webp` e `ic_launcher_round.webp`
     de las cinco densidades ahora salen de `App.png`, igual que la capa
     monocromática.
  2. La notificación conserva el `ic_notification.png` monocromo aprobado y
     añade `setLargeIcon` con `drawable-nodpi/notification_large.png`, derivado
     de `NotificationLarge.png`.
  3. El avatar de regalo pasa a `avatar_primeros_pasos` en la migración, el
     servicio de logros, la app, las pruebas y la documentación. El mapa
     `AVATAR_POR_LOGRO` deja explícito que cada logro puede entregar un avatar
     distinto.
  4. Los nueve avatares de tienda se recortaron de `Lumi_perfiles.png` en una
     cuadrícula 3x3 (fila 1: fiesta, lentes de sol, audífonos; fila 2: gorro,
     detective, gorra; fila 3: moño, pirata, lentes redondos) y se guardaron como
     PNG de 512x512 en `drawable-nodpi`. La hoja queda en
     `drawable-nodpi/lumi_perfiles.png` porque la app recorta sus celdas por
     código; por tanto sí forma parte del APK.
  5. El perfil recorta los avatares en círculo y la tienda muestra la imagen real
     del avatar en lugar del emoji provisional.
  6. La migración `d1f5b8c4e2a7_avatar_primeros_pasos.py` renombra el código en
     las bases donde ya se aplicó la migración anterior, conservando el UUID y,
     por tanto, el inventario y las compras.
- **Corrección manual:** el usuario debe reinstalar la app para ver el icono
  nuevo (o borrar la caché del lanzador). Render aplicará las dos migraciones en
  el próximo deploy. El agente no ejecuta commit, push, merge ni PR.
- **Errores detectados:**
  1. Al preparar la capa frontal se probó primero una escala del 72 %, que dejaba
     el pulgar fuera de la máscara circular del lanzador; se ajustó al 64 % y se
     verificó recortando la zona segura de 108 dp antes de generar los assets.
  2. Una edición intermedia de `LumiMessagingService` sustituyó el constructor de
     la notificación por un `println("")`; se detectó al releer el archivo y se
     restauró el bloque completo antes de compilar.
  3. El código de regalo ya podía existir en bases con la migración anterior; por
     eso no basta con editar la semilla y se añadió una migración de renombrado.
- **Corrección posterior:** el backend cambió los avisos FCM a data-only para
  que `LumiMessagingService` también los dibuje cuando la app está en segundo
  plano y pueda aplicar siempre `setLargeIcon` con la lagartija de
  `NotificationLarge.png`.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de Fase 9.
