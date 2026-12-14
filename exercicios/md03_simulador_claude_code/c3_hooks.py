"""(3) Hooks: o simulador roda os scripts de verdade (subprocess) em volta da ação.

    PreToolUse  -> exit 2 bloqueia: a ação NÃO roda, o stderr volta para o agente
    ação        -> a tool de fato (aqui, escrever um arquivo)
    PostToolUse -> roda depois: só registra; não desfaz nada

Rode:  uv run python -m exercicios.md03_simulador_claude_code.c3_hooks
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

PASTA_HOOKS = Path(__file__).parent / "hooks"
PRE = [sys.executable, str(PASTA_HOOKS / "guard_prod.py")]
POST = [sys.executable, str(PASTA_HOOKS / "audit_log.py")]

# Como ficaria no .claude/settings.json do projeto (scripts via ${CLAUDE_PROJECT_DIR}).
SETTINGS_HOOKS = {
    "hooks": {
        "PreToolUse": [{"matcher": "Edit|Write", "hooks": [{
            "type": "command",
            "command": 'python "${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_prod.py"'}]}],
        "PostToolUse": [{"matcher": "*", "hooks": [{
            "type": "command",
            "command": 'python "${CLAUDE_PROJECT_DIR}/.claude/hooks/audit_log.py"'}]}],
    }
}


@dataclass
class Resultado:
    executou: bool
    bloqueado_por: str | None = None
    mensagem_ao_agente: str = ""


def rodar_hook(cmd: list[str], evento: dict, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, input=json.dumps(evento), capture_output=True, text=True,
                          env=env, timeout=30)


def executar_tool(tool_name: str, tool_input: dict, acao: Callable[[], object], *,
                  pre: list[str] | None = PRE, post: list[str] | None = POST,
                  env: dict | None = None) -> Resultado:
    evento = {"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input}
    if pre:
        r = rodar_hook(pre, evento, env)
        if r.returncode == 2:  # SÓ o 2 bloqueia
            return Resultado(False, "PreToolUse", r.stderr.strip())
        # 0 segue; outro código = erro não bloqueante (o usuário vê o stderr, a ação continua)
    resposta = acao()
    if post:
        evento = {**evento, "hook_event_name": "PostToolUse", "tool_response": str(resposta)}
        r = rodar_hook(post, evento, env)
        if r.returncode == 2:
            # Tarde demais: a ação já aconteceu. O stderr só vira feedback para o agente.
            return Resultado(True, None, r.stderr.strip())
    return Resultado(True)


def escrever(caminho: Path, conteudo: str) -> Callable[[], str]:
    def acao():
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(conteudo, encoding="utf-8")
        return f"escrito {caminho}"
    return acao


if __name__ == "__main__":
    import os
    import tempfile

    raiz = Path(tempfile.mkdtemp())
    env = {**os.environ, "AUDIT_LOG": str(raiz / "audit.log")}
    for rel in ("src/app.py", "deploy/config/prod/db.yaml"):
        alvo = raiz / rel
        r = executar_tool("Edit", {"file_path": rel}, escrever(alvo, "x"), env=env)
        print(f"{rel:<28} executou={r.executou!s:<5} existe={alvo.exists()!s:<5} {r.mensagem_ao_agente}")
    print("\naudit.log (só o que passou):\n" + (raiz / "audit.log").read_text(encoding="utf-8"))
