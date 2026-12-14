"""Testes do exercício 004.

Os testes normais usam um cliente falso (não gastam tokens, não precisam de chave).
Os testes `live` chamam a API de verdade: uv run pytest -m live
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import anthropic
import httpx2 as httpx  # o SDK anthropic 2.x usa httpx2
import pytest

from exercicios.anteriores.ex004_tratar_stop_reason.solucao import (
    Desfecho,
    classificar_resposta,
    eh_entrada_grande_demais,
    perguntar,
)
from playground import MODEL


def _texto(t):
    return SimpleNamespace(type="text", text=t)


def _mensagem(stop_reason, *blocos, stop_details=None):
    return SimpleNamespace(content=list(blocos), stop_reason=stop_reason, stop_details=stop_details)


def _erro_400(mensagem):
    resposta = httpx.Response(400, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    corpo = {"type": "error", "error": {"type": "invalid_request_error", "message": mensagem}}
    return anthropic.BadRequestError(mensagem, response=resposta, body=corpo)


class FakeClient:
    """Imita client.beta.messages.create: devolve uma mensagem ou levanta um erro."""

    def __init__(self, devolve=None, levanta=None):
        self.chamadas = []
        outer = self

        class _Messages:
            def create(self, **kw):
                outer.chamadas.append(kw)
                if levanta:
                    raise levanta
                return devolve

        self.beta = SimpleNamespace(messages=_Messages())


MSGS = [{"role": "user", "content": "oi"}]


# --- HTTP 200: decidir pelo stop_reason ------------------------------------------


@pytest.mark.parametrize(
    ("stop_reason", "desfecho", "utilizavel"),
    [
        ("end_turn", Desfecho.COMPLETA, True),
        ("max_tokens", Desfecho.CORTADA_MAX_TOKENS, False),
        ("model_context_window_exceeded", Desfecho.CORTADA_JANELA, False),
        ("refusal", Desfecho.RECUSADA, False),
        ("tool_use", Desfecho.OUTRO, False),
    ],
)
def test_cada_stop_reason_vira_um_desfecho(stop_reason, desfecho, utilizavel):
    r = classificar_resposta(_mensagem(stop_reason, _texto("abc")))
    assert r.desfecho is desfecho
    assert r.utilizavel is utilizavel
    assert r.stop_reason == stop_reason


def test_max_tokens_e_janela_sao_casos_diferentes_com_acoes_diferentes():
    max_tok = classificar_resposta(_mensagem("max_tokens", _texto("1, 2, 3")))
    janela = classificar_resposta(_mensagem("model_context_window_exceeded", _texto("1, 2, 3")))
    assert max_tok.desfecho is not janela.desfecho
    assert "max_tokens" in max_tok.acao
    assert "histórico" in janela.acao
    # Nos dois a resposta é válida, só que cortada: o texto parcial vem junto.
    assert max_tok.texto == janela.texto == "1, 2, 3"


def test_le_so_os_blocos_de_texto():
    pensamento = SimpleNamespace(type="thinking", thinking="")
    r = classificar_resposta(_mensagem("end_turn", pensamento, _texto("Olá"), _texto("!")))
    assert r.texto == "Olá!"


def test_recusa_nao_devolve_texto_e_traz_a_categoria():
    detalhes = SimpleNamespace(type="refusal", category="cyber")
    r = classificar_resposta(_mensagem("refusal", _texto("parcial..."), stop_details=detalhes))
    assert r.desfecho is Desfecho.RECUSADA
    assert r.texto == ""  # texto parcial de uma recusa não é saída válida
    assert r.categoria_recusa == "cyber"
    assert "fallback" in r.acao


def test_recusa_sem_stop_details():
    r = classificar_resposta(_mensagem("refusal"))
    assert r.categoria_recusa is None


# --- HTTP 400: a entrada não coube -----------------------------------------------


def test_reconhece_o_400_de_prompt_grande_demais():
    assert eh_entrada_grande_demais(_erro_400("prompt is too long: 1000500 tokens > 1000000 maximum"))
    assert not eh_entrada_grande_demais(_erro_400("max_tokens: Field required"))


def test_perguntar_transforma_o_400_de_janela_em_resultado():
    client = FakeClient(levanta=_erro_400("prompt is too long: 1000500 tokens > 1000000 maximum"))
    r = perguntar(client, MSGS)
    assert r.desfecho is Desfecho.ENTRADA_GRANDE_DEMAIS
    assert r.stop_reason is None  # nada foi gerado: não existe stop_reason
    assert "1000500" in r.detalhe
    assert len(client.chamadas) == 1  # sem retry: repetir igual daria o mesmo 400


def test_outro_400_sobe_como_excecao():
    client = FakeClient(levanta=_erro_400("temperature: not supported"))
    with pytest.raises(anthropic.BadRequestError):
        perguntar(client, MSGS)


def test_perguntar_monta_a_requisicao():
    client = FakeClient(devolve=_mensagem("end_turn", _texto("ok")))
    r = perguntar(client, MSGS, max_tokens=500)
    assert r.utilizavel
    kw = client.chamadas[0]
    assert kw["model"] == MODEL
    assert kw["max_tokens"] == 500
    assert kw["messages"] == MSGS
    assert kw["fallbacks"] == "default"


# --- live ------------------------------------------------------------------------

sem_chave = pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY no .env")


@pytest.mark.live
@sem_chave
def test_live_end_turn():
    from playground import get_client

    r = perguntar(get_client(), [{"role": "user", "content": "Responda apenas: ok"}], max_tokens=1024)
    assert r.desfecho is Desfecho.COMPLETA


@pytest.mark.live
@sem_chave
def test_live_max_tokens():
    from playground import get_client

    pedido = [{"role": "user", "content": "Liste os números de 1 a 300, separados por vírgula."}]
    r = perguntar(get_client(), pedido, max_tokens=30)
    assert r.desfecho is Desfecho.CORTADA_MAX_TOKENS
