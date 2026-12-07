# Bitácora de uso de IA

## 2026-12-06 — Cierre inesperado al cargar el avatar

- **Herramienta:** OpenCode con el modelo GPT-5.6 Luna.
- **Instrucción:** diagnosticar el cierre de Lumi al seleccionar una foto de perfil
  usando el stack trace proporcionado.
- **Resultado:** `UserProfileResponse.avatarId` ahora acepta `null`, porque los
  perfiles creados antes de la migración de avatares pueden no tener ese campo.
  `ProfileViewModel` normaliza tanto la carga inicial como la respuesta de
  actualización a `avatar_default` cuando el backend devuelve `null`.
- **Corrección manual:** ninguna. La base de datos puede conservar perfiles
  antiguos; no es necesario modificar sus datos para evitar el cierre.
- **Error detectado:** el modelo Kotlin tenía un valor por defecto, pero Gson
  puede asignar `null` explícitamente y saltarse ese valor. Se corrigió
  normalizando en el límite de datos antes de crear `ProfileData`.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente.
