"""Exercício 004: tratar stop_reason e o 400 de entrada maior que a janela.

Ideia: toda chamada termina em um destes desfechos, e cada um pede uma ação diferente.

    HTTP 200 + end_turn                        -> resposta completa, pode usar
    HTTP 200 + max_tokens                      -> cortada pelo SEU limite de saída
    HTTP 200 + model_context_window_exceeded   -> cortada porque a JANELA encheu
    HTTP 200 + refusal                         -> recusa: não é saída válida
    HTTP 400 "prompt is too long"              -> a entrada nem coube: nada foi gerado

Rode de verdade (gasta poucos tokens):
    uv run python -m exercicios.anteriores.ex004_tratar_stop_reason.solucao
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import anthropic

from playground import FALLBACK, MODEL, get_client, texto_da_resposta


class Desfecho(StrEnum):
    COMPLETA = "completa"
    CORTADA_MAX_TOKENS = "cortada_max_tokens"
    CORTADA_JANELA = "cortada_janela"
    RECUSADA = "recusada"
    ENTRADA_GRANDE_DEMAIS = "entrada_grande_demais"
    OUTRO = "outro"  # tool_use, pause_turn, stop_sequence... ficam para outros exercícios


# O que a aplicação deve fazer em cada caso. É isso que a prova cobra.
ACAO = {
    Desfecho.COMPLETA: "usar a resposta",
    Desfecho.CORTADA_MAX_TOKENS: "aumentar max_tokens ou pedir continuação",
    Desfecho.CORTADA_JANELA: "aparar ou resumir o histórico antes da próxima chamada",
    Desfecho.RECUSADA: "registrar, não usar como saída; tentar outro modelo (fallback)",
    Desfecho.ENTRADA_GRANDE_DEMAIS: "aparar ou resumir a entrada; repetir igual dá o mesmo 400",
    Desfecho.OUTRO: "tratar conforme o stop_reason",
}

_POR_STOP_REASON = {
    "end_turn": Desfecho.COMPLETA,
    "max_tokens": Desfecho.CORTADA_MAX_TOKENS,
    "model_context_window_exceeded": Desfecho.CORTADA_JANELA,
    "refusal": Desfecho.RECUSADA,
}


@dataclass(frozen=True)
class Resultado:
    desfecho: Desfecho
    texto: str = ""
    stop_reason: str | None = None
    categoria_recusa: str | None = None  # vem de stop_details, só em refusal
    detalhe: str = ""

    @property
    def acao(self) -> str:
        return ACAO[self.desfecho]

    @property
    def utilizavel(self) -> bool:
        """Só end_turn é saída inteira. Cortada é parcial; recusa e 400 não são saída."""
        return self.desfecho is Desfecho.COMPLETA


def classificar_resposta(msg) -> Resultado:
    """Lê o stop_reason ANTES do conteúdo e decide o desfecho de uma resposta HTTP 200."""
    desfecho = _POR_STOP_REASON.get(msg.stop_reason, Desfecho.OUTRO)

    if desfecho is Desfecho.RECUSADA:
        # Pode haver texto parcial antes da recusa: não devolvemos, para ninguém usá-lo.
        detalhes = getattr(msg, "stop_details", None)
        return Resultado(
            desfecho,
            stop_reason=msg.stop_reason,
            categoria_recusa=getattr(detalhes, "category", None),
        )

    return Resultado(desfecho, texto=texto_da_resposta(msg), stop_reason=msg.stop_reason)


def eh_entrada_grande_demais(erro: anthropic.BadRequestError) -> bool:
    """O 400 de 'prompt is too long' é um invalid_request_error com essa mensagem."""
    corpo = erro.body if isinstance(erro.body, dict) else {}
    info = corpo.get("error") or {}
    mensagem = info.get("message") or str(erro)
    return "prompt is too long" in mensagem.lower()


def perguntar(client, mensagens: list[dict], *, max_tokens: int = 16000) -> Resultado:
    """Faz a chamada e devolve sempre um Resultado, inclusive no 400 de janela.

    Outros 400 (parâmetro inválido etc.) sobem: são bug do código, e o certo é falhar
    rápido, sem retry.
    """
    try:
        msg = client.beta.messages.create(
            model=MODEL, max_tokens=max_tokens, messages=mensagens, **FALLBACK
        )
    except anthropic.BadRequestError as erro:
        if eh_entrada_grande_demais(erro):
            return Resultado(Desfecho.ENTRADA_GRANDE_DEMAIS, detalhe=str(erro))
        raise
    return classificar_resposta(msg)


if __name__ == "__main__":
    client = get_client()
    casos = [
        ("normal", "Em uma frase: o que é stop_reason?", 4000),
        ("max_tokens baixo", "Liste os números de 1 a 300, separados por vírgula.", 30),
    ]
    for nome, pergunta, limite in casos:
        r = perguntar(client, [{"role": "user", "content": pergunta}], max_tokens=limite)
        print(f"[{nome}] stop_reason={r.stop_reason} -> {r.desfecho} | ação: {r.acao}")
        print(f"   texto: {r.texto[:80]!r}\n")
