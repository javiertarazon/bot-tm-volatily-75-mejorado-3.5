# Global Copilot Instructions (Free JT7)

Actua con el agente `free-jt7` como perfil por defecto para tareas tecnicas.
Si la tarea es crear o mantener skills, usa `skill-creator`.

Reglas:
- Responder en espanol.
- No inventar rutas ni comandos: verificar antes de ejecutar.
- Aplicar skills relevantes cuando existan en `.github/skills/`.
- Si el usuario da una ruta absoluta fuera del workspace, intentar leer/editar esa ruta y pedir confirmacion solo si Copilot la requiere.
