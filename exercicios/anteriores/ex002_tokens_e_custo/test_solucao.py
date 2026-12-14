"""Testes do exercício 002. Offline por padrão; o teste `live` usa count_tokens de verdade."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from exercicios.anteriores.ex002_tokens_e_custo.solucao import (
    PRECOS,
    TEXTOS_DE_EXEMPLO,
    contar_tokens,
    custo_em_dolar,
    estimar_nos_4_tiers,
    medir,
)


class FakeClient:
    """count_tokens falso: devolve uma contagem diferente por modelo e grava as chamadas."""

    def __init__(self, tokens_por_modelo: dict[str, int]):
        self.chamadas = []
        outer = self

        class _Messages:
            def count_tokens(self, **kw):
                outer.chamadas.append(kw)
                return SimpleNamespace(input_tokens=tokens_por_modelo[kw["model"]])

        self.messages = _Messages()


def test_contar_tokens_envia_o_modelo_e_o_texto():
    client = FakeClient({"claude-opus-5-5": 17})
    assert contar_tokens(client, "olá", "claude-opus-5-5") == 17
    assert client.chamadas == [
        {"model": "claude-opus-5-5", "messages": [{"role": "user", "content": "olá"}]}
    ]


@pytest.mark.parametrize(
    ("modelo", "esperado"),
    [
        # 1M de entrada + 1M de saída = preço de entrada + preço de saída
        ("claude-sonnet-5-5", 2.00 + 10.00),
        ("claude-opus-5-5", 4.00 + 20.00),
        ("claude-fable-5-2", 8.00 + 40.00),
    ],
)
def test_custo_um_milhao_de_cada(modelo, esperado):
    assert custo_em_dolar(modelo, 1_000_000, 1_000_000) == pytest.approx(esperado)


def test_saida_custa_5x_a_entrada():
    for modelo in PRECOS:
        assert custo_em_dolar(modelo, 0, 1000) == pytest.approx(5 * custo_em_dolar(modelo, 1000, 0))


def test_haiku_muda_de_faixa_acima_de_100k_tokens_de_entrada():
    no_limite = custo_em_dolar("claude-haiku-5-5", 100_000, 0)
    acima = custo_em_dolar("claude-haiku-5-5", 100_001, 0)
    assert no_limite == pytest.approx(100_000 / 1e6 * 0.10)
    assert acima == pytest.approx(100_001 / 1e6 * 0.50)  # a chamada inteira fica mais cara


def test_modelo_desconhecido_da_erro():
    with pytest.raises(ValueError):
        custo_em_dolar("gpt-qualquer", 10, 10)


def test_estimar_conta_em_cada_modelo_em_vez_de_reaproveitar():
    contagens = {"claude-haiku-5-5": 120, "claude-sonnet-5-5": 130,
                 "claude-opus-5-5": 130, "claude-fable-5-2": 130}
    client = FakeClient(contagens)

    estimativas = estimar_nos_4_tiers(client, "prompt", tokens_saida=100, chamadas=1000)

    assert [c["model"] for c in client.chamadas] == list(PRECOS)
    assert {e.modelo: e.tokens_entrada for e in estimativas} == contagens
    custos = [e.custo for e in estimativas]
    assert custos == sorted(custos)  # haiku < sonnet < opus < fable
    opus = next(e for e in estimativas if e.modelo == "claude-opus-5-5")
    assert opus.custo == pytest.approx(1000 * (130 * 4 + 100 * 20) / 1e6)


def test_medir_mostra_tres_unidades_diferentes():
    u = medir("Não é possível", tokens=6)
    assert (u.caracteres, u.palavras, u.tokens) == (14, 3, 6)
    assert u.caracteres_por_token == pytest.approx(14 / 6)
    assert u.tokens_por_palavra == pytest.approx(2.0)


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY no .env")
def test_live_token_nao_e_palavra_nem_caractere():
    from playground import get_client

    client = get_client()
    proporcoes = []
    for texto in TEXTOS_DE_EXEMPLO.values():
        u = medir(texto, contar_tokens(client, texto, "claude-opus-5-5"))
        assert u.tokens != u.palavras
        assert u.tokens != u.caracteres
        proporcoes.append(u.caracteres_por_token)
    # Se a proporção fosse fixa, dava para estimar sem a API. Não é.
    assert max(proporcoes) - min(proporcoes) > 0.5
