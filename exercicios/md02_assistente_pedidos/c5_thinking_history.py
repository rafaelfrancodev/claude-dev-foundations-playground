"""(5) Thinking blocks voltam INTEIROS no histórico (em turno com tool use).

O thinking tem uma assinatura (signature). Filtrar, resumir ou editar o bloco faz a
próxima chamada falhar (400) ou perder o raciocínio. Pressão de context se resolve com
compaction/context editing, nunca mexendo no bloco.

Rode (offline):  uv run python -m exercicios.md02_assistente_pedidos.c5_thinking_history
"""

from __future__ import annotations

from playground import FALLBACK, MODEL, texto_da_resposta

from . import loja
from .c3_tool_loop import resultados_das_tools
from .c4_descriptions import TOOLS
from .fake import FakeBadRequest, FakeClient, mensagem, texto, thinking, tool_use


def turno_certo(resp) -> dict:
    """CERTO: o array de conteúdo como veio: thinking + text + tool_use, sem tocar."""
    return {"role": "assistant", "content": resp.content}


def turno_errado(resp) -> dict:
    """ERRADO: 'economizar context' tirando o thinking. É o erro clássico de prova."""
    return {"role": "assistant", "content": [b for b in resp.content if b.type != "thinking"]}


def perguntar_com_thinking(client, pergunta: str, montar_turno=turno_certo) -> str:
    messages = [{"role": "user", "content": pergunta}]
    params = dict(model=MODEL, max_tokens=8000, tools=TOOLS,
                  thinking={"type": "adaptive", "display": "summarized"},  # ver o resumo do raciocínio
                  output_config={"effort": "medium"})
    resp = client.beta.messages.create(**params, messages=messages, **FALLBACK)
    while resp.stop_reason == "tool_use":
        messages.append(montar_turno(resp))
        messages.append({"role": "user", "content": resultados_das_tools(resp.content, loja.executar)})
        resp = client.beta.messages.create(**params, messages=messages, **FALLBACK)
    return texto_da_resposta(resp)


def _roteiro():
    return [
        mensagem(thinking("O cliente quer o status; buscar_pedido basta.", "sig_abc123"),
                 tool_use("toolu_1", "buscar_pedido", {"pedido_id": "A300"})),
        mensagem(texto("O pedido A300 foi entregue em 10/12.")),
    ]


if __name__ == "__main__":
    print("certo:", perguntar_com_thinking(FakeClient(_roteiro()), "Status do A300?"))
    try:
        perguntar_com_thinking(FakeClient(_roteiro()), "Status do A300?", turno_errado)
    except FakeBadRequest as e:
        print("errado: 400 ->", e)
