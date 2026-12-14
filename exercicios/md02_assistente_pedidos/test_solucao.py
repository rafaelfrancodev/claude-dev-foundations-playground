"""Testes do md02 (um bloco por arquivo de conceito).

Offline com o cliente falso de `fake.py`, que segue um roteiro e devolve 400 nos erros
estruturais como a API real. O teste `live` chama a API:
    uv run pytest -m live exercicios/md02_assistente_pedidos
"""

from __future__ import annotations

import copy
import os

import pytest

from exercicios.md02_assistente_pedidos import (
    c1_diagnostico as c1,
    c2_structured_outputs as c2,
    c3_tool_loop as c3,
    c4_descriptions as c4,
    c5_thinking_history as c5,
    c6_streaming as c6,
    c7_context_cheia as c7,
    c8_padroes as c8,
    c9_prompt_caching as c9,
    loja,
)
from exercicios.md02_assistente_pedidos.fake import (
    FakeBadRequest, FakeClient, eventos_de, mensagem, texto, thinking, tool_use,
)


@pytest.fixture(autouse=True)
def loja_limpa():
    """cancelar_pedido muda a loja: cada teste começa com os dados originais."""
    original = copy.deepcopy(loja.PEDIDOS)
    yield
    loja.PEDIDOS.clear()
    loja.PEDIDOS.update(original)


def _tipos(conteudo):
    return [b["type"] if isinstance(b, dict) else b.type for b in conteudo]


# (1) diagnóstico ---------------------------------------------------------------------
def test_c1_cada_sintoma_tem_uma_peca_e_um_antes_depois():
    pecas = {r.peca for r in c1.DIAGNOSTICO.values()}
    assert pecas == {"output constraint", "system prompt", "few-shot", "XML tags", "structured outputs"}
    for r in c1.DIAGNOSTICO.values():
        assert r.antes and r.depois and r.antes != r.depois


def test_c1_diagnostico_nunca_receita_mais_texto():
    pecas = c1.diagnosticar(c1.Sintoma.FORMA_ERRADA, c1.Sintoma.ESCOPO_DESVIA, c1.Sintoma.FORMA_ERRADA)
    assert pecas == ["output constraint", "system prompt"]  # sem repetição, na ordem
    assert not any("clar" in p or "detalh" in p for p in pecas)


# (2) structured outputs --------------------------------------------------------------
def test_c2_json_outputs_envia_o_schema_e_normaliza_a_caixa_do_enum():
    client = FakeClient([mensagem(texto('{"intencao": "Rastreio", "pedido_id": "A100"}'))])
    assert c2.extrair_intencao(client, "Cadê o A100?") == {"intencao": "rastreio", "pedido_id": "A100"}
    kw = client.chamadas[0][1]
    assert kw["output_config"]["format"] == {"type": "json_schema", "schema": c2.SCHEMA_INTENCAO}
    assert c2.SCHEMA_INTENCAO["additionalProperties"] is False


@pytest.mark.parametrize("motivo", ["refusal", "max_tokens"])
def test_c2_refusal_e_max_tokens_escapam_do_schema_e_nao_sao_parseados(motivo):
    client = FakeClient([mensagem(texto('{"intencao": "sta'), stop_reason=motivo)])
    with pytest.raises(c2.SaidaIncompleta, match=motivo):
        c2.extrair_intencao(client, "x")


def test_c2_strict_tool_use_com_tool_choice_auto():
    client = FakeClient([mensagem(tool_use("t1", "registrar_intencao",
                                           {"intencao": "CANCELAR", "pedido_id": "A200"}))])
    assert c2.extrair_via_tool(client, "Cancela o A200") == {"intencao": "cancelar", "pedido_id": "A200"}
    kw = client.chamadas[0][1]
    assert kw["tools"][0]["strict"] is True
    assert kw["tool_choice"] == {"type": "auto"}  # any/tool dão 400 nos modelos atuais


def test_c2_com_auto_o_modelo_pode_nao_chamar_a_tool():
    client = FakeClient([mensagem(texto("Não entendi a mensagem."))])
    assert c2.extrair_via_tool(client, "???") is None


# (3) loop de tool use ----------------------------------------------------------------
def _roteiro_paralelo():
    return [
        mensagem(texto("Consultando."),
                 tool_use("toolu_a", "rastrear_entrega", {"pedido_id": "A100"}),
                 tool_use("toolu_b", "rastrear_entrega", {"pedido_id": "A200"})),
        mensagem(texto("A100 no CD SP; A200 não despachado.")),
    ]


def test_c3_paralelas_voltam_numa_unica_mensagem_user_com_os_mesmos_ids():
    client = FakeClient(_roteiro_paralelo())
    resposta, hist = c3.rodar_loop(client, "Onde estão A100 e A200?")
    assert resposta == "A100 no CD SP; A200 não despachado."
    assert [m["role"] for m in hist] == ["user", "assistant", "user", "assistant"]
    resultados = hist[2]["content"]
    assert [r["tool_use_id"] for r in resultados] == ["toolu_a", "toolu_b"]
    assert _tipos(hist[1]["content"]) == ["text", "tool_use", "tool_use"]  # turno inteiro


def test_c3_falha_da_tool_vira_is_error_e_o_loop_continua():
    client = FakeClient(_roteiro_paralelo())
    _, hist = c3.rodar_loop(client, "x")
    ok, falhou = hist[2]["content"]
    assert "is_error" not in ok and "CD São Paulo" in ok["content"]
    assert falhou["is_error"] is True and "não foi despachado" in falhou["content"]


def test_c3_tool_result_em_mensagens_separadas_quebra_o_pareamento():
    # A forma ERRADA (um user por resultado) a API rejeita: o par precisa estar no turno SEGUINTE.
    assistant = {"role": "assistant", "content": _roteiro_paralelo()[0].content}
    errado = [{"role": "user", "content": "x"}, assistant,
              {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_a", "content": "ok"}]},
              {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_b", "content": "ok"}]}]
    with pytest.raises(FakeBadRequest, match="toolu_b"):
        FakeClient([mensagem(texto("."))]).beta.messages.create(model="m", max_tokens=10, messages=errado)


def test_c3_exit_condition_explicita():
    eterno = [mensagem(tool_use(f"t{i}", "buscar_pedido", {"pedido_id": "A100"})) for i in range(3)]
    with pytest.raises(RuntimeError, match="max_turnos"):
        c3.rodar_loop(FakeClient(eterno), "x", max_turnos=3)


# (4) descriptions --------------------------------------------------------------------
def test_c4_description_ruim_falha_em_tudo_e_as_boas_passam():
    assert c4.problemas(c4.TOOL_RUIM) == [*c4.CRITERIOS, "nome específico"]
    for tool in c4.TOOLS:
        assert c4.problemas(tool) == [], tool["name"]


def test_c4_tools_parecidas_se_excluem_mutuamente():
    desc = {t["name"]: t["description"] for t in c4.TOOLS}
    assert "rastrear_entrega" in desc["buscar_pedido"]
    assert "buscar_pedido" in desc["rastrear_entrega"]


# (5) thinking no histórico -----------------------------------------------------------
def test_c5_thinking_volta_inteiro_e_a_conversa_continua():
    client = FakeClient(c5._roteiro())
    assert c5.perguntar_com_thinking(client, "Status do A300?") == "O pedido A300 foi entregue em 10/12."
    segunda = client.chamadas[1][1]
    turno = segunda["messages"][1]["content"]
    assert _tipos(turno) == ["thinking", "tool_use"]
    assert turno[0].signature == "sig_abc123"
    assert segunda["thinking"] == {"type": "adaptive", "display": "summarized"}


def test_c5_filtrar_thinking_da_400():
    with pytest.raises(FakeBadRequest, match="thinking"):
        c5.perguntar_com_thinking(FakeClient(c5._roteiro()), "x", montar_turno=c5.turno_errado)


def test_c5_editar_o_thinking_tambem_da_400():
    def resumir(resp):
        conteudo = [thinking("resumido", b.signature) if b.type == "thinking" else b for b in resp.content]
        return {"role": "assistant", "content": conteudo}
    with pytest.raises(FakeBadRequest):
        c5.perguntar_com_thinking(FakeClient(c5._roteiro()), "x", montar_turno=resumir)


# (6) streaming -----------------------------------------------------------------------
_RESP_TOOL = mensagem(texto("Vou consultar."), tool_use("toolu_1", "buscar_pedido", {"pedido_id": "A100"}))


def test_c6_input_so_e_parseado_no_content_block_stop():
    eventos = eventos_de(_RESP_TOOL)
    deltas = [e.delta.partial_json for e in eventos if e.type == "content_block_delta"
              and e.delta.type == "input_json_delta"]
    assert len(deltas) > 1  # chegou em pedaços...
    with pytest.raises(ValueError):
        import json
        json.loads(deltas[0])  # ...e um pedaço sozinho não é JSON
    conteudo, stop = c6.ler_stream(eventos)
    assert conteudo[1]["input"] == {"pedido_id": "A100"} and stop == "tool_use"


def test_c6_sem_message_stop_o_turno_e_descartado():
    eventos = [e for e in eventos_de(_RESP_TOOL) if e.type != "message_stop"]
    assert c6.ler_stream(eventos) is None  # o loop de leitura terminou, mas a mensagem não


def test_c6_queda_descarta_o_parcial_e_refaz_do_ultimo_turno_completo():
    client = FakeClient([_RESP_TOOL, _RESP_TOOL], quedas=[6, None])
    hist = [{"role": "user", "content": "Status do A100?"}]
    assert c6.turno_em_streaming(client, hist) == "tool_use"
    assert len(client.chamadas) == 2
    assert client.chamadas[1][1]["messages"] == [{"role": "user", "content": "Status do A100?"}]
    assert len(hist) == 2 and hist[1]["content"][1]["input"] == {"pedido_id": "A100"}


def test_c6_thinking_em_streaming_mantem_a_assinatura():
    resp = mensagem(thinking("pensando", "sig_1"), texto("ok"))
    conteudo, _ = c6.ler_stream(eventos_de(resp))
    assert conteudo[0] == {"type": "thinking", "thinking": "pensando", "signature": "sig_1"}


def test_c6_desiste_depois_das_tentativas():
    client = FakeClient([_RESP_TOOL] * 2, quedas=[3, 3])
    with pytest.raises(RuntimeError):
        c6.turno_em_streaming(client, [{"role": "user", "content": "x"}], tentativas=2)


# (7) context cheia -------------------------------------------------------------------
@pytest.mark.parametrize(("situacao", "esperado"), [
    (c7.Situacao(proxima_tarefa_e_outra=True, perto_do_teto=True), "sessão nova"),
    (c7.Situacao(caminho_recente_improdutivo=True, perto_do_teto=True), "pruning"),
    (c7.Situacao(subtarefa_autocontida=True), "subagent"),
    (c7.Situacao(perto_do_teto=True), "compaction"),
    (c7.Situacao(), "nada a fazer"),
])
def test_c7_escolher_estrategia(situacao, esperado):
    assert c7.escolher_estrategia(situacao) == esperado


def test_c7_compaction_usa_o_prompt_que_preserva_estado():
    client = FakeClient([mensagem(texto("resumo"))])
    novo = c7.compactar(client, [{"role": "user", "content": "Onde está o A100?"}])
    enviado = client.chamadas[0][1]["messages"][0]["content"]
    assert enviado.startswith(c7.PROMPT_COMPACTION_BOM) and "IDs de pedido" in enviado
    assert novo == [{"role": "user", "content": "<resumo_anterior>resumo</resumo_anterior>"}]


def test_c7_medir_conta_tools_e_system_tambem():
    client = FakeClient()
    msgs = [{"role": "user", "content": "oi"}]
    assert c7.medir(client, msgs, tools=c4.TOOLS, system="s") > c7.medir(client, msgs)


# (8) chamada única, workflow, agent --------------------------------------------------
def test_c8_workflow_executa_os_passos_no_codigo_e_chama_o_modelo_uma_vez():
    client = FakeClient([mensagem(texto("Está no CD SP."))])
    c8.workflow(client, "Onde está?", "A100")
    assert len(client.chamadas) == 1
    assert "ultima_posicao" in client.chamadas[0][1]["messages"][0]["content"]  # rastreou porque estava enviado


def test_c8_hitl_negado_nao_executa_e_vira_is_error():
    roteiro = [mensagem(tool_use("t1", "cancelar_pedido", {"pedido_id": "A200"})),
               mensagem(texto("Cancelamento recusado."))]
    client = FakeClient(roteiro)
    pedidos_aprovacao = []
    c8.agent(client, "Cancela o A200", aprovar=lambda n, e: pedidos_aprovacao.append(n) or False)
    assert pedidos_aprovacao == ["cancelar_pedido"]
    assert loja.PEDIDOS["A200"]["status"] == "processando"
    resultado = client.chamadas[1][1]["messages"][2]["content"][0]
    assert resultado["is_error"] is True and "revisor" in resultado["content"]


def test_c8_hitl_aprovado_executa_e_leitura_nao_pede_aprovacao():
    roteiro = [mensagem(tool_use("t1", "buscar_pedido", {"pedido_id": "A200"}),
                        tool_use("t2", "cancelar_pedido", {"pedido_id": "A200"})),
               mensagem(texto("Cancelado."))]
    pedidos_aprovacao = []
    c8.agent(FakeClient(roteiro), "x", aprovar=lambda n, e: pedidos_aprovacao.append(n) or True)
    assert pedidos_aprovacao == ["cancelar_pedido"]  # buscar_pedido não é destrutiva
    assert loja.PEDIDOS["A200"]["status"] == "cancelado"


@pytest.mark.parametrize(("dados", "enumeraveis", "esperado"), [
    (True, True, "chamada única"), (False, True, "workflow"), (False, False, "agent")])
def test_c8_escolher_padrao_mais_simples(dados, enumeraveis, esperado):
    assert c8.escolher_padrao(dados_ja_disponiveis=dados, passos_enumeraveis=enumeraveis) == esperado


# (9) prompt caching ------------------------------------------------------------------
def test_c9_prefixo_estavel_e_lido_do_cache_a_partir_da_segunda_chamada():
    client = FakeClient([mensagem(texto("ok"))] * 2)
    msgs = [{"role": "user", "content": "Posso trocar?"}]
    escrita1, leitura1 = c9.enviar(client, c9.montar_request(msgs, cliente="Ana"))
    escrita2, leitura2 = c9.enviar(client, c9.montar_request(msgs, cliente="Bruno"))
    assert escrita1 > 0 and leitura1 == 0
    assert escrita2 == 0 and leitura2 == escrita1


def test_c9_dado_variavel_antes_do_breakpoint_invalida_o_cache():
    client = FakeClient([mensagem(texto("ok"))] * 2)
    msgs = [{"role": "user", "content": "x"}]
    c9.enviar(client, c9.montar_request_errado(msgs, cliente="Ana"))
    _, leitura = c9.enviar(client, c9.montar_request_errado(msgs, cliente="Bruno"))
    assert leitura == 0


def test_c9_cache_control_no_fim_do_prefixo_e_limite_de_breakpoints():
    req = c9.montar_request([{"role": "user", "content": "x"}], cliente="Ana")
    assert "cache_control" in req["system"][0] and "cache_control" not in req["system"][1]
    req["tools"] = [{**t, "cache_control": {"type": "ephemeral"}} for t in req["tools"]] * 2
    with pytest.raises(ValueError, match="breakpoints"):
        c9.enviar(FakeClient([mensagem(texto("ok"))]), req)


# live --------------------------------------------------------------------------------
@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY no .env")
def test_live_loop_de_tools_de_verdade():
    from playground import get_client

    resposta, hist = c3.rodar_loop(get_client(), "Qual o status do pedido A300?", max_turnos=4)
    assert any(m["role"] == "user" and isinstance(m["content"], list) for m in hist)  # usou a tool
    assert "entreg" in resposta.lower()
