"""Cliente falso do md04: um "servidor" com roteiro e um cliente que imita o retry do SDK.

- O roteiro tem mensagens (resposta HTTP 200) ou números (status de erro HTTP).
- Os erros são as exceções REAIS do SDK (`anthropic.APIStatusError`...), então o
  classificador de erro (c2) funciona igual com a API de verdade.
- Como o SDK real, o cliente repete sozinho erros transitórios (`max_retries=2` por padrão,
  3 tentativas no total). `with_options(max_retries=0)` desliga, como no SDK.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace

import anthropic
import httpx2

_REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
SDK_REPETE = {408, 409, 429} | set(range(500, 600))  # o que o SDK real repete sozinho


def erro_http(status: int, retry_after: float | None = None) -> anthropic.APIStatusError:
    headers = {"retry-after": str(retry_after)} if retry_after is not None else {}
    resposta = httpx2.Response(status, headers=headers, request=_REQ)
    return anthropic.APIStatusError(f"HTTP {status}", response=resposta, body=None)


def erro_conexao() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(request=_REQ)


def mensagem(texto: str, *, stop_reason: str = "end_turn", entrada: int = 1000, saida: int = 100,
             cache_escrita: int = 0, cache_leitura: int = 0, blocos: list | None = None):
    conteudo = blocos if blocos is not None else ([SimpleNamespace(type="text", text=texto)] if texto else [])
    return SimpleNamespace(
        content=conteudo, stop_reason=stop_reason,
        stop_details=SimpleNamespace(category="policy") if stop_reason == "refusal" else None,
        usage=SimpleNamespace(input_tokens=entrada, output_tokens=saida,
                              cache_creation_input_tokens=cache_escrita,
                              cache_read_input_tokens=cache_leitura),
    )


class Servidor:
    """O lado da API. Conta cada request que chegou (é isso que o rate limit conta)."""

    def __init__(self, roteiro: list):
        self.roteiro = list(roteiro)
        self.requests: list[dict] = []

    def atender(self, kw: dict):
        self.requests.append(copy.deepcopy(kw))
        if not self.roteiro:
            raise AssertionError("o roteiro do Servidor acabou")
        item = self.roteiro.pop(0)
        if callable(item) and not isinstance(item, BaseException):  # "modelo" que reage ao request
            return item(kw)
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, int):
            raise erro_http(item)
        if isinstance(item, tuple):  # (status, retry_after)
            raise erro_http(*item)
        return item


class FakeClient:
    def __init__(self, roteiro_ou_servidor, *, max_retries: int = 2):
        self.servidor = (roteiro_ou_servidor if isinstance(roteiro_ou_servidor, Servidor)
                         else Servidor(roteiro_ou_servidor))
        self.max_retries = max_retries
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def with_options(self, *, max_retries: int) -> "FakeClient":
        return FakeClient(self.servidor, max_retries=max_retries)

    def _create(self, **kw):
        for tentativa in range(self.max_retries + 1):  # o retry ESCONDIDO do SDK
            try:
                return self.servidor.atender(kw)
            except anthropic.APIStatusError as e:
                if e.status_code not in SDK_REPETE or tentativa == self.max_retries:
                    raise
            except anthropic.APIConnectionError:
                if tentativa == self.max_retries:
                    raise
