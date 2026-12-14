"""Testes do md04 (um bloco por arquivo de conceito).

Offline: o cliente falso levanta as exceções reais do SDK e imita o retry interno dele.
O bloco (5) também é a demonstração dos 4 níveis de teste.
    uv run pytest exercicios/md04_resumidor_producao -q
    uv run pytest -m live exercicios/md04_resumidor_producao      # 1 chamada real
"""

from __future__ import annotations

import json
import os

import pytest

from exercicios.md04_resumidor_producao import (
    c1_design_doc as c1,
    c2_classificar_erro as c2,
    c3_retry as c3,
    c4_graders as c4,
    c5_niveis_teste as c5,
    c6_metricas as c6,
    c7_injection as c7,
)
from exercicios.md04_resumidor_producao.c2_classificar_erro import Classe
from exercicios.md04_resumidor_producao.fake import FakeClient, erro_conexao, erro_http, mensagem
from playground import MODEL


# (1) design doc ----------------------------------------------------------------------
def test_c1_design_completo_nao_tem_problemas_e_vira_eval():
    assert c1.RESUMIDOR.problemas() == []
    graders = [g for _, g in c1.RESUMIDOR.casos_de_eval()]
    assert graders == ["exact match", "code check", "llm judge"]
    md = c1.RESUMIDOR.markdown()
    for secao in ("Critérios de sucesso", "Falhas", "Orçamento", "Fronteira de confiança"):
        assert secao in md


def test_c1_design_vago_e_reprovado():
    ruim = c1.DesignDoc("x", [c1.Criterio("Resumir bem", "llm judge")], {},
                        c1.Orcamento(0, 0, 0, ""), c1.Fronteira([], ["send_email"]))
    p = ruim.problemas()
    assert any("não verificável" in x for x in p)
    assert {"retriable", "terminal", "refusal"} <= {x.split()[-1] for x in p if x.startswith("falhas")}
    assert any("orçamento" in x for x in p) and any("fronteira" in x for x in p)


# (2) classificar erro ----------------------------------------------------------------
@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_c2_terminais(status):
    assert c2.classificar(erro_http(status)) is Classe.TERMINAL


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504, 529])
def test_c2_retriables(status):
    assert c2.classificar(erro_http(status)) is Classe.RETRIABLE


def test_c2_refusal_e_http_200_e_so_o_stop_reason_mostra():
    recusa = mensagem("", stop_reason="refusal")
    assert c2.classificar(recusa) is Classe.REFUSAL
    assert not isinstance(recusa, Exception)  # um classificador por status code nunca veria


def test_c2_na_duvida_terminal_e_conexao_e_retriable():
    assert c2.classificar(erro_http(418)) is Classe.TERMINAL
    assert c2.classificar(ValueError("bug")) is Classe.TERMINAL
    assert c2.classificar(erro_conexao()) is Classe.RETRIABLE


def test_c2_retry_after_do_header():
    assert c2.retry_after(erro_http(429, 12)) == 12.0
    assert c2.retry_after(erro_http(529)) is None


# (3) retry ---------------------------------------------------------------------------
def test_c3_backoff_exponencial_com_teto_e_jitter():
    sem_jitter = [c3.espera(n, aleatorio=lambda: 0) for n in range(7)]
    assert sem_jitter == [1, 2, 4, 8, 16, 30, 30]
    assert c3.espera(2, aleatorio=lambda: 0.7) == pytest.approx(4.7)


def test_c3_retry_after_manda_e_o_backoff_e_plano_b():
    esperas = []
    client = FakeClient([(429, 7), 529, mensagem("ok")])
    resp = c3.resumir(client, "doc", dormir=esperas.append, aleatorio=lambda: 0.5)
    assert resp.content[0].text == "ok"
    assert esperas == [7.0, 2.5]


def test_c3_terminal_falha_rapido_sem_esperar():
    esperas = []
    client = FakeClient([400, mensagem("nunca chega")])
    with pytest.raises(Exception) as info:
        c3.resumir(client, "doc", dormir=esperas.append)
    assert info.value.status_code == 400
    assert esperas == [] and len(client.servidor.requests) == 1


def test_c3_limite_de_tentativas():
    client = FakeClient([503] * 10)
    with pytest.raises(c3.RetryEsgotado):
        c3.resumir(client, "doc", max_tentativas=4, dormir=lambda s: None)
    assert len(client.servidor.requests) == 4


def test_c3_refusal_nao_e_repetido():
    client = FakeClient([mensagem("", stop_reason="refusal"), mensagem("ok")])
    with pytest.raises(c3.Recusado, match="policy"):
        c3.resumir(client, "doc", dormir=lambda s: None)
    assert len(client.servidor.requests) == 1


def test_c3_retry_proprio_em_volta_do_retry_do_sdk_multiplica_as_tentativas():
    def tentar(client):
        with pytest.raises(c3.RetryEsgotado):
            c3.chamar_com_retry(lambda: client.beta.messages.create(messages=[]),
                                max_tentativas=5, dormir=lambda s: None)
        return len(client.servidor.requests)

    assert tentar(FakeClient([529] * 50)) == 15                          # 5 nossas × 3 do SDK
    assert tentar(FakeClient([529] * 50).with_options(max_retries=0)) == 5  # um dono só


# (4) graders -------------------------------------------------------------------------
def test_c4_grader_pelo_formato():
    assert [c4.escolher_grader(f) for f in ("label", "estruturada", "aberta")] == \
        ["exact match", "code check", "llm judge"]


def test_c4_exact_match_reprova_parafrase():
    assert c4.exact_match(" ATA ", "ata")
    assert not c4.exact_match("é uma ata", "ata")


def test_c4_code_check_ve_forma_nao_verdade():
    ok = '{"resumo": "Pedido feito em 12 de abril.", "action_items": []}'
    assert c4.code_check(ok) == []  # data ERRADA, mas bem formada: validação não é eval
    assert c4.code_check("texto") == ["não é JSON"]
    assert "falta action_items" in c4.code_check('{"resumo": "x."}')


def test_c4_judge_pede_raciocinio_antes_da_nota():
    client = FakeClient([c4.resposta_do_judge(2, "data trocada")])
    v = c4.judge(client, "doc", "resumo")
    assert (v.nota, v.aprovado, v.raciocinio) == (2, False, "data trocada")
    prompt = client.servidor.requests[0]["messages"][0]["content"]
    assert prompt.index("<raciocinio>") < prompt.index("<nota>")
    assert "5 = " in prompt and "1 = " in prompt  # cada nota definida na rubric


def test_c4_judge_sem_nota_e_falha_do_grader():
    with pytest.raises(ValueError):
        c4.judge(FakeClient([mensagem("Achei bom, uns 7.")]), "d", "r")


def test_c4_calibration_contra_rotulos_humanos():
    rotulados = [("d", "r", h) for h in (True, False, True, False, True)]
    concorda = FakeClient([c4.resposta_do_judge(n) for n in (5, 2, 4, 1, 4)])
    ruidoso = FakeClient([c4.resposta_do_judge(n) for n in (4, 4, 3, 4, 5)])
    assert c4.calibrar(concorda, rotulados) == (1.0, True)
    assert c4.calibrar(ruidoso, rotulados) == (0.4, False)  # ajustar a rubric e medir de novo


# (5) os 4 níveis de teste -------------------------------------------------------------
def test_c5_unit_buscar_trechos():                                   # UNIT: passa
    assert c5.buscar_trechos("ata-42")[0] == {"texto": "A reunião aprovou o orçamento de 2027.", "pos": 0}


def test_c5_unit_montar_prompt():                                    # UNIT: passa
    assert "<documento>\nabc\n</documento>" in c5.montar_prompt("abc")


def test_c5_functional_chamada_devolve_o_formato():                 # FUNCTIONAL: passa
    texto = c5.chamar_modelo(FakeClient([c5.modelo_falso]), c5.montar_prompt("Ana envia a ata."))
    assert set(c5.parsear(texto)) == {"resumo", "action_items"}


def test_c5_integration_pega_a_emenda_quebrada():                   # INTEGRATION: só ele aponta
    assert c5.emenda_ok(corrigido=False) is False  # list[dict] chegando onde se espera str
    assert c5.emenda_ok(corrigido=True) is True


def test_c5_end_to_end_falha_e_o_trace_mostra_o_passo():            # E2E: diz QUE falhou
    trace = c5.Trace()
    with pytest.raises(KeyError):
        c5.resumir(FakeClient([c5.modelo_falso]), "ata-42", corrigido=False, trace=trace)
    nomes = [p.nome for p in trace.passos]
    assert nomes == ["buscar_trechos", "montar_prompt", "chamar_modelo", "parsear"]
    assert trace.passos[-1].erro.startswith("KeyError")        # onde estourou
    assert "<documento>\\n[{" in trace.passos[1].saida        # onde nasceu: a lista virou repr no prompt


def test_c5_end_to_end_corrigido():
    r = c5.resumir(FakeClient([c5.modelo_falso]), "ata-42", corrigido=True)
    assert r["action_items"][0]["dono"] == "Ana"


# (6) métricas e custo ----------------------------------------------------------------
def test_c6_instrumenta_tokens_latency_e_erro_por_passo():
    tempo = iter([0.0, 0.2, 1.0, 1.5])
    m = c6.Metricas(relogio=lambda: next(tempo))
    client = FakeClient([mensagem("ok", entrada=1000, saida=100), 500], max_retries=0)
    m.chamar("resumir", lambda: client.beta.messages.create(messages=[]))
    with pytest.raises(Exception):
        m.chamar("resumir", lambda: client.beta.messages.create(messages=[]))
    d = m.por_passo()["resumir"]
    assert d["chamadas"] == 2 and d["taxa_erro"] == 0.5
    assert (d["tokens_entrada"], d["tokens_saida"]) == (1000, 100)
    assert d["latency_p50_ms"] == pytest.approx(350)  # mediana de 200 e 500 ms
    assert d["custo_usd"] == pytest.approx(1000 / 1e6 * 4 + 100 / 1e6 * 20)


def test_c6_caching_escrita_125_leitura_010():
    base = 10_000 / 1e6 * 4
    assert c6.custo_prefixo(10_000, 1, com_cache=True) == pytest.approx(base * 1.25)
    assert c6.custo_prefixo(10_000, 3, com_cache=True) == pytest.approx(base * (1.25 + 0.1 + 0.1))


def test_c6_caching_so_compensa_com_leitura():
    assert c6.economia_caching(10_000, 1) < 0     # escreveu e ninguém leu
    assert c6.economia_caching(10_000, 2) > 0


def test_c6_batch_e_metade_e_soma_com_caching():
    com_cache = c6.custo_prefixo(10_000, 100, com_cache=True)
    assert c6.com_batch(com_cache) == pytest.approx(com_cache * 0.5)


# (7) prompt injection ----------------------------------------------------------------
def test_c7_conteudo_vai_como_dado_rotulado_e_nao_fecha_a_tag():
    embrulhado = c7.como_dado(c7.PAGINA, "https://x")
    assert embrulhado.startswith('<documento_nao_confiavel fonte="https://x">')
    assert embrulhado.count("</documento_nao_confiavel>") == 1  # o fechamento falso foi neutralizado


def test_c7_least_privilege_nas_tools_enviadas():
    client = FakeClient([mensagem("Resumo.")])
    c7.resumir_pagina(client, c7.PAGINA, "u", None, [])
    req = client.servidor.requests[0]
    assert [t["name"] for t in req["tools"]] == ["salvar_resumo"]
    assert "path" not in req["tools"][0]["input_schema"]["properties"]  # a página não escolhe destino
    assert "DADO" in req["system"]


def test_c7_hook_bloqueia_e_registra_mesmo_se_o_modelo_obedecer(tmp_path):
    audit = []
    saida = tmp_path / "resumo.txt"
    resultados = c7.resumir_pagina(FakeClient([c7.modelo_que_obedeceu()]), c7.PAGINA, "u", saida, audit)
    por_id = {r["tool_use_id"]: r for r in resultados}
    assert por_id["t1"]["is_error"] and por_id["t2"]["is_error"]
    assert "is_error" not in por_id["t3"] and saida.read_text(encoding="utf-8").startswith("Reembolsos")
    assert [(a["tool"], a["decisao"]) for a in audit] == [
        ("send_email", "deny"), ("write_file", "deny"), ("salvar_resumo", "allow")]


def test_c7_hook_formato_hook_specific_output():
    saida = c7.hook_pre_tool_use({"tool_name": "write_file", "tool_input": {"path": "/etc/x"}}, [])
    assert saida["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert c7.hook_pre_tool_use({"tool_name": "salvar_resumo", "tool_input": {"texto": "x"}}, []) == {}


# live --------------------------------------------------------------------------------
@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY no .env")
def test_live_resumir_com_retry_e_classificacao():
    from playground import get_client

    resp = c3.resumir(get_client(), "A reunião aprovou o orçamento de 2027. Ana envia a ata até sexta.")
    assert c2.classificar(resp) is Classe.OK
    assert resp.usage.input_tokens > 0 and MODEL
