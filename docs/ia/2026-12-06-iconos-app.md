# Bitácora de uso de IA

## 2026-12-06 — Icono de la app e icono de notificaciones

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash (agente de código).
- **Instrucción (resumen):** reemplazar el logotipo de la app y el icono que aparece en las notificaciones usando dos imágenes JPEG proporcionadas por el usuario.
- **Resultado:**
  1. Se generó el icono adaptativo (`mipmap-anydpi/ic_launcher.xml` y `ic_launcher_round.xml`) con fondo amarillo Lumi (`#F5C905`), capa frontal desde la imagen de Lumi saludando y capa monocromática para los iconos temáticos.
  2. Se reemplazaron los `ic_launcher.webp` y `ic_launcher_round.webp` de las cinco densidades y se eliminaron los vectores de plantilla de Android Studio.
  3. El icono de notificaciones pasó de un vector de campana a un PNG blanco con transparencia por densidad (`drawable-*/ic_notification.png`), derivado de la cara de Lumi.
  4. `assembleDebug`, `lintDebug` y `testDebugUnitTest` terminan correctamente.
- **Corrección manual:** el usuario debe reinstalar la app (o borrar la caché del launcher) para ver el icono nuevo en el emulador o teléfono. El agente no ejecuta commit, push, merge ni PR.
- **Errores detectados:** la primera silueta de cuerpo completo se veía como una mancha a 24 dp; se corrigió recortando solo la cabeza y eliminando los componentes sueltos (la mano) con un filtro de componentes conectados. Además, el umbral inicial de luminancia dejaba un degradado gris en la capa monocromática; se ajustó para que sea una silueta blanca sólida con ojos y boca perforados.
- **Segunda imagen:** la imagen de Lumi gritando no se usó como icono de notificación porque a 24 dp se lee como una mancha; queda disponible para una pantalla de inicio o para cambiar el icono principal si el equipo lo prefiere.
- **Iteración posterior:** los iconos se rehicieron con `App.png` y se añadió el icono grande de la notificación; ver `2026-12-06-ajuste-iconos-avatares.md`.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de Fase 9.
