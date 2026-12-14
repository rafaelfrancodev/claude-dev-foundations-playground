"""(1) Resolver settings pela precedência: managed -> CLI -> local -> project -> user.

Duas regras diferentes, e a prova cobra as duas:
- chave simples (ex.: "model", "defaultMode"): ganha o PRIMEIRO nível da ordem que a define;
- regras de permissão: os arrays de TODOS os níveis se somam, e na avaliação deny vence
  (ver c2). Por isso uma deny rule em qualquer nível derruba uma allow de qualquer outro.

Rode:  uv run python -m exercicios.md03_simulador_claude_code.c1_settings
"""

from __future__ import annotations

ORDEM = ("managed", "cli", "local", "project", "user")

ARQUIVOS = {
    "managed": "managed-settings.json (entregue pelo admin; não dá para sobrescrever)",
    "cli": "flags da linha de comando (ex.: --permission-mode plan)",
    "local": ".claude/settings.local.json (só você, só neste projeto; fora do git)",
    "project": ".claude/settings.json (commitado; vale para todo mundo que clona)",
    "user": "~/.claude/settings.json (você, em todos os projetos)",
}

# Doc atual: auto/bypassPermissions em arquivo do PROJETO são ignorados (só user, managed ou CLI).
# O módulo trata isso como "bug de configuração"; a doc hoje nem deixa ativar.
MODES_SO_FORA_DO_PROJETO = {"auto", "bypassPermissions"}

Fontes = dict[str, dict]


def resolver(chave: str, fontes: Fontes) -> tuple[object, str] | None:
    """Valor da chave e o nível de onde ele veio. None se ninguém define."""
    for nivel in ORDEM:
        if chave in fontes.get(nivel, {}):
            return fontes[nivel][chave], nivel
    return None


def resolver_default_mode(fontes: Fontes) -> tuple[str, str]:
    for nivel in ORDEM:
        mode = fontes.get(nivel, {}).get("permissions", {}).get("defaultMode")
        if mode is None:
            continue
        if mode in MODES_SO_FORA_DO_PROJETO and nivel in ("project", "local"):
            continue  # ignorado: arquivo do repo não liga esses modes
        return mode, nivel
    return "default", "padrão"


def juntar_permissoes(fontes: Fontes) -> dict[str, list[str]]:
    """Soma allow/ask/deny de todos os níveis. Ninguém "sobrescreve" uma deny."""
    total: dict[str, list[str]] = {"allow": [], "ask": [], "deny": []}
    for nivel in ORDEM:
        perms = fontes.get(nivel, {}).get("permissions", {})
        for tipo in total:
            total[tipo] += [r for r in perms.get(tipo, []) if r not in total[tipo]]
    return total


EXEMPLO: Fontes = {
    "managed": {"permissions": {"deny": ["Read(./.env)", "Read(./.env.*)"]}},
    "cli": {"model": "claude-opus-5-5"},
    "local": {"model": "claude-haiku-5-5", "permissions": {"allow": ["Read(./.env)"]}},
    "project": {"permissions": {"defaultMode": "bypassPermissions",
                                "allow": ["Bash(npm run test *)"]}},
    "user": {"model": "claude-sonnet-5-5", "permissions": {"defaultMode": "acceptEdits"}},
}


if __name__ == "__main__":
    for nivel in ORDEM:
        print(f"{nivel:<8} {ARQUIVOS[nivel]}")
    valor, nivel = resolver("model", EXEMPLO)
    print(f"\nmodel = {valor}  (veio de {nivel}: CLI vence local e user)")
    mode, nivel = resolver_default_mode(EXEMPLO)
    print(f"defaultMode = {mode}  (veio de {nivel}: o bypass do project foi ignorado)")
    print("permissões somadas:", juntar_permissoes(EXEMPLO))
    print("-> Read(./.env) está em allow (local) E em deny (managed): deny vence (c2).")
