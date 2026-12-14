"""(7) MCP: transport e scope são DUAS decisões separadas.

- transport: onde o server RODA.  stdio = processo local na sua máquina; HTTP = remoto/compartilhado.
- scope: quem CARREGA a configuração.
    local   (padrão) ~/.claude.json, dentro do path do projeto -> só você, só neste projeto
    project .mcp.json na raiz do repo (commitado)              -> todo mundo que clona
    user    ~/.claude.json                                     -> você, em todos os projetos
    managed configuração central do admin                      -> a organização

Rode:  uv run python -m exercicios.md03_simulador_claude_code.c7_transport_scope
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Cenario:
    server_remoto: bool = False          # roda num host da empresa / SaaS
    servico_compartilhado: bool = False  # um único serviço atende o time todo
    time_inteiro_usa: bool = False       # todo mundo que clona o repo precisa
    em_todos_meus_projetos: bool = False
    organizacao_inteira: bool = False    # o admin impõe


def escolher_transport(c: Cenario) -> str:
    return "http" if c.server_remoto or c.servico_compartilhado else "stdio"


def escolher_scope(c: Cenario) -> str:
    if c.organizacao_inteira:
        return "managed"
    if c.time_inteiro_usa:
        return "project"  # stdio também pode: cada clone sobe o próprio processo
    if c.em_todos_meus_projetos:
        return "user"
    return "local"


def escolher(c: Cenario) -> tuple[str, str]:
    return escolher_transport(c), escolher_scope(c)


CASOS = {
    "testar um server que estou escrevendo, só aqui": Cenario(),
    "data warehouse da empresa para o time do repo": Cenario(server_remoto=True, servico_compartilhado=True,
                                                             time_inteiro_usa=True),
    "linter local que todo clone do repo deve ter": Cenario(time_inteiro_usa=True),
    "meu server de notas pessoais, em todo projeto": Cenario(em_todos_meus_projetos=True),
    "GitHub MCP (remoto) para mim, em todo projeto": Cenario(server_remoto=True, em_todos_meus_projetos=True),
    "server de compliance que o admin exige": Cenario(server_remoto=True, organizacao_inteira=True),
}


if __name__ == "__main__":
    for descricao, c in CASOS.items():
        transport, scope = escolher(c)
        print(f"{transport:<6} + {scope:<8} <- {descricao}")
