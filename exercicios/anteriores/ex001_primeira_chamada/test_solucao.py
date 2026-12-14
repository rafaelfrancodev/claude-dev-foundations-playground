"""Testes do exercício 001.

Os testes normais usam um cliente falso (não gastam tokens, não precisam de chave).
O teste marcado com `live` chama a API de verdade: uv run pytest -m live
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from exercicios.anteriores.ex001_primeira_chamada.solucao import (
    contar_tokens,
    perguntar,
    perguntar_em_streaming,
)
from playground import MODEL


def _mensagem(*blocos, stop_reason="end_turn", entrada=12, saida=7):
    return SimpleNamespace(
        content=list(blocos),
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=entrada, output_tokens=saida),
    )


def _texto(t):
    return SimpleNamespace(type="text", text=t)


class FakeStream:
    def __init__(self, pedacos, final):
        self.text_stream = iter(pedacos)
        self._final = final

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self._final


class FakeClient:
    """Imita só a parte do SDK que o exercício usa e guarda os argumentos."""

    def __init__(self, mensagem=None, pedacos=(), tokens=0):
        self.chamadas = []
        outer = self

        class _BetaMessages:
            def create(self, **kw):
                outer.chamadas.append(("create", kw))
                return mensagem

            def stream(self, **kw):
                outer.chamadas.append(("stream", kw))
                return FakeStream(pedacos, mensagem)

        class _Messages:
            def count_tokens(self, **kw):
                outer.chamadas.append(("count_tokens", kw))
                return SimpleNamespace(input_tokens=tokens)

        self.beta = SimpleNamespace(messages=_BetaMessages())
        self.messages = _Messages()


def test_perguntar_monta_a_requisicao_e_le_so_os_blocos_de_texto():
    pensamento = SimpleNamespace(type="thinking", thinking="")
    client = FakeClient(_mensagem(pensamento, _texto("Olá"), _texto(", mundo")))

    r = perguntar(client, "oi", system="seja breve")

    assert r.texto == "Olá, mundo"
    assert (r.input_tokens, r.output_tokens) == (12, 7)
    _, kw = client.chamadas[0]
    assert kw["model"] == MODEL
    assert kw["system"] == "seja breve"
    assert kw["messages"] == [{"role": "user", "content": "oi"}]
    assert kw["fallbacks"] == "default"
    assert "temperature" not in kw  # rejeitado pelos modelos atuais


def test_perguntar_sem_system_nao_envia_o_campo():
    client = FakeClient(_mensagem(_texto("ok")))
    perguntar(client, "oi")
    assert "system" not in client.chamadas[0][1]


@pytest.mark.parametrize(
    ("stop_reason", "recusada", "cortada"),
    [("end_turn", False, False), ("refusal", True, False), ("max_tokens", False, True)],
)
def test_stop_reason(stop_reason, recusada, cortada):
    client = FakeClient(_mensagem(_texto("..."), stop_reason=stop_reason))
    r = perguntar(client, "oi")
    assert (r.recusada, r.cortada) == (recusada, cortada)


def test_streaming_entrega_os_pedacos_na_ordem_e_devolve_a_mensagem_final():
    final = _mensagem(_texto("Olá, mundo"))
    client = FakeClient(final, pedacos=["Olá", ", ", "mundo"])
    recebidos = []

    r = perguntar_em_streaming(client, "oi", recebidos.append)

    assert recebidos == ["Olá", ", ", "mundo"]
    assert r.texto == "Olá, mundo"
    assert client.chamadas[0][0] == "stream"


def test_contar_tokens_usa_o_endpoint_de_contagem():
    client = FakeClient(tokens=42)
    assert contar_tokens(client, "abc") == 42
    nome, kw = client.chamadas[0]
    assert nome == "count_tokens"
    assert kw["messages"] == [{"role": "user", "content": "abc"}]


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY no .env")
def test_live_chamada_real():
    from playground import get_client

    client = get_client()
    assert contar_tokens(client, "Diga apenas: ok") > 0
    r = perguntar(client, "Responda apenas com a palavra: ok", max_tokens=1024)
    assert r.stop_reason == "end_turn"
    assert "ok" in r.texto.lower()
