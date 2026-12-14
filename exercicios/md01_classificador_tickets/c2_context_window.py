"""(2) Orçamento de context window: entrada + max_tokens cabem em 1M?

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c2_context_window
"""

from __future__ import annotations

from dataclasses import dataclass

from playground import MODEL

JANELA = 1_000_000      # context window dos modelos atuais
SAIDA_MAXIMA = 128_000  # teto de max_tokens


@dataclass(frozen=True)
class Orcamento:
    entrada: int
    max_tokens: int
    janela: int = JANELA

    @property
    def total(self) -> int:
        # A janela comporta ENTRADA + SAÍDA. Somar só a entrada é a pegadinha clássica.
        return self.entrada + self.max_tokens

    @property
    def cabe(self) -> bool:
        return self.total <= self.janela

    @property
    def folga(self) -> int:
        """Positivo = sobra; negativo = quanto falta aparar."""
        return self.janela - self.total


def verificar(entrada: int, max_tokens: int, janela: int = JANELA) -> Orcamento:
    if max_tokens > SAIDA_MAXIMA:
        raise ValueError(f"max_tokens passa do teto de saída ({SAIDA_MAXIMA})")
    return Orcamento(entrada, max_tokens, janela)


def verificar_requisicao(client, mensagens: list[dict], max_tokens: int, *,
                         system: str | None = None) -> Orcamento:
    """Conta a requisição inteira (system + mensagens) ANTES de enviar."""
    extras = {"system": system} if system else {}
    entrada = client.messages.count_tokens(model=MODEL, messages=mensagens, **extras).input_tokens
    return verificar(entrada, max_tokens)


if __name__ == "__main__":
    casos = [(500, 1_024), (900_000, 64_000), (900_000, 128_000), (999_000, 1_024)]
    for entrada, max_tokens in casos:
        o = verificar(entrada, max_tokens)
        print(f"entrada={entrada:>9,} + max_tokens={max_tokens:>7,} = {o.total:>9,}  "
              f"cabe={o.cabe!s:<5} folga={o.folga:>8,}")
    print("\nSe não cabe: aparar/resumir o histórico ANTES (entrada > janela dá 400;"
          " geração que enche a janela termina em model_context_window_exceeded).")
