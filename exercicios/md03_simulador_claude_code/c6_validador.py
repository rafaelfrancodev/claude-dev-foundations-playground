"""(6) Validador de portabilidade: o que "instalou" mas não "roda" na máquina dos outros.

Reprova:
- path absoluto (/Users/..., /home/..., C:\\...) -> só existe na máquina do autor;
- segredo escrito no arquivo (sk-ant-..., ghp_..., Bearer literal, AKIA...) -> vai para o git;
- script referenciado sem ${CLAUDE_PLUGIN_ROOT} (dentro do plugin) ou ${CLAUDE_PROJECT_DIR} (do projeto).

Rode:  uv run python -m exercicios.md03_simulador_claude_code.c6_validador
"""

from __future__ import annotations

import re
from pathlib import Path

PATH_ABSOLUTO = re.compile(r"(?<![\w$}])(/Users/|/home/|/root/|[A-Za-z]:[\\/])[^\s\"']*")
SEGREDOS = {
    "chave Anthropic": re.compile(r"sk-ant-[\w-]{8,}"),
    "token GitHub": re.compile(r"gh[pousr]_\w{16,}"),
    "chave AWS": re.compile(r"AKIA[0-9A-Z]{16}"),
    "Bearer literal": re.compile(r"Bearer\s+(?!\$\{)[\w.\-]{8,}"),
    "atribuição de segredo": re.compile(
        r"""["']?\w*(token|secret|api_?key|password)\w*["']?\s*[:=]\s*["'](?!\$\{)[^"'\s]{6,}["']""", re.I),
}
# Um script referenciado: algo terminando em .sh/.py/.js/.ps1 que parece caminho.
SCRIPT = re.compile(r"[\w${}./\\-]*[/\\][\w.-]+\.(?:sh|py|js|ps1)\b")
VARIAVEIS_OK = ("${CLAUDE_PLUGIN_ROOT}", "${CLAUDE_PROJECT_DIR}")


def validar(texto: str) -> list[str]:
    problemas = [f"path absoluto: {m.group(0)}" for m in PATH_ABSOLUTO.finditer(texto)]
    problemas += [f"segredo hardcoded ({nome})" for nome, rx in SEGREDOS.items() if rx.search(texto)]
    for m in SCRIPT.finditer(texto):
        script = m.group(0)
        if not script.startswith(VARIAVEIS_OK) and not PATH_ABSOLUTO.match(script):
            problemas.append(f"script sem ${{CLAUDE_PLUGIN_ROOT}}/${{CLAUDE_PROJECT_DIR}}: {script}")
    return problemas


def validar_pasta(raiz: Path) -> dict[str, list[str]]:
    arquivos = [p for p in raiz.rglob("*") if p.is_file() and p.suffix in (".md", ".json")]
    return {p.relative_to(raiz).as_posix(): validar(p.read_text(encoding="utf-8")) for p in arquivos}


# Os três bugs da tarefa cumulativa do módulo, em miniatura.
RUINS = {
    "SKILL.md com path da autora": "1. Run: /Users/priya/scripts/validate-migration.sh",
    "SKILL.md com path relativo": "1. Run: ./scripts/validate-migration.sh",
    ".mcp.json com credencial": '{"headers": {"Authorization": "Bearer wh_live_9f8e7d6c5b4a"}}',
    "settings com api_key": '{"env": {"ANTHROPIC_API_KEY": "sk-ant-api03-abcdefgh"}}',
}


if __name__ == "__main__":
    for nome, texto in RUINS.items():
        print(f"{nome:<30} {validar(texto)}")
    print("\nexemplos/ deste exercício:")
    for arquivo, problemas in validar_pasta(Path(__file__).parent / "exemplos").items():
        print(f"  {arquivo:<45} {'ok' if not problemas else problemas}")
