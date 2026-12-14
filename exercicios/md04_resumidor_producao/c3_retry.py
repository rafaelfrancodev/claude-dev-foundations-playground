"""(3) Retry com exponential backoff, jitter, retry-after e limite de tentativas.

E o detalhe que a prova adora: o SDK JÁ faz retry (2 por padrão = 3 tentativas). Um loop seu
de 5 tentativas em volta dele vira até 15 requests. Escolha UM dono:
  - ou deixa o SDK cuidar do transitório (sem loop seu),
  - ou zera o dele (`client.with_options(max_retries=0)`) e assume tudo.

Rode:  uv run python -m exercicios.md04_resumidor_producao.c3_retry
"""

from __future__ import annotations

import random
import time
from typing import Callable

from playground import FALLBACK, MODEL

from .c2_classificar_erro import Classe, classificar, retry_after
from .fake import FakeClient, mensagem


class RetryEsgotado(Exception):
    pass


class Recusado(Exception):
    pass


def espera(tentativa: int, *, base: float = 1.0, teto: float = 30.0,
           aleatorio: Callable[[], float] = random.random) -> float:
    """Exponential backoff com teto + jitter (o jitter espalha os clientes que falharam juntos)."""
    return min(teto, base * 2 ** tentativa) + aleatorio()


def chamar_com_retry(fazer_chamada: Callable[[], object], *, max_tentativas: int = 4,
                     dormir: Callable[[float], None] = time.sleep,
                     aleatorio: Callable[[], float] = random.random):
    for tentativa in range(max_tentativas):
        try:
            resposta = fazer_chamada()
        except Exception as erro:
            if classificar(erro) is not Classe.RETRIABLE:
                raise  # terminal: falha rápido, repetir só gasta budget e esconde a causa
            if tentativa == max_tentativas - 1:
                raise RetryEsgotado(f"{max_tentativas} tentativas") from erro
            dormir(retry_after(erro) or espera(tentativa, aleatorio=aleatorio))
            continue
        if classificar(resposta) is Classe.REFUSAL:
            raise Recusado(getattr(resposta.stop_details, "category", None))  # HTTP 200, mas não é saída
        return resposta
    raise RetryEsgotado(f"{max_tentativas} tentativas")


def resumir(client, documento: str, **kw):
    """Dono único do retry: o NOSSO loop. O do SDK é zerado."""
    sem_retry_do_sdk = client.with_options(max_retries=0)
    return chamar_com_retry(lambda: sem_retry_do_sdk.beta.messages.create(
        model=MODEL, max_tokens=1024, **FALLBACK,
        messages=[{"role": "user", "content": f"<documento>{documento}</documento>\nResuma em 2 frases."}],
    ), **kw)


if __name__ == "__main__":
    esperas: list[float] = []
    client = FakeClient([(429, 7), 529, 503, mensagem("Resumo pronto.")])
    resposta = resumir(client, "texto", dormir=esperas.append, aleatorio=lambda: 0.5)
    print(f"resposta depois de {len(client.servidor.requests)} requests; esperas = {esperas}")
    print("  (7.0 veio do retry-after; 2.5 e 4.5 são 2^n + jitter)\n")

    for nome, cli in (("loop próprio + retry do SDK", FakeClient([529] * 50)),
                      ("loop próprio, SDK zerado  ", FakeClient([529] * 50).with_options(max_retries=0))):
        try:
            chamar_com_retry(lambda: cli.beta.messages.create(model=MODEL, max_tokens=10, messages=[]),
                             max_tentativas=5, dormir=lambda s: None)
        except RetryEsgotado:
            print(f"{nome}: {len(cli.servidor.requests)} requests chegaram ao servidor")
