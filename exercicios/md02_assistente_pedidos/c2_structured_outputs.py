"""(2) Structured outputs: JSON outputs (output_config.format) e strict tool use.

- JSON outputs restringem o que Claude DIZ (a resposta final).
- Strict tool use restringe como Claude CHAMA a tool (os argumentos).
Os dois garantem o schema... exceto em refusal e max_tokens. Por isso: stop_reason primeiro.

Rode (offline):  uv run python -m exercicios.md02_assistente_pedidos.c2_structured_outputs
"""

from __future__ import annotations

import json

from playground import FALLBACK, MODEL, texto_da_resposta

from .fake import escolher_cliente, mensagem, texto, tool_use

INTENCOES = ["status", "rastreio", "cancelar", "outro"]

SCHEMA_INTENCAO = {
    "type": "object",
    "properties": {
        "intencao": {"type": "string", "enum": INTENCOES},
        "pedido_id": {"type": "string", "description": "ex.: A100; vazio se não houver"},
    },
    "required": ["intencao", "pedido_id"],
    "additionalProperties": False,
}

# A mesma garantia, agora nos ARGUMENTOS de uma tool.
TOOL_REGISTRAR = {
    "name": "registrar_intencao",
    "description": "Registra a intenção do cliente e o pedido citado. Use uma vez por mensagem "
                   "do cliente. Não use para executar a ação. Retorna 'ok'.",
    "strict": True,  # argumentos validados contra o input_schema na geração
    "input_schema": SCHEMA_INTENCAO,
}


class SaidaIncompleta(Exception):
    """refusal ou max_tokens: a saída pode não bater com o schema. Não faça parse."""


def _normalizar(dados: dict) -> dict:
    # A doc avisa: a CAIXA de valores enum não é garantida. Compare sem diferenciar.
    return {**dados, "intencao": dados["intencao"].lower()}


def extrair_intencao(client, mensagem_cliente: str) -> dict:
    """JSON outputs: a resposta final vem no formato do schema."""
    msg = client.beta.messages.create(
        model=MODEL, max_tokens=1024,
        messages=[{"role": "user", "content": f"<mensagem>{mensagem_cliente}</mensagem>"}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA_INTENCAO}},
        **FALLBACK,
    )
    if msg.stop_reason in ("refusal", "max_tokens"):  # escapam do schema
        raise SaidaIncompleta(msg.stop_reason)
    return _normalizar(json.loads(texto_da_resposta(msg)))


def extrair_via_tool(client, mensagem_cliente: str) -> dict | None:
    """Strict tool use. tool_choice fica em auto: any/tool dão 400 nos modelos atuais."""
    msg = client.beta.messages.create(
        model=MODEL, max_tokens=1024, tools=[TOOL_REGISTRAR], tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": "Registre a intenção desta mensagem com a tool "
                                              f"registrar_intencao.\n<mensagem>{mensagem_cliente}</mensagem>"}],
        **FALLBACK,
    )
    if msg.stop_reason in ("refusal", "max_tokens"):
        raise SaidaIncompleta(msg.stop_reason)
    if msg.stop_reason != "tool_use":
        return None  # com auto, o modelo PODE não chamar a tool: trate esse caminho
    bloco = next(b for b in msg.content if b.type == "tool_use")
    return _normalizar(bloco.input)


if __name__ == "__main__":
    roteiro = [
        mensagem(texto('{"intencao": "Rastreio", "pedido_id": "A100"}')),
        mensagem(tool_use("toolu_1", "registrar_intencao", {"intencao": "cancelar", "pedido_id": "A200"})),
        mensagem(texto('{"intencao": "sta'), stop_reason="max_tokens"),
    ]
    client = escolher_cliente(roteiro)
    print("JSON outputs:", extrair_intencao(client, "Cadê meu pedido A100?"))
    print("strict tool: ", extrair_via_tool(client, "Quero cancelar o A200"))
    try:
        extrair_intencao(client, "texto enorme...")
    except SaidaIncompleta as e:
        print("barrado antes do parse: stop_reason =", e)
