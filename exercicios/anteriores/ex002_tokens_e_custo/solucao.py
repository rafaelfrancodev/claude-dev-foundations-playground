"""Exercício 002: contar tokens com count_tokens e estimar o custo nos 4 tiers.

Rode de verdade (count_tokens é gratuito, não gera resposta):
    uv run python -m exercicios.anteriores.ex002_tokens_e_custo.solucao
"""

from __future__ import annotations

from dataclasses import dataclass

from playground import get_client

MTOK = 1_000_000

# Preço em US$ por milhão de tokens (entrada, saída). Fonte: docs do módulo 1.
# Preços mudam: confira em https://platform.claude.com/docs/en/about-claude/pricing
PRECOS: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
}

# Haiku 5.5 tem preço em faixas: acima de 100k tokens de entrada por chamada, fica mais caro.
HAIKU_LIMITE_FAIXA = 100_000
HAIKU_PRECO_ACIMA = (0.50, 2.50)


def contar_tokens(client, texto: str, modelo: str) -> int:
    """Tokens de entrada do texto PARA ESSE MODELO (cada tokenizer conta diferente)."""
    resultado = client.messages.count_tokens(
        model=modelo,
        messages=[{"role": "user", "content": texto}],
    )
    return resultado.input_tokens


def preco_por_mtok(modelo: str, tokens_entrada: int) -> tuple[float, float]:
    if modelo not in PRECOS:
        raise ValueError(f"modelo sem preço cadastrado: {modelo}")
    if modelo == "claude-haiku-5-5" and tokens_entrada > HAIKU_LIMITE_FAIXA:
        return HAIKU_PRECO_ACIMA
    return PRECOS[modelo]


def custo_em_dolar(modelo: str, tokens_entrada: int, tokens_saida: int) -> float:
    """tokens ÷ 1.000.000 × preço, com preço separado para entrada e saída."""
    preco_in, preco_out = preco_por_mtok(modelo, tokens_entrada)
    return tokens_entrada / MTOK * preco_in + tokens_saida / MTOK * preco_out


@dataclass
class Unidades:
    """As três formas de "medir" um texto. Só a última é o que a API cobra."""

    caracteres: int
    palavras: int
    tokens: int

    @property
    def caracteres_por_token(self) -> float:
        return self.caracteres / self.tokens

    @property
    def tokens_por_palavra(self) -> float:
        return self.tokens / self.palavras if self.palavras else float("inf")


def medir(texto: str, tokens: int) -> Unidades:
    return Unidades(caracteres=len(texto), palavras=len(texto.split()), tokens=tokens)


@dataclass
class Estimativa:
    modelo: str
    tokens_entrada: int
    tokens_saida: int
    custo: float


def estimar_nos_4_tiers(client, texto: str, tokens_saida: int, chamadas: int = 1) -> list[Estimativa]:
    """Conta o prompt em cada modelo (não reaproveita a contagem de outro!) e calcula o custo."""
    estimativas = []
    for modelo in PRECOS:
        entrada = contar_tokens(client, texto, modelo)
        custo = custo_em_dolar(modelo, entrada, tokens_saida) * chamadas
        estimativas.append(Estimativa(modelo, entrada, tokens_saida, custo))
    return estimativas


TEXTOS_DE_EXEMPLO = {
    "inglês": "The quick brown fox jumps over the lazy dog near the riverbank.",
    "português": "Não é possível estimar o custo contando palavras: a acentuação muda tudo.",
    "código": "def soma(a: int, b: int) -> int:\n    return a + b  # {x**2 for x in range(10)}",
    "números": "Pedido 9837461-2025 total R$ 12.345,67 em 03/11/2026 às 14:52:09",
}


if __name__ == "__main__":
    client = get_client()

    print("1) Token não é palavra nem caractere (contagem no Opus 5.5)\n")
    print(f"{'texto':<11}{'chars':>6}{'palavras':>9}{'tokens':>7}{'chars/tok':>10}{'tok/palavra':>12}")
    for nome, texto in TEXTOS_DE_EXEMPLO.items():
        u = medir(texto, contar_tokens(client, texto, "claude-opus-5-5"))
        print(f"{nome:<11}{u.caracteres:>6}{u.palavras:>9}{u.tokens:>7}"
              f"{u.caracteres_por_token:>10.2f}{u.tokens_por_palavra:>12.2f}")

    prompt = TEXTOS_DE_EXEMPLO["português"] * 50
    print("\n2) Mesmo prompt, 500 tokens de saída, 10.000 chamadas\n")
    for e in estimar_nos_4_tiers(client, prompt, tokens_saida=500, chamadas=10_000):
        print(f"{e.modelo:<20} entrada={e.tokens_entrada:>6} tokens  custo=US$ {e.custo:>9.2f}")
