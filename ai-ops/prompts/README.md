# Biblioteca de Agentes Especializados

Prompts operativos del Engineering OS. Un archivo por rol:

| Archivo (previsto) | Rol | Herramienta asignada |
|---|---|---|
| `CTO.md` | Gobernanza, priorización, ADRs | Gemini / Claude |
| `ARCHITECT.md` | Diseño de datos, SQL complejo | Gemini |
| `SECURITY.md` | Auditoría de secretos y dependencias | Claude Code |
| `DEVOPS.md` | Git, terminal, despliegues | Claude Code |
| `CODE_EXECUTOR.md` | Refactors, testing, scripts | Claude Code |

Regla: los agentes ejecutores trabajan SIEMPRE contra el remoto oficial
(github.com/davidjok/Datagile) y validan con `ai-ops/checklists/VALIDATION.md`.
