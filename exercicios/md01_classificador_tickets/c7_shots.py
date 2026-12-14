"""(7) zero-shot, one-shot e multi-shot: o mesmo prompt com 0, 1 ou vários exemplos.

Os outros arquivos reaproveitam `montar_prompt` daqui.

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c7_shots
Com a API real:  ... c7_shots --live      (count_tokens é gratuito)
"""

from __future__ import annotations

from playground import MODEL

from .c1_tokens_custo import custo_em_dolar
from .fake import escolher_cliente

INSTRUCAO = 'Classifique o ticket como billing, bug ou other. Responda só com JSON: {"category": "..."}'

# Exemplos variados: um de cada categoria, incluindo o caso de borda "other".
EXEMPLOS = [
    ("O botão de exportar não faz nada.", "bug"),
    ("Meu cartão foi recusado na renovação.", "billing"),
    ("Vocês têm desconto para ONGs?", "other"),
]

MODOS = {"zero-shot": 0, "one-shot": 1, "multi-shot": len(EXEMPLOS)}


def _exemplo(ticket: str, categoria: str) -> str:
    return f'<example>\nTicket: "{ticket}"\nResposta: {{"category": "{categoria}"}}\n</example>'


def montar_prompt(ticket: str, n_exemplos: int = 1) -> str:
    """Instrução + N exemplos + o ticket. Só a quantidade de exemplos muda entre os modos."""
    if not 0 <= n_exemplos <= len(EXEMPLOS):
        raise ValueError(f"n_exemplos deve estar entre 0 e {len(EXEMPLOS)}")
    partes = [INSTRUCAO]
    exemplos = [_exemplo(t, c) for t, c in EXEMPLOS[:n_exemplos]]
    if len(exemplos) == 1:
        partes.append(exemplos[0])
    elif exemplos:
        partes.append("<examples>\n" + "\n".join(exemplos) + "\n</examples>")
    partes.append(f'Ticket: "{ticket}"')
    return "\n\n".join(partes)


def comparar_tokens(client, ticket: str, modelo: str = MODEL) -> dict[str, int]:
    """Tokens de entrada de cada modo. Exemplo NÃO é grátis: paga em toda chamada."""
    return {
        modo: client.messages.count_tokens(
            model=modelo, messages=[{"role": "user", "content": montar_prompt(ticket, n)}]
        ).input_tokens
        for modo, n in MODOS.items()
    }


if __name__ == "__main__":
    client = escolher_cliente()
    ticket = "Fui cobrado duas vezes este mês."
    print(montar_prompt(ticket, 1), "\n")
    tokens = comparar_tokens(client, ticket)
    base = tokens["zero-shot"]
    for modo, n in tokens.items():
        extra = custo_em_dolar(MODEL, n - base, 0) * 1_000_000
        print(f"{modo:<11} {n:>4} tokens  (+{n - base:>3} vs zero-shot = +US$ {extra:,.2f} por 1M chamadas)")
