"""(4) Description de tool boa vs ruim.

A seleção de tool depende quase toda da description. Uma boa diz, em 3-4 frases:
o QUE faz, QUANDO usar, quando NÃO usar (exclusion condition) e o que RETORNA.

Rode:  uv run python -m exercicios.md02_assistente_pedidos.c4_descriptions
"""

from __future__ import annotations

import re

TOOL_RUIM = {
    "name": "get_data",  # nome genérico: não diz de quê
    "description": "Gets data.",
    "input_schema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
}

_PEDIDO_ID = {"type": "object",
              "properties": {"pedido_id": {"type": "string", "description": "ID do pedido, ex.: A100"}},
              "required": ["pedido_id"]}

# buscar_pedido e rastrear_entrega são parecidas: a exclusion condition de CADA UMA aponta a outra.
TOOLS = [
    {
        "name": "buscar_pedido",
        "description": "Consulta o status e a previsão de entrega de UM pedido pelo ID. "
                       "Use quando o cliente pergunta em que pé está o pedido. "
                       "Não use para saber onde a encomenda está fisicamente: para isso, rastrear_entrega. "
                       "Retorna JSON com pedido_id, status e previsao.",
        "input_schema": _PEDIDO_ID,
    },
    {
        "name": "rastrear_entrega",
        "description": "Rastreia a posição física de UM pedido já despachado, na transportadora. "
                       "Use quando o cliente pergunta onde a encomenda está. "
                       "Não use para pedidos ainda em processamento: use buscar_pedido. "
                       "Retorna JSON com transportadora e ultima_posicao, ou erro se não despachado.",
        "input_schema": _PEDIDO_ID,
    },
    {
        "name": "cancelar_pedido",
        "description": "Cancela UM pedido que ainda não foi entregue. AÇÃO IRREVERSÍVEL. "
                       "Use só quando o cliente pede explicitamente o cancelamento. "
                       "Não use para pedidos entregues (é devolução, outro fluxo). "
                       "Retorna JSON com o novo status, ou erro.",
        "input_schema": _PEDIDO_ID,
    },
]

# O checklist da prova, em código. Heurística por palavra-chave: serve para estudo, não para lint real.
CRITERIOS = {
    "o que faz": lambda d: len(d.split()) >= 5,
    "quando usar": lambda d: bool(re.search(r"\buse (quando|só quando|para)\b", d, re.I)),
    "exclusion condition": lambda d: bool(re.search(r"\bnão use\b|\bdo not use\b", d, re.I)),
    "o que retorna": lambda d: bool(re.search(r"\bretorna\b|\breturns\b", d, re.I)),
}
NOMES_GENERICOS = {"get_data", "do_action", "run", "tool", "helper", "process"}


def problemas(tool: dict) -> list[str]:
    """O que falta na definição da tool. Lista vazia = description completa."""
    faltando = [nome for nome, ok in CRITERIOS.items() if not ok(tool["description"])]
    if tool["name"] in NOMES_GENERICOS:
        faltando.append("nome específico")
    return faltando


if __name__ == "__main__":
    for tool in [TOOL_RUIM, *TOOLS]:
        p = problemas(tool)
        print(f"{tool['name']:<17} {'OK' if not p else 'falta: ' + ', '.join(p)}")
