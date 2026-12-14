"""(6) Streaming com tool use: montar os blocos pelos eventos, com três regras.

1. O input da tool chega como JSON PARCIAL: só faça parse em content_block_stop.
2. Só grave o turno no histórico depois de message_stop.
3. Se o stream cair antes de message_stop: descarte o turno parcial e refaça.
   ("o loop de leitura terminou" NÃO é "a mensagem está completa")

Usa `create(stream=True)`, que entrega os eventos crus (sem o acumulador do SDK).

Rode (offline):  uv run python -m exercicios.md02_assistente_pedidos.c6_streaming
"""

from __future__ import annotations

import json

from playground import FALLBACK, MODEL

from .c4_descriptions import TOOLS
from .fake import FakeClient, mensagem, texto, tool_use


def ler_stream(eventos) -> tuple[list[dict], str] | None:
    """Monta (conteúdo, stop_reason) a partir dos eventos. None = turno incompleto, descartar."""
    blocos: dict[int, dict] = {}
    json_parcial: dict[int, str] = {}
    stop_reason, completo = None, False
    try:
        for ev in eventos:
            if ev.type == "content_block_start":
                cb = ev.content_block
                if cb.type == "tool_use":
                    blocos[ev.index] = {"type": "tool_use", "id": cb.id, "name": cb.name, "input": None}
                    json_parcial[ev.index] = ""
                elif cb.type == "thinking":
                    blocos[ev.index] = {"type": "thinking", "thinking": "", "signature": ""}
                else:
                    blocos[ev.index] = {"type": "text", "text": ""}
            elif ev.type == "content_block_delta":
                d, b = ev.delta, blocos[ev.index]
                if d.type == "text_delta":
                    b["text"] += d.text
                elif d.type == "input_json_delta":
                    json_parcial[ev.index] += d.partial_json  # ainda NÃO é JSON válido
                elif d.type == "thinking_delta":
                    b["thinking"] += d.thinking
                elif d.type == "signature_delta":
                    b["signature"] = d.signature
            elif ev.type == "content_block_stop" and ev.index in json_parcial:
                blocos[ev.index]["input"] = json.loads(json_parcial[ev.index] or "{}")  # agora pode
            elif ev.type == "message_delta":
                stop_reason = ev.delta.stop_reason
            elif ev.type == "message_stop":
                completo = True
    except ConnectionError:
        return None  # caiu: nada deste turno é confiável
    if not completo:
        return None
    return [blocos[i] for i in sorted(blocos)], stop_reason


def turno_em_streaming(client, messages: list[dict], *, tentativas: int = 3) -> str:
    """Faz o turno em streaming; grava no histórico SÓ se completo. Devolve o stop_reason."""
    for _ in range(tentativas):
        eventos = client.beta.messages.create(
            model=MODEL, max_tokens=4096, tools=TOOLS, messages=messages, stream=True, **FALLBACK)
        lido = ler_stream(eventos)
        if lido is None:
            continue  # retry a partir do último turno COMPLETO (messages não foi tocado)
        conteudo, stop_reason = lido
        messages.append({"role": "assistant", "content": conteudo})
        return stop_reason
    raise RuntimeError("stream caiu em todas as tentativas")


if __name__ == "__main__":
    resposta = mensagem(texto("Vou consultar."), tool_use("toolu_1", "buscar_pedido", {"pedido_id": "A100"}))
    # 1ª tentativa cai no 6º evento (no meio do JSON do input); a 2ª vai até o fim.
    client = FakeClient([resposta, resposta], quedas=[6, None])
    historico = [{"role": "user", "content": "Status do A100?"}]
    print("stop_reason:", turno_em_streaming(client, historico))
    print("chamadas à API:", len(client.chamadas), "(a primeira caiu e foi descartada)")
    print("turno gravado:", historico[-1]["content"])
