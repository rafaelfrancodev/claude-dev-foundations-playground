"""Hook PreToolUse: bloqueia Edit/Write em config de produção.

Contrato de um hook "command" do Claude Code:
- recebe o evento como JSON no stdin (tool_name, tool_input, ...);
- exit 0 = segue; exit 2 = BLOQUEIA e o stderr volta para o agente;
- qualquer outro código (ex.: 1) = erro NÃO bloqueante: a ação acontece mesmo assim.

Em .claude/settings.json:
  "PreToolUse": [{"matcher": "Edit|Write", "hooks": [{"type": "command",
      "command": "python \\"${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_prod.py\\""}]}]
"""

import json
import sys

evento = json.load(sys.stdin)
caminho = evento.get("tool_input", {}).get("file_path", "").replace("\\", "/")

if "/deploy/config/prod/" in f"/{caminho}":
    print(f"Bloqueado: {caminho} é config de produção, fora do escopo do agente.", file=sys.stderr)
    sys.exit(2)

sys.exit(0)
