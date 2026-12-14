"""Exercício 001: primeira chamada ao Claude, streaming e contagem de tokens.

Rode de verdade (gasta poucos tokens):
    uv run python -m exercicios.anteriores.ex001_primeira_chamada.solucao
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from playground import FALLBACK, MODEL, get_client, texto_da_resposta


@dataclass
class Resposta:
    texto: str
    stop_reason: str | None
    input_tokens: int
    output_tokens: int

    @property
    def recusada(self) -> bool:
        return self.stop_reason == "refusal"

    @property
    def cortada(self) -> bool:
        """True quando bateu em max_tokens: a resposta veio pela metade."""
        return self.stop_reason == "max_tokens"


def _para_resposta(msg) -> Resposta:
    return Resposta(
        texto=texto_da_resposta(msg),
        stop_reason=msg.stop_reason,
        input_tokens=msg.usage.input_tokens,
        output_tokens=msg.usage.output_tokens,
    )


def perguntar(client, pergunta: str, *, system: str | None = None, max_tokens: int = 16000) -> Resposta:
    """Uma chamada simples à Messages API (sem streaming)."""
    kwargs = {"system": system} if system else {}
    msg = client.beta.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": pergunta}],
        **FALLBACK,
        **kwargs,
    )
    return _para_resposta(msg)


def perguntar_em_streaming(
    client, pergunta: str, ao_receber: Callable[[str], None], *, max_tokens: int = 64000
) -> Resposta:
    """Mesma chamada, mas recebendo o texto aos pedaços (SSE)."""
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": pergunta}],
        **FALLBACK,
    ) as stream:
        for pedaco in stream.text_stream:
            ao_receber(pedaco)
        return _para_resposta(stream.get_final_message())


def contar_tokens(client, texto: str) -> int:
    """Quantos tokens de entrada a mensagem custaria, sem gerar resposta."""
    resultado = client.messages.count_tokens(
        model=MODEL,
        messages=[{"role": "user", "content": texto}],
    )
    return resultado.input_tokens


if __name__ == "__main__":
    client = get_client()
    pergunta = "Em uma frase: o que é um token para um LLM?"
    print(f"Tokens de entrada: {contar_tokens(client, pergunta)}\n")
    r = perguntar_em_streaming(client, pergunta, lambda t: print(t, end="", flush=True))
    print(f"\n\nstop_reason={r.stop_reason} | in={r.input_tokens} out={r.output_tokens}")
