"""(4) Contexto durável: CLAUDE.md, rules file, skill e subagent. Exemplos + validação + decisão.

Os exemplos ficam em exemplos/ com nomes que o Claude Code DESTE repo não carrega sozinho:
  exemplos/CLAUDE_exemplo.md          -> num projeto real: CLAUDE.md
  exemplos/_claude/rules/sql.md       -> .claude/rules/sql.md
  exemplos/_claude/skills/<n>/SKILL.md -> .claude/skills/<n>/SKILL.md
  exemplos/_claude/agents/<n>.md      -> .claude/agents/<n>.md

Rode:  uv run python -m exercicios.md03_simulador_claude_code.c4_contexto_duravel
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

EXEMPLOS = Path(__file__).parent / "exemplos"
LIMITE_CLAUDE_MD = 200  # linhas: cada linha a mais dilui as outras


def frontmatter(texto: str) -> dict:
    """Parser mínimo de frontmatter YAML: `chave: valor` e listas `- item` (o suficiente aqui)."""
    m = re.match(r"^---\n(.*?)\n---\n", texto, re.S)
    if not m:
        return {}
    dados: dict = {}
    chave = None
    for linha in m.group(1).splitlines():
        if item := re.match(r"\s+-\s+(.*)", linha):
            dados[chave].append(item.group(1).strip().strip('"'))
        elif par := re.match(r"(\w[\w-]*):\s*(.*)", linha):
            chave, valor = par.group(1), par.group(2).strip()
            dados[chave] = valor if valor else []
    return dados


def validar_claude_md(texto: str) -> list[str]:
    linhas = texto.strip().splitlines()
    problemas = [] if linhas else ["vazio"]
    if len(linhas) > LIMITE_CLAUDE_MD:
        problemas.append(f"{len(linhas)} linhas: acima de {LIMITE_CLAUDE_MD}, regras se perdem")
    return problemas


def validar_rule(texto: str) -> list[str]:
    paths = frontmatter(texto).get("paths")
    if not paths:
        return ["sem `paths` no frontmatter: carrega SEMPRE, igual ao CLAUDE.md"]
    return []


def validar_skill(texto: str, pasta: str) -> list[str]:
    fm, problemas = frontmatter(texto), []
    if fm.get("name") != pasta:
        problemas.append(f"name {fm.get('name')!r} diferente da pasta {pasta!r}")
    if not re.fullmatch(r"[a-z0-9-]+", fm.get("name") or ""):
        problemas.append("name deve ser minúsculo com hífens")
    descricao = fm.get("description") or ""
    if not re.search(r"\buse (quando|when|para)\b", descricao, re.I):
        problemas.append("description sem 'quando usar': é o critério de match, a skill nunca carrega")
    return problemas


def validar_subagent(texto: str) -> list[str]:
    fm = frontmatter(texto)
    problemas = [f"falta {c}" for c in ("name", "description") if not fm.get(c)]
    if not isinstance(fm.get("skills"), list) or not fm["skills"]:
        problemas.append("sem `skills`: subagent NÃO herda as skills da sessão")
    return problemas


@dataclass(frozen=True)
class Necessidade:
    precisa_garantia: bool = False        # "nunca pode acontecer"
    so_para_certos_paths: bool = False
    procedimento_sob_demanda: bool = False
    contexto_isolado: bool = False        # exploração longa, só o resumo volta


def escolher_mecanismo(n: Necessidade) -> str:
    if n.precisa_garantia:
        # Pegadinha: nenhum dos quatro GARANTE nada; são contexto (probabilístico).
        return "hook ou deny rule (nenhum dos quatro garante)"
    if n.contexto_isolado:
        return "subagent"
    if n.procedimento_sob_demanda:
        return "skill"
    if n.so_para_certos_paths:
        return "rules file com paths"
    return "CLAUDE.md"


def validar_exemplos() -> dict[str, list[str]]:
    skill = EXEMPLOS / "_claude/skills/migration-validate/SKILL.md"
    return {
        "CLAUDE_exemplo.md": validar_claude_md((EXEMPLOS / "CLAUDE_exemplo.md").read_text("utf-8")),
        "rules/sql.md": validar_rule((EXEMPLOS / "_claude/rules/sql.md").read_text("utf-8")),
        "skills/migration-validate": validar_skill(skill.read_text("utf-8"), skill.parent.name),
        "agents/db-reviewer.md": validar_subagent((EXEMPLOS / "_claude/agents/db-reviewer.md").read_text("utf-8")),
    }


if __name__ == "__main__":
    for nome, problemas in validar_exemplos().items():
        print(f"{nome:<28} {'válido' if not problemas else problemas}")
    print()
    casos = {
        "comando de teste e convenções do projeto": Necessidade(),
        "regra só para os arquivos .sql": Necessidade(so_para_certos_paths=True),
        "procedimento de validar migration, quando pedirem": Necessidade(procedimento_sob_demanda=True),
        "varrer 400 arquivos e trazer só a lista": Necessidade(contexto_isolado=True),
        "NUNCA editar deploy/config/prod": Necessidade(precisa_garantia=True),
    }
    for descricao, n in casos.items():
        print(f"{escolher_mecanismo(n):<44} <- {descricao}")
