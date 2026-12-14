"""Testes do md03 (um bloco por arquivo de conceito). Nada aqui chama a API.

Os hooks e o MCP server rodam DE VERDADE como subprocess.
    uv run pytest exercicios/md03_simulador_claude_code -q
"""

from __future__ import annotations

import json
import os
import sys

import pytest

from exercicios.md03_simulador_claude_code import (
    c1_settings as c1,
    c2_permissoes as c2,
    c3_hooks as c3,
    c4_contexto_duravel as c4,
    c5_mcp as c5,
    c6_validador as c6,
    c7_transport_scope as c7,
)
from exercicios.md03_simulador_claude_code.c2_permissoes import Acao


# (1) precedência de settings ---------------------------------------------------------
def test_c1_chave_simples_ganha_o_primeiro_nivel_da_ordem():
    assert c1.ORDEM == ("managed", "cli", "local", "project", "user")
    assert c1.resolver("model", c1.EXEMPLO) == ("claude-opus-5-5", "cli")
    sem_cli = {k: v for k, v in c1.EXEMPLO.items() if k != "cli"}
    assert c1.resolver("model", sem_cli) == ("claude-haiku-5-5", "local")  # local vence user
    assert c1.resolver("inexistente", c1.EXEMPLO) is None


def test_c1_managed_vence_tudo():
    fontes = {"managed": {"x": 1}, "cli": {"x": 2}, "user": {"x": 3}}
    assert c1.resolver("x", fontes) == (1, "managed")


def test_c1_permissoes_se_somam_entre_niveis():
    p = c1.juntar_permissoes(c1.EXEMPLO)
    assert "Read(./.env)" in p["allow"] and "Read(./.env)" in p["deny"]
    assert c2.avaliar(Acao("Read", "./.env"), p, "default")[0] == "deny"  # deny de managed vence allow local


def test_c1_bypass_no_arquivo_do_projeto_e_ignorado():
    assert c1.resolver_default_mode(c1.EXEMPLO) == ("acceptEdits", "user")
    assert c1.resolver_default_mode({"cli": {"permissions": {"defaultMode": "bypassPermissions"}}}) == \
        ("bypassPermissions", "cli")
    assert c1.resolver_default_mode({}) == ("default", "padrão")


# (2) permissões ----------------------------------------------------------------------
@pytest.mark.parametrize("mode", c2.MODES)
def test_c2_deny_rule_vale_em_todo_mode(mode):
    for acao in (Acao("Read", "./.env"), Acao("Read", ".env.production"),
                 Acao("Edit", "deploy/config/prod/db.yaml"), Acao("Bash", "git push origin main")):
        assert c2.avaliar(acao, c2.REGRAS_EXEMPLO, mode)[0] == "deny", (mode, acao)


def test_c2_ordem_deny_ask_allow():
    regras = {"allow": ["Bash"], "ask": ["Bash(npm publish*)"], "deny": ["Bash(npm publish --force)"]}
    assert c2.avaliar(Acao("Bash", "npm publish --force"), regras, "default")[0] == "deny"
    assert c2.avaliar(Acao("Bash", "npm publish"), regras, "default")[0] == "ask"
    assert c2.avaliar(Acao("Bash", "ls"), regras, "default")[0] == "allow"


@pytest.mark.parametrize(("mode", "esperado"), [
    ("default", "ask"),             # pergunta antes de shell
    ("acceptEdits", "allow"),       # rm dentro do working dir passa
    ("plan", "ask"),
    ("auto", "deny"),               # o classifier barra rm -rf
    ("dontAsk", "deny"),            # sem allow rule = negado, sem prompt
    ("bypassPermissions", "allow"),
])
def test_c2_mesmo_comando_nos_6_modes(mode, esperado):
    assert c2.avaliar(Acao("Bash", "rm -rf build"), {}, mode)[0] == esperado


def test_c2_detalhes_de_mode():
    assert c2.avaliar(Acao("Bash", "./cleanup.sh"), {}, "acceptEdits")[0] == "ask"  # "outro shell command"
    assert c2.avaliar(Acao("Bash", "rm -rf /tmp/x"), {}, "acceptEdits")[0] == "ask"  # fora do working dir
    assert c2.avaliar(Acao("Edit", "a.py"), {"allow": ["Edit"]}, "plan")[0] == "deny"  # plan não edita
    assert c2.avaliar(Acao("Bash", "rm -rf /"), {}, "bypassPermissions")[0] == "ask"
    assert c2.avaliar(Acao("Bash", "npm run test x"), {"allow": ["Bash(npm run test *)"]}, "dontAsk")[0] == "allow"
    for mode in c2.MODES:
        assert c2.avaliar(Acao("Read", "src/a.py"), {}, mode)[0] == "allow"


# (3) hooks ---------------------------------------------------------------------------
@pytest.fixture
def env_audit(tmp_path):
    return {**os.environ, "AUDIT_LOG": str(tmp_path / "audit.log")}


def test_c3_pre_tool_use_com_exit_2_impede_a_acao(tmp_path, env_audit):
    alvo = tmp_path / "deploy/config/prod/db.yaml"
    r = c3.executar_tool("Edit", {"file_path": "deploy/config/prod/db.yaml"}, c3.escrever(alvo, "x"), env=env_audit)
    assert not r.executou and r.bloqueado_por == "PreToolUse"
    assert not alvo.exists()
    assert "config de produção" in r.mensagem_ao_agente  # o stderr volta para o agente
    assert not (tmp_path / "audit.log").exists()          # nem chegou ao PostToolUse


def test_c3_post_tool_use_so_registra_depois(tmp_path, env_audit):
    alvo = tmp_path / "src/app.py"
    r = c3.executar_tool("Edit", {"file_path": "src/app.py"}, c3.escrever(alvo, "x"), env=env_audit)
    assert r.executou and alvo.exists()
    linhas = (tmp_path / "audit.log").read_text(encoding="utf-8").splitlines()
    assert json.loads(linhas[0]) == {"tool": "Edit", "input": {"file_path": "src/app.py"}}


def test_c3_post_tool_use_com_exit_2_nao_desfaz_nada(tmp_path):
    bloqueia = [sys.executable, "-c", "import sys; print('tarde demais', file=sys.stderr); sys.exit(2)"]
    alvo = tmp_path / "deploy/config/prod/db.yaml"
    r = c3.executar_tool("Edit", {"file_path": "x"}, c3.escrever(alvo, "x"), pre=None, post=bloqueia)
    assert r.executou and alvo.exists()  # só o PreToolUse impede


def test_c3_exit_1_nao_bloqueia(tmp_path):
    falha = [sys.executable, "-c", "import sys; sys.exit(1)"]
    alvo = tmp_path / "a.txt"
    r = c3.executar_tool("Write", {"file_path": "a.txt"}, c3.escrever(alvo, "x"), pre=falha, post=None)
    assert r.executou and alvo.exists()  # o código que bloqueia é 2, não 1


def test_c3_settings_dos_hooks_usam_claude_project_dir():
    cmds = [h["command"] for ev in c3.SETTINGS_HOOKS["hooks"].values() for m in ev for h in m["hooks"]]
    assert all("${CLAUDE_PROJECT_DIR}" in c for c in cmds)
    assert c3.SETTINGS_HOOKS["hooks"]["PreToolUse"][0]["matcher"] == "Edit|Write"


# (4) contexto durável ----------------------------------------------------------------
def test_c4_os_quatro_exemplos_sao_validos():
    assert c4.validar_exemplos() == {k: [] for k in c4.validar_exemplos()}


def test_c4_frontmatter_e_campos_chave():
    agent = (c4.EXEMPLOS / "_claude/agents/db-reviewer.md").read_text("utf-8")
    assert c4.frontmatter(agent)["skills"] == ["migration-validate"]
    rule = (c4.EXEMPLOS / "_claude/rules/sql.md").read_text("utf-8")
    assert c4.frontmatter(rule)["paths"] == ["src/db/**/*.sql"]


def test_c4_validadores_reprovam_os_erros_classicos():
    assert c4.validar_rule("Sem frontmatter, vale sempre.")  # escopo vem de paths, não da pasta
    assert c4.validar_claude_md("linha\n" * 300)
    assert c4.validar_skill("---\nname: x\ndescription: Faz coisas.\n---\n", "x")  # sem "quando usar"
    assert any("herda" in p for p in c4.validar_subagent("---\nname: a\ndescription: b\n---\n"))


@pytest.mark.parametrize(("necessidade", "esperado"), [
    (c4.Necessidade(), "CLAUDE.md"),
    (c4.Necessidade(so_para_certos_paths=True), "rules file com paths"),
    (c4.Necessidade(procedimento_sob_demanda=True), "skill"),
    (c4.Necessidade(contexto_isolado=True), "subagent"),
    (c4.Necessidade(precisa_garantia=True, so_para_certos_paths=True), "hook ou deny rule (nenhum dos quatro garante)"),
])
def test_c4_escolher_mecanismo(necessidade, esperado):
    assert c4.escolher_mecanismo(necessidade) == esperado


# (5) MCP -----------------------------------------------------------------------------
def test_c5_server_expoe_tool_resource_e_prompt():
    tools, call, erro, res, prompt = c5.conversar([
        {"method": "tools/list"},
        {"method": "tools/call", "params": {"name": "consultar_pedido", "arguments": {"pedido_id": "A100"}}},
        {"method": "tools/call", "params": {"name": "consultar_pedido", "arguments": {"pedido_id": "Z9"}}},
        {"method": "resources/read", "params": {"uri": "loja://politicas"}},
        {"method": "prompts/get", "params": {"name": "resumir_pedido", "arguments": {"pedido_id": "A1"}}},
    ])
    assert tools["result"]["tools"][0]["name"] == "consultar_pedido"
    assert call["result"]["content"][0]["text"] == "A100: enviado"
    assert erro["result"]["isError"] is True          # erro da tool é resultado, não erro de protocolo
    assert "7 dias" in res["result"]["contents"][0]["text"]
    assert "A1" in prompt["result"]["messages"][0]["content"]["text"]


def test_c5_metodo_desconhecido_e_erro_jsonrpc():
    (resp,) = c5.conversar([{"method": "nada/existe"}])
    assert resp["error"]["code"] == -32601


def test_c5_mcp_json_referencia_segredo_por_variavel():
    bruto = c5.MCP_JSON.read_text(encoding="utf-8")
    assert "${LOJA_API_TOKEN}" in bruto and "${WAREHOUSE_MCP_TOKEN}" in bruto
    env = {"CLAUDE_PROJECT_DIR": "/r", "LOJA_API_TOKEN": "t1", "WAREHOUSE_MCP_TOKEN": "t2"}
    servers = c5.carregar_mcp_json(env=env)
    assert servers["pedidos"]["env"]["LOJA_API_TOKEN"] == "t1"
    assert servers["data-warehouse"]["headers"]["Authorization"] == "Bearer t2"


def test_c5_variavel_faltando_falha_cedo():
    with pytest.raises(KeyError, match="LOJA_API_TOKEN"):
        c5.carregar_mcp_json(env={"CLAUDE_PROJECT_DIR": "/r"})


# (6) validador de portabilidade -------------------------------------------------------
@pytest.mark.parametrize(("nome", "trecho"), [
    ("SKILL.md com path da autora", "path absoluto"),
    ("SKILL.md com path relativo", "script sem"),
    (".mcp.json com credencial", "segredo"),
    ("settings com api_key", "segredo"),
])
def test_c6_reprova_os_bugs_da_tarefa_cumulativa(nome, trecho):
    assert any(trecho in p for p in c6.validar(c6.RUINS[nome]))


@pytest.mark.parametrize("texto", [
    "Run: ${CLAUDE_PLUGIN_ROOT}/scripts/validate.sh",
    "Run: ${CLAUDE_PROJECT_DIR}/scripts/validate-migration.sh",
    '"headers": {"Authorization": "Bearer ${TOKEN}"}',
    '"env": {"API_KEY": "${API_KEY}"}',
])
def test_c6_aprova_o_jeito_portavel(texto):
    assert c6.validar(texto) == []


def test_c6_windows_tambem_e_path_absoluto():
    assert c6.validar(r"python C:\Users\ana\hook.py")


def test_c6_exemplos_do_exercicio_passam():
    assert all(p == [] for p in c6.validar_pasta(c4.EXEMPLOS).values())


# (7) transport e scope ---------------------------------------------------------------
@pytest.mark.parametrize(("descricao", "esperado"), [
    ("testar um server que estou escrevendo, só aqui", ("stdio", "local")),
    ("data warehouse da empresa para o time do repo", ("http", "project")),
    ("linter local que todo clone do repo deve ter", ("stdio", "project")),
    ("meu server de notas pessoais, em todo projeto", ("stdio", "user")),
    ("GitHub MCP (remoto) para mim, em todo projeto", ("http", "user")),
    ("server de compliance que o admin exige", ("http", "managed")),
])
def test_c7_transport_e_scope_sao_decisoes_independentes(descricao, esperado):
    assert c7.escolher(c7.CASOS[descricao]) == esperado
