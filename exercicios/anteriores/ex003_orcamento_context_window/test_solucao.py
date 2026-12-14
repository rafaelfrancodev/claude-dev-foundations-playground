"""Testes do exercício 003.

Os testes normais usam um contador falso (não gastam nada, não precisam de chave).
O teste `live` usa o count_tokens real: uv run pytest -m live
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from exercicios.anteriores.ex003_orcamento_context_window.solucao import (
    JANELA,
    aparar_historico,
    contador_da_api,
    verificar_orcamento,
)
from playground import MODEL


def _contador_por_mensagem(custo: int = 100):
    """Contador falso: cada mensagem vale `custo` tokens. Guarda as listas medidas."""
    medidas = []

    def contar(mensagens):
        medidas.append(list(mensagens))
        return custo * len(mensagens)

    contar.medidas = medidas
    return contar


def _historico(turnos: int):
    msgs = []
    for i in range(turnos):
        msgs.append({"role": "user", "content": f"u{i}"})
        msgs.append({"role": "assistant", "content": f"a{i}"})
    msgs.append({"role": "user", "content": "atual"})
    return msgs


# --- verificar_orcamento ---------------------------------------------------------


def test_a_janela_padrao_e_1M():
    assert JANELA == 1_000_000


def test_cabe_quando_entrada_mais_saida_nao_passa_da_janela():
    orc = verificar_orcamento(872_000, 128_000)
    assert orc.total == JANELA
    assert orc.cabe and orc.excesso == 0


def test_nao_cabe_por_causa_da_saida_reservada():
    # A entrada sozinha cabe (a API nem daria 400), mas a saída reservada estoura:
    # a geração poderia parar com model_context_window_exceeded.
    orc = verificar_orcamento(950_000, 64_000)
    assert orc.entrada < JANELA
    assert not orc.cabe
    assert orc.excesso == 14_000


@pytest.mark.parametrize(("entrada", "max_tokens"), [(-1, 10), (10, 0), (10, 128_001)])
def test_valores_invalidos(entrada, max_tokens):
    with pytest.raises(ValueError):
        verificar_orcamento(entrada, max_tokens)


# --- aparar_historico ------------------------------------------------------------


def test_se_ja_cabe_nao_mexe_e_conta_uma_vez_so():
    msgs = _historico(3)
    contar = _contador_por_mensagem()
    aparado, orc = aparar_historico(msgs, contar, max_tokens=100, janela=10_000)
    assert aparado == msgs
    assert orc.cabe
    assert len(contar.medidas) == 1


def test_remove_os_turnos_mais_antigos_ate_caber():
    msgs = _historico(5)  # 11 mensagens = 1100 tokens
    contar = _contador_por_mensagem()
    aparado, orc = aparar_historico(msgs, contar, max_tokens=100, janela=600)

    # 5 mensagens * 100 + 100 de saída = 600: o máximo que cabe começando em user.
    assert [m["content"] for m in aparado] == ["u3", "a3", "u4", "a4", "atual"]
    assert orc.total == 600 and orc.cabe
    assert msgs[-1] == aparado[-1]  # a pergunta atual nunca sai


def test_o_historico_aparado_sempre_comeca_com_user():
    msgs = _historico(4)  # u0 a0 u1 a1 u2 a2 u3 a3 atual
    # Cabem 6 mensagens (600 + 100 = 700), mas as 6 últimas começariam em "a1"
    # (assistant). Então sai mais uma e ficam 5, começando em "u2".
    aparado, orc = aparar_historico(msgs, _contador_por_mensagem(), max_tokens=100, janela=700)
    assert [m["content"] for m in aparado] == ["u2", "a2", "u3", "a3", "atual"]
    assert orc.total == 600


def test_nao_deixa_tool_result_orfao_no_comeco():
    msgs = [
        {"role": "user", "content": "velho"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "x", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "r"}]},
        {"role": "assistant", "content": "resposta da tool"},
        {"role": "user", "content": "atual"},
    ]
    aparado, _ = aparar_historico(msgs, _contador_por_mensagem(), max_tokens=100, janela=400)
    # Tirar só "velho" deixaria um assistant/tool_result na frente: sai tudo até "atual".
    assert aparado == [{"role": "user", "content": "atual"}]


def test_erro_quando_nem_a_ultima_mensagem_cabe():
    with pytest.raises(ValueError, match="Nem o último turno cabe"):
        aparar_historico(_historico(2), _contador_por_mensagem(1_000), max_tokens=100, janela=500)


def test_nao_altera_a_lista_original():
    msgs = _historico(5)
    copia = list(msgs)
    aparar_historico(msgs, _contador_por_mensagem(), max_tokens=100, janela=400)
    assert msgs == copia


# --- contador_da_api -------------------------------------------------------------


def test_contador_da_api_manda_system_e_tools_no_count_tokens():
    chamadas = []

    def count_tokens(**kw):
        chamadas.append(kw)
        return SimpleNamespace(input_tokens=321)

    client = SimpleNamespace(messages=SimpleNamespace(count_tokens=count_tokens))
    tools = [{"name": "x", "input_schema": {"type": "object"}}]
    contar = contador_da_api(client, system="sys", tools=tools)

    assert contar([{"role": "user", "content": "oi"}]) == 321
    kw = chamadas[0]
    assert kw["model"] == MODEL
    assert kw["system"] == "sys"  # system e tools também ocupam a janela
    assert kw["tools"] == tools


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY no .env")
def test_live_apara_com_count_tokens_real():
    from playground import get_client

    contar = contador_da_api(get_client())
    msgs = []
    for i in range(4):
        msgs.append({"role": "user", "content": f"Pergunta {i}: " + "texto " * 100})
        msgs.append({"role": "assistant", "content": f"Resposta {i}: " + "texto " * 100})
    msgs.append({"role": "user", "content": "Pergunta atual"})

    inteiro = contar(msgs)
    janela = inteiro // 2 + 100
    aparado, orc = aparar_historico(msgs, contar, max_tokens=100, janela=janela)

    assert orc.cabe
    assert len(aparado) < len(msgs)
    assert aparado[0]["role"] == "user" and aparado[-1] == msgs[-1]
