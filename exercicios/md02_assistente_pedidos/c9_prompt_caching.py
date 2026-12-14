"""(9) Prompt caching: cache_control no FIM do prefixo estável.

A ordem do prompt é tools -> system -> messages. Um breakpoint no último bloco do system
cacheia tools + system. O cache só bate se o prefixo for IDÊNTICO byte a byte: qualquer
coisa variável (data, nome do cliente) antes do breakpoint invalida tudo.

Rode (offline):  uv run python -m exercicios.md02_assistente_pedidos.c9_prompt_caching
"""

from __future__ import annotations

from playground import FALLBACK, MODEL

from .c4_descriptions import TOOLS
from .fake import FakeClient, mensagem, texto

MAX_BREAKPOINTS = 4

# Na vida real: políticas de troca, prazos, FAQ... milhares de tokens que não mudam.
POLITICAS = "POLÍTICAS DA LOJA X\n" + "\n".join(
    f"{i}. Regra de atendimento número {i} sobre trocas, prazos e cancelamentos." for i in range(1, 200))


def montar_request(messages: list[dict], *, cliente: str = "") -> dict:
    system = [{"type": "text", "text": POLITICAS, "cache_control": {"type": "ephemeral"}}]
    if cliente:
        # O que varia vai DEPOIS do breakpoint, para não invalidar o prefixo.
        system.append({"type": "text", "text": f"Cliente atual: {cliente}"})
    return dict(model=MODEL, max_tokens=1024, tools=TOOLS, system=system, messages=messages)


def montar_request_errado(messages: list[dict], *, cliente: str) -> dict:
    """ERRADO: o dado variável está DENTRO do bloco com cache_control -> prefixo muda a cada cliente."""
    system = [{"type": "text", "text": f"Cliente atual: {cliente}\n{POLITICAS}",
               "cache_control": {"type": "ephemeral"}}]
    return dict(model=MODEL, max_tokens=1024, tools=TOOLS, system=system, messages=messages)


def contar_breakpoints(req: dict) -> int:
    blocos = [*req.get("tools", []), *req.get("system", [])]
    blocos += [b for m in req["messages"] if isinstance(m["content"], list) for b in m["content"]]
    return sum(1 for b in blocos if isinstance(b, dict) and "cache_control" in b)


def enviar(client, req: dict):
    if contar_breakpoints(req) > MAX_BREAKPOINTS:
        raise ValueError(f"no máximo {MAX_BREAKPOINTS} breakpoints de cache_control")
    resp = client.beta.messages.create(**req, **FALLBACK)
    u = resp.usage  # escrita no cache custa um pouco mais; leitura custa uma fração do input
    return u.cache_creation_input_tokens, u.cache_read_input_tokens


if __name__ == "__main__":
    pergunta = [{"role": "user", "content": "Posso trocar um produto?"}]
    for nome, montar in (("certo", montar_request), ("errado", montar_request_errado)):
        client = FakeClient([mensagem(texto("Sim."))] * 3)
        print(f"{nome}:")
        for cliente in ("Ana", "Bruno", "Carla"):
            escrita, leitura = enviar(client, montar(pergunta, cliente=cliente))
            print(f"  {cliente:<6} cache escrito={escrita:>5}  cache lido={leitura:>5}")
