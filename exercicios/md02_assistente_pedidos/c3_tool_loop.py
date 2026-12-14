"""(3) Loop de tool use completo.

    Claude responde tool_use  ->  MEU código executa  ->  tool_result com o MESMO tool_use_id
    Vários tool_use no mesmo turno (paralelos)  ->  UMA mensagem user com todos os tool_result
    A tool falhou  ->  tool_result com is_error: true (o modelo lê o erro e se ajusta)

Rode (offline):  uv run python -m exercicios.md02_assistente_pedidos.c3_tool_loop
"""

from __future__ import annotations

from playground import FALLBACK, MODEL, texto_da_resposta

from . import loja
from .c4_descriptions import TOOLS
from .fake import Executor, escolher_cliente, mensagem, texto, tool_use

SYSTEM = "Você é o assistente de pedidos da Loja X. Use as tools para consultar pedidos."


def resultados_das_tools(conteudo: list, executar: Executor) -> list[dict]:
    """Um tool_result para CADA tool_use, na ordem, todos para a mesma mensagem user."""
    resultados = []
    for bloco in conteudo:
        if bloco.type != "tool_use":
            continue
        try:
            resultados.append({"type": "tool_result", "tool_use_id": bloco.id,
                               "content": executar(bloco.name, bloco.input)})
        except Exception as erro:  # a falha vira informação para o modelo, não exceção no loop
            resultados.append({"type": "tool_result", "tool_use_id": bloco.id,
                               "content": f"Erro: {erro}", "is_error": True})
    return resultados


def rodar_loop(client, pergunta: str, *, executar: Executor = loja.executar,
               max_turnos: int = 6) -> tuple[str, list[dict]]:
    """Devolve (texto final, histórico). Sai por end_turn, por outro stop_reason ou pelo teto."""
    messages: list[dict] = [{"role": "user", "content": pergunta}]
    for _ in range(max_turnos):  # exit condition explícita: o loop não depende do modelo parar
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=4096, system=SYSTEM, tools=TOOLS,
            messages=messages, **FALLBACK,
        )
        # O turno do assistant vai INTEIRO: texto + tool_use (+ thinking, ver c5).
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            return texto_da_resposta(resp), messages
        messages.append({"role": "user", "content": resultados_das_tools(resp.content, executar)})
    raise RuntimeError(f"max_turnos ({max_turnos}) atingido sem resposta final")


if __name__ == "__main__":
    roteiro = [
        # Turno 1: duas consultas independentes -> dois tool_use no MESMO turno (paralelos).
        mensagem(texto("Vou consultar os dois pedidos."),
                 tool_use("toolu_a", "rastrear_entrega", {"pedido_id": "A100"}),
                 tool_use("toolu_b", "rastrear_entrega", {"pedido_id": "A200"})),
        # Turno 2: com os resultados (um deles is_error), responde.
        mensagem(texto("O A100 está no CD São Paulo, previsão 18/12. "
                       "O A200 ainda não foi despachado, previsão 22/12.")),
    ]
    resposta, historico = rodar_loop(escolher_cliente(roteiro), "Onde estão os pedidos A100 e A200?")
    for m in historico:
        conteudo = m["content"] if isinstance(m["content"], str) else [
            b if isinstance(b, dict) else {"type": b.type} for b in m["content"]]
        print(f"{m['role']:>9}: {conteudo}")
    print("\nResposta final:", resposta)
