# Bitácora de uso de IA

## 2026-12-06 — Avatares de perfil y catálogo de la tienda

- **Herramienta:** OpenCode con el modelo DeepSeek V4.1 Flash (agente de código).
- **Instrucción (resumen):** implementar el sistema de avatares descrito en `reportes/DB/006_avatars.sql`: guardar el avatar elegido en `users`, vender nueve avatares a 5 gemas, regalar `avatar_regalo` al completar el primer logro y dejar preparadas las rutas de las imágenes que aportará Laura.
- **Resultado:**
  1. `users.avatar_id` se agrega con la migración `c8e4a6b2d9f1_avatares_perfil.py`, que también siembra los 11 avatares con `ON CONFLICT (code) DO NOTHING`. No se ejecuta el SQL de `reportes/DB/` a mano.
  2. `avatar_default` queda disponible para toda cuenta y `avatar_primeros_pasos` se entrega al desbloquear `first_task`. Los nueve restantes se compran a 5 gemas.
  3. `PUT /users/me` acepta `avatarId` con `If-Match` y rechaza avatares inexistentes (`422 INVALID_AVATAR`) o no comprados (`403 AVATAR_NOT_OWNED`).
  4. `StoreItem` e `InventoryItem` exponen `code`, de modo que la app reconoce el avatar sin depender del UUID y también ve los avatares gratuitos, que no aparecen en el catálogo de la tienda.
  5. El contrato sube a v1.7.0. La app lee `avatarId` del perfil, lo guarda con el repositorio de usuario y muestra el avatar del inventario en `ProfileScreen`.
  6. Se documentan códigos y nombres de archivo en `docs/avatares.md` y se actualizan README, pruebas y plan.
- **Corrección manual:** Laura debe colocar las imágenes en `app/src/main/res/drawable-nodpi/` con los nombres indicados. Mientras falten, la app usa emojis provisionales. El usuario debe desplegar y confirmar que la migración corre en Render. El agente no ejecuta commit, push, merge ni PR.
- **Errores detectados:** la primera versión del contrato colocó `code` en el esquema `User` por un reemplazo mal ubicado; se detectó al validar el YAML y se movió a `StoreItem`. Además, el `downgrade` de la migración intentaba borrar avatares con compras asociadas; se cambió para no eliminar artículos históricos.
- **Corrección posterior:** el inventario solo devolvía `itemId`, así que la app no podía reconocer `avatar_primeros_pasos` (no está en el catálogo activo). Se añadió `code` a `InventoryItem` y la app ahora arma los avatares disponibles directamente desde el inventario. Posteriormente el código pasó de `avatar_regalo` a `avatar_primeros_pasos`; ver `2026-12-06-ajuste-iconos-avatares.md`.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente de la parada de Git de Fase 9.
