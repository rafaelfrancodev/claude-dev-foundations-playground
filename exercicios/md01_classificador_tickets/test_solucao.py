"""Testes do mini-projeto (um bloco por arquivo de conceito).

Offline com o cliente falso de `fake.py`. O teste `live` chama a API real:
    uv run pytest -m live exercicios/md01_classificador_tickets
"""

from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import pytest

from exercicios.md01_classificador_tickets import (
    c1_tokens_custo as c1,
    c2_context_window as c2,
    c3_stop_reason as c3,
    c4_non_determinism as c4,
    c5_eval as c5,
    c6_thinking_effort as c6,
    c7_shots as c7,
    c8_formas_de_chamar as c8,
)
from exercicios.md01_classificador_tickets.fake import FakeAsyncClient, FakeClient, mensagem
from playground import MODEL


# (1) tokens e custo --------------------------------------------------------------
def test_c1_conta_em_cada_modelo_e_nao_reaproveita_contagem():
    client = FakeClient()
    estimativas = c1.estimar_nos_4_tiers(client, "Fui cobrado duas vezes.", saida=10)
    modelos_contados = [kw["model"] for nome, kw in client.chamadas if nome == "count_tokens"]
    assert modelos_contados == list(c1.PRECOS)  # uma contagem POR modelo
    custos = [e.custo_total for e in estimativas]
    assert custos == sorted(custos)  # Haiku < Sonnet < Opus < Fable


def test_c1_custo_saida_cara_faixa_do_haiku_e_desconto_de_batch():
    assert c1.custo_em_dolar("claude-opus-5-5", 1_000_000, 0) == 4.0
    assert c1.custo_em_dolar("claude-opus-5-5", 0, 1_000_000) == 20.0
    assert c1.custo_em_dolar("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)  # 0.50/MTok
    assert c1.custo_em_dolar("claude-opus-5-5", 1_000_000, 0, batch=True) == 2.0


# (2) context window --------------------------------------------------------------
def test_c2_a_janela_inclui_a_saida():
    assert c2.verificar(900_000, 64_000).cabe
    o = c2.verificar(999_000, 1_024)  # a entrada sozinha caberia: a saída é que estoura
    assert not o.cabe and o.folga == -24


def test_c2_max_tokens_acima_do_teto_de_saida():
    with pytest.raises(ValueError):
        c2.verificar(10, c2.SAIDA_MAXIMA + 1)


def test_c2_verificar_requisicao_conta_system_junto():
    client = FakeClient()
    msgs = [{"role": "user", "content": "oi"}]
    sem = c2.verificar_requisicao(client, msgs, 100).entrada
    com = c2.verificar_requisicao(client, msgs, 100, system="x" * 400).entrada
    assert com > sem


# (3) stop_reason -----------------------------------------------------------------
@pytest.mark.parametrize("motivo", ["max_tokens", "model_context_window_exceeded", "refusal"])
def test_c3_so_end_turn_e_utilizavel_e_parcial_nunca_vaza(motivo):
    t = c3.classificar(FakeClient(stop_reason=motivo), "Fui cobrado duas vezes.")
    assert not t.utilizavel and t.texto == ""
    assert t.acao == c3.ACOES[motivo]


def test_c3_end_turn_le_so_blocos_de_texto():
    msg = mensagem('{"category": "bug"}')
    msg.content.insert(0, SimpleNamespace(type="thinking", thinking=""))
    t = c3.tratar(msg)
    assert t.utilizavel and t.texto == '{"category": "bug"}'


def test_c3_stop_reason_desconhecido_nao_quebra():
    assert "tool_use" in c3.tratar(mensagem("", stop_reason="tool_use")).acao


# (4) non-determinism -------------------------------------------------------------
def test_c4_teste_de_texto_exato_e_fragil_e_o_de_propriedade_e_estavel():
    client = FakeClient(seed=1)
    textos = [c4.classificar_texto(client, "Fui cobrado duas vezes.") for _ in range(10)]
    assert len(set(textos)) > 1                                  # mesma entrada, saídas diferentes
    assert not all(c4.teste_fragil(t, "billing") for t in textos)  # o frágil falha à toa
    assert all(c4.problemas_de_estrutura(t) == [] for t in textos)  # a propriedade sempre vale


@pytest.mark.parametrize(("texto", "problema"), [
    ("É billing.", "não é JSON"),
    ('{"cat": "billing"}', "falta o campo category"),
    ('{"category": "Billing"}', "category fora da faixa: 'Billing'"),
])
def test_c4_propriedades_pegam_erro_de_estrutura(texto, problema):
    assert c4.problemas_de_estrutura(texto) == [problema]


# (5) eval ------------------------------------------------------------------------
def test_c5_judge_e_outra_chamada_com_rubrica():
    client = FakeClient()
    assert c5.judge(client, "Fui cobrado duas vezes.", '{"category": "billing"}')
    assert not c5.judge(client, "Fui cobrado duas vezes.", '{"category": "bug"}')
    assert "<rubrica>" in client.chamadas[0][1]["messages"][0]["content"]


def test_c5_judge_pega_o_que_o_code_check_deixa_passar(monkeypatch):
    # Resposta com estrutura perfeita e categoria errada: só o judge reprova.
    monkeypatch.setattr(c5, "classificar_texto", lambda *a: '{"category": "other"}')
    rel = c5.rodar_eval(FakeClient(), ["Fui cobrado duas vezes."], n_exemplos=3)
    assert rel.nota == 0 and rel.falhas[0][1] == "judge: FAIL"


def test_c5_multishot_passa_e_zeroshot_reprova():
    client = FakeClient(seed=1)
    multi = c5.rodar_eval(client, c5.CASOS, n_exemplos=3)
    zero = c5.rodar_eval(client, c5.CASOS, n_exemplos=0)
    assert multi.nota == 1.0
    assert zero.nota < c5.BARRA
    assert any(m.startswith("estrutura") for _, m in zero.falhas)


@pytest.mark.parametrize(("nota", "baseline", "comeca"), [
    (0.95, None, "aprovar"),
    (0.85, None, "reprovar: 85% abaixo"),
    (0.92, 0.96, "reprovar: regrediu"),   # passa da barra, mas piora a versão atual
    (0.96, 0.92, "aprovar"),
])
def test_c5_barra_e_baseline(nota, baseline, comeca):
    assert c5.decidir(nota, baseline).startswith(comeca)


# (6) adaptive thinking + effort --------------------------------------------------
def test_c6_request_enviado_tem_adaptive_e_effort_e_nada_proibido():
    client = FakeClient()
    c6.classificar_com_effort(client, "A tela trava.", effort="low")
    _, kw = client.chamadas[0]
    assert kw["thinking"] == {"type": "adaptive"}
    assert kw["output_config"] == {"effort": "low"}
    assert not set(c6.PARAMETROS_PROIBIDOS) & set(kw)
    assert "budget_tokens" not in kw["thinking"]


@pytest.mark.parametrize("extra", [
    {"temperature": 0}, {"top_p": 0.9}, {"top_k": 5},
    {"thinking": {"type": "enabled", "budget_tokens": 2000}},
    {"thinking": {"type": "disabled"}},
    {"output_config": {"effort": "turbo"}},
])
def test_c6_validacao_barra_antes_de_enviar(extra):
    with pytest.raises(ValueError):
        c6.validar_request({**c6.montar_request("x"), **extra})


# (7) shots -----------------------------------------------------------------------
def test_c7_so_a_quantidade_de_exemplos_muda():
    zero, one, multi = (c7.montar_prompt("T", n) for n in (0, 1, 3))
    assert "<example>" not in zero
    assert one.count("<example>") == 1 and multi.count("<example>") == 3
    for p in (zero, one, multi):
        assert p.startswith(c7.INSTRUCAO) and p.endswith('Ticket: "T"')


def test_c7_exemplo_custa_tokens_em_toda_chamada():
    t = c7.comparar_tokens(FakeClient(), "Fui cobrado duas vezes.")
    assert t["zero-shot"] < t["one-shot"] < t["multi-shot"]


# (8) sync, streaming, async e batch ----------------------------------------------
def test_c8_as_quatro_formas_mandam_os_mesmos_parametros():
    client, aclient = FakeClient(), FakeAsyncClient()
    c8.sync(client, "T")
    c8.streaming(client, "T", lambda p: None)
    asyncio.run(c8.async_varios(aclient, ["T"]))
    c8.enviar_batch(client, {"a": "T"})
    enviados = [kw for _, kw in client.chamadas[:2]] + [aclient.chamadas[0][1]]
    enviados.append(client.chamadas[2][1]["requests"][0]["params"])
    for kw in enviados:
        assert {k: kw[k] for k in ("model", "max_tokens", "messages")} == c8.params("T")


def test_c8_streaming_entrega_pedacos_que_somam_o_texto_final():
    pedacos = []
    final = c8.streaming(FakeClient(), "Fui cobrado.", pedacos.append)
    assert len(pedacos) > 1 and "".join(pedacos) == final


def test_c8_async_preserva_a_ordem_dos_tickets():
    tickets = ["Fui cobrado.", "O app trava.", "Abrem no feriado?"]
    saida = asyncio.run(c8.async_varios(FakeAsyncClient(), tickets))
    assert [c4.problemas_de_estrutura(s) for s in saida] == [[], [], []]
    assert ["billing" in saida[0], "bug" in saida[1], "other" in saida[2]] == [True] * 3


def test_c8_batch_casa_resultado_por_custom_id_e_faz_polling():
    client = FakeClient(seed=3)
    tickets = {f"t-{i}": t for i, t in enumerate(c5.CASOS)}
    batch_id = c8.enviar_batch(client, tickets)
    esperas = []
    c8.aguardar_batch(client, batch_id, dormir=esperas.append)
    assert esperas == [60]  # consultou, estava in_progress, dormiu, consultou de novo

    ordem_recebida = [r.custom_id for r in client.messages.batches.results(batch_id)]
    assert ordem_recebida != list(tickets)  # a ordem não é garantida...
    resultado = c8.coletar_batch(client, batch_id)
    assert resultado["t-0"] and "billing" in resultado["t-0"]  # ...mas o custom_id casa
    assert "bug" in resultado["t-1"]


def test_c8_batch_sem_fallback_e_sem_stream():
    client = FakeClient()
    c8.enviar_batch(client, {"a": "T"})
    params = client.chamadas[0][1]["requests"][0]["params"]
    assert "stream" not in params and "betas" not in params


@pytest.mark.parametrize(("esperando", "prazo", "esperado"), [
    (True, None, "async"),    # usuário esperando: async, mesmo com 10k pedidos
    (False, None, "batch"),   # job noturno sem prazo apertado
    (False, 48, "batch"),
    (False, 2, "async"),      # ninguém esperando, mas prazo curto: batch pode levar até 24h
])
def test_c8_decidir_async_ou_batch(esperando, prazo, esperado):
    assert c8.decidir_async_ou_batch(alguem_esperando=esperando, prazo_horas=prazo) == esperado


# live ----------------------------------------------------------------------------
@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY no .env")
def test_live_classifica_de_verdade():
    from playground import get_client

    client = get_client()
    assert c1.contar_tokens(client, c7.montar_prompt("Fui cobrado duas vezes."), MODEL) > 0
    t = c3.classificar(client, "Fui cobrado duas vezes este mês.", max_tokens=2048)
    assert t.utilizavel
    assert c4.problemas_de_estrutura(t.texto.strip()) == []
