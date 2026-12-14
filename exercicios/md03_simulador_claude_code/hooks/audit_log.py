"""Hook PostToolUse: só grava um audit log (uma linha JSON por tool call).

Roda DEPOIS de um tool call bem-sucedido: a ação já aconteceu, então ele não impede nada.
(Falhas disparam PostToolUseFailure na doc atual: um audit log completo cobre os dois.)

O arquivo do log vem de uma environment variable documentada, não de path absoluto.
"""

import json
import os
import sys

evento = json.load(sys.stdin)
destino = os.environ.get("AUDIT_LOG", "audit.log")
with open(destino, "a", encoding="utf-8") as f:
    f.write(json.dumps({"tool": evento.get("tool_name"), "input": evento.get("tool_input")},
                       ensure_ascii=False) + "\n")
sys.exit(0)
