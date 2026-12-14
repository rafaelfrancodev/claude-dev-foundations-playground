"""(2) Classificar a falha. A pergunta: esperar e mandar O MESMO request de novo pode funcionar?

  sim -> RETRIABLE (429, 500, 502, 503, 504, 529, erro de conexão)
  não -> TERMINAL  (400, 401, 403, 404... e, na dúvida, qualquer desconhecido)
  REFUSAL: chega com HTTP 200 e stop_reason "refusal". Um classificador por status nunca vê.

Rode:  uv run python -m exercicios.md04_resumidor_producao.c2_classificar_erro
"""

from __future__ import annotations

from enum import StrEnum

import anthropic

from .fake import erro_conexao, erro_http, mensagem


class Classe(StrEnum):
    OK = "ok"
    RETRIABLE = "retriable"
    TERMINAL = "terminal"
    REFUSAL = "refusal"


TERMINAIS = {400, 401, 403, 404}
RETRIABLES = {429, 500, 502, 503, 504, 529}

O_QUE_FAZER = {
    Classe.OK: "usar a resposta",
    Classe.RETRIABLE: "backoff com jitter, respeitar retry-after, com limite de tentativas",
    Classe.TERMINAL: "falhar rápido: corrigir a entrada, a credencial ou o endpoint; repetir não adianta",
    Classe.REFUSAL: "não usar como saída; registrar stop_details; não repetir igual (fallback de modelo)",
}


def classificar_status(status: int) -> Classe:
    if status in RETRIABLES:
        return Classe.RETRIABLE
    # Na dúvida, terminal: falha alto e é consertado. Retriable errado martela o serviço.
    return Classe.TERMINAL


def classificar(resultado) -> Classe:
    """Aceita a exceção do SDK OU a mensagem devolvida (HTTP 200)."""
    if isinstance(resultado, anthropic.APIStatusError):
        return classificar_status(resultado.status_code)
    if isinstance(resultado, anthropic.APIConnectionError):  # rede/timeout: transitório
        return Classe.RETRIABLE
    if isinstance(resultado, BaseException):
        return Classe.TERMINAL
    if resultado.stop_reason == "refusal":
        return Classe.REFUSAL
    return Classe.OK


def retry_after(erro) -> float | None:
    """O header manda: quando vem, é o tempo de espera oficial."""
    if isinstance(erro, anthropic.APIStatusError):
        valor = erro.response.headers.get("retry-after")
        return float(valor) if valor else None
    return None


if __name__ == "__main__":
    casos = [erro_http(s) for s in (400, 401, 403, 404, 429, 500, 502, 503, 504, 529, 418)]
    casos += [erro_conexao(), mensagem("ok"), mensagem("", stop_reason="refusal")]
    for c in casos:
        nome = f"HTTP {c.status_code}" if isinstance(c, anthropic.APIStatusError) else (
            "conexão caiu" if isinstance(c, Exception) else f"HTTP 200 / {c.stop_reason}")
        classe = classificar(c)
        print(f"{nome:<22} {classe:<10} {O_QUE_FAZER[classe]}")
