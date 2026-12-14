"""(1) Contar tokens com count_tokens e estimar o custo nos 4 tiers.

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c1_tokens_custo
Com a API real:  ... c1_tokens_custo --live   (count_tokens é gratuito)
"""

from __future__ import annotations

from dataclasses import dataclass

MTOK = 1_000_000

# US$ por milhão de tokens (entrada, saída). Fonte: docs do módulo 1; preços mudam,
# confira em https://platform.claude.com/docs/en/about-claude/pricing
PRECOS: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
}
HAIKU_LIMITE_FAIXA = 100_000          # acima disso, por chamada, o Haiku 5.5 cobra mais
HAIKU_PRECO_ACIMA = (0.50, 2.50)
DESCONTO_BATCH = 0.5                  # Message Batches API: 50% do preço padrão


def contar_tokens(client, prompt: str, modelo: str) -> int:
    """Pergunta à API quantos tokens o prompt tem NAQUELE modelo (cada tokenizer conta diferente)."""
    return client.messages.count_tokens(
        model=modelo, messages=[{"role": "user", "content": prompt}]
    ).input_tokens


def custo_em_dolar(modelo: str, entrada: int, saida: int, *, batch: bool = False) -> float:
    """tokens ÷ 1M × preço, com preço separado para entrada e saída (saída custa 5×)."""
    preco_in, preco_out = PRECOS[modelo]
    if modelo == "claude-haiku-5-5" and entrada > HAIKU_LIMITE_FAIXA:
        preco_in, preco_out = HAIKU_PRECO_ACIMA
    custo = entrada / MTOK * preco_in + saida / MTOK * preco_out
    return custo * DESCONTO_BATCH if batch else custo


@dataclass
class Estimativa:
    modelo: str
    entrada: int
    saida: int
    custo_total: float


def estimar_nos_4_tiers(client, prompt: str, saida: int, chamadas: int = 1) -> list[Estimativa]:
    """Conta o prompt em CADA modelo (não reaproveita a contagem de outro) e multiplica pelo volume."""
    return [
        Estimativa(m, (n := contar_tokens(client, prompt, m)), saida,
                   custo_em_dolar(m, n, saida) * chamadas)
        for m in PRECOS
    ]


if __name__ == "__main__":
    from .c7_shots import montar_prompt
    from .fake import escolher_cliente

    client = escolher_cliente()
    prompt = montar_prompt("Fui cobrado duas vezes este mês.", n_exemplos=3)
    print("100.000 tickets/dia, ~10 tokens de saída cada:\n")
    for e in estimar_nos_4_tiers(client, prompt, saida=10, chamadas=100_000):
        print(f"{e.modelo:<18} entrada={e.entrada:>4} tok  custo/dia=US$ {e.custo_total:>8.2f}")
