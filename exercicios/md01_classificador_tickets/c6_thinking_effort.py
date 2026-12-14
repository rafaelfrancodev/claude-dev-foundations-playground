"""(6) Request com adaptive thinking e effort, validando o que NUNCA pode ir.

Modelo (qual cérebro) e effort (quanto ele se esforça) são alavancas separadas.

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c6_thinking_effort
"""

from __future__ import annotations

from playground import FALLBACK, MODEL, texto_da_resposta

from .c7_shots import montar_prompt
from .fake import escolher_cliente

EFFORTS = ("low", "medium", "high", "xhigh", "max")

# Sampling: os modelos atuais (e a API 2026-10-21) devolvem 400 se vier qualquer um destes.
PARAMETROS_PROIBIDOS = ("temperature", "top_p", "top_k")


def montar_request(ticket: str, *, effort: str = "low", modelo: str = MODEL,
                   max_tokens: int = 4096) -> dict:
    """Classificação é tarefa simples: effort baixo. O raciocínio conta dentro de max_tokens."""
    return {
        "model": modelo,
        "max_tokens": max_tokens,
        "thinking": {"type": "adaptive"},       # o modelo decide quando e quanto pensar
        "output_config": {"effort": effort},    # você só sinaliza a profundidade
        "messages": [{"role": "user", "content": montar_prompt(ticket)}],
    }


def validar_request(req: dict) -> None:
    """Falha ANTES de enviar, em vez de descobrir com um 400 em produção."""
    for nome in PARAMETROS_PROIBIDOS:
        if nome in req:
            raise ValueError(f"'{nome}' não pode ser enviado: a consistência vem do prompt e de exemplos")
    thinking = req.get("thinking", {})
    if "budget_tokens" in thinking:
        raise ValueError("'budget_tokens' é o controle antigo (deprecated, 400): use effort")
    if thinking.get("type") not in (None, "adaptive"):
        raise ValueError(f"thinking.type={thinking.get('type')!r}: nos modelos atuais só 'adaptive'")
    effort = req.get("output_config", {}).get("effort")
    if effort is not None and effort not in EFFORTS:
        raise ValueError(f"effort inválido: {effort!r}")


def classificar_com_effort(client, ticket: str, effort: str = "low") -> str:
    req = montar_request(ticket, effort=effort)
    validar_request(req)
    msg = client.beta.messages.create(**req, **FALLBACK)
    return texto_da_resposta(msg)


if __name__ == "__main__":
    client = escolher_cliente()
    print("Resposta:", classificar_com_effort(client, "A tela de login trava.", effort="low"))
    errados = [
        {**montar_request("x"), "temperature": 0},
        {**montar_request("x"), "thinking": {"type": "enabled", "budget_tokens": 2000}},
    ]
    for req in errados:
        try:
            validar_request(req)
        except ValueError as e:
            print("barrado:", e)
