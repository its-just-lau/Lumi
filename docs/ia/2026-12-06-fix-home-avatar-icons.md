# Bitácora de uso de IA

## 2026-12-06 — Avatar de Inicio e iconos con texto corrupto

- **Herramienta:** OpenCode con el modelo GPT-5.6 Luna.
- **Instrucción:** investigar por qué Inicio no mostraba el avatar y por qué
  Perfil/Tienda mostraban símbolos como `âšŸŽ`.
- **Resultado:** Inicio dejó de usar `AccountCircle` y ahora carga `avatarId`
  desde el perfil, con `avatar_default` como fallback, usando el mismo recorte
  de la hoja de avatares. Se restauraron los emojis dañados en Perfil y Tienda
  para que `LumiEmoji` vuelva a resolverlos hacia los iconos Lumi.
- **Corrección manual:** ninguna; hay que instalar el APK recompilado.
- **Error detectado:** varios literales Unicode se habían guardado como
  mojibake (`ðŸ...`) o caracteres `�`; `LumiEmoji` no podía reconocer esas
  cadenas y caía en `Text`.
- **Revisado por:** pendiente (Maik).
- **Commit o PR relacionado:** pendiente.
