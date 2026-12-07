# Avatares de perfil

## CÃ³digos y archivos

Las imÃ¡genes se empaquetan en la aplicaciÃ³n Android, en:

```text
app/src/main/res/drawable-nodpi/
```

La app resuelve cada avatar por el `code` del inventario, asÃ­ que el nombre del
archivo debe coincidir exactamente con el cÃ³digo (`avatar_*.png`). Los nueve
recortes de la hoja son PNG de 512x512 px; `avatar_default` y
`avatar_primeros_pasos` conservan el tamaÃ±o de las imÃ¡genes originales.

| CÃ³digo | Archivo | Origen |
|---|---|---|
| `avatar_default` | `avatar_default.png` | Imagen suelta |
| `avatar_primeros_pasos` | `avatar_primeros_pasos.png` | Imagen suelta |
| `avatar_fiesta` | `avatar_fiesta.png` | Hoja de perfiles, fila 1, columna 1 |
| `avatar_lentes_sol` | `avatar_lentes_sol.png` | Hoja de perfiles, fila 1, columna 2 |
| `avatar_audifonos` | `avatar_audifonos.png` | Hoja de perfiles, fila 1, columna 3 |
| `avatar_gorro` | `avatar_gorro.png` | Hoja de perfiles, fila 2, columna 1 |
| `avatar_detective` | `avatar_detective.png` | Hoja de perfiles, fila 2, columna 2 |
| `avatar_gorra` | `avatar_gorra.png` | Hoja de perfiles, fila 2, columna 3 |
| `avatar_mono` | `avatar_mono.png` | Hoja de perfiles, fila 3, columna 1 |
| `avatar_pirata` | `avatar_pirata.png` | Hoja de perfiles, fila 3, columna 2 |
| `avatar_lentes_redondos` | `avatar_lentes_redondos.png` | Hoja de perfiles, fila 3, columna 3 |

Los nueve avatares de tienda se recortan por cÃ³digo de la hoja
`app/src/main/res/drawable-nodpi/lumi_perfiles.png` (2048x2048 px) dividiÃ©ndola en una
cuadrÃ­cula de 3x3. La hoja se conserva como fuente en el APK y
la app dibuja la celda correspondiente directamente segÃºn el `code`. Si Laura
cambia la hoja, debe conservar el orden de las nueve celdas.

Las imÃ¡genes se muestran recortadas en cÃ­rculo en el perfil y como miniatura
redondeada en la tienda.

## Reglas

- `avatar_default` se asigna automÃ¡ticamente a toda cuenta nueva.
- Los nueve avatares de tienda aparecen en el catÃ¡logo a 5 gemas.
- `avatar_primeros_pasos` se entrega al desbloquear `first_task` (â€œPrimera
  tareaâ€, el primer paso del usuario en Lumi) y solo se puede usar cuando estÃ¡
  en el inventario.
- Cada logro que entregue un avatar debe tener su propio cÃ³digo; no se reutiliza
  el mismo avatar para varios logros. El mapa `AVATAR_POR_LOGRO` de
  `backend/app/modules/gamification/services.py` declara esa relaciÃ³n.
- `avatar_default` y `avatar_primeros_pasos` no se venden ni aparecen en el
  catÃ¡logo.
- Cualquier otro avatar solo se puede seleccionar si existe en el inventario.
- El perfil envÃ­a `avatarId` con `If-Match`.
- La app reconoce los avatares por el `code` del inventario, no por su UUID.

La migraciÃ³n `c8e4a6b2d9f1_avatares_perfil.py` agrega la columna y siembra el
catÃ¡logo; `d1f5b8c4e2a7_avatar_primeros_pasos.py` renombra el avatar de regalo
en las bases donde ya se habÃ­a aplicado la migraciÃ³n anterior. Render las aplica
automÃ¡ticamente durante el build.

