"""(8) A mesma tarefa como chamada única, workflow e agent.

Tarefa: "responder ao cliente sobre o pedido". Suba de padrão só quando o mais simples
não dá conta da variabilidade:  chamada única -> workflow -> agent.

Rode (offline):  uv run python -m exercicios.md02_assistente_pedidos.c8_padroes
"""

from __future__ import annotations

import json
from typing import Callable

from playground import FALLBACK, MODEL, texto_da_resposta

from . import loja
from .c3_tool_loop import rodar_loop
from .fake import FakeClient, mensagem, texto, tool_use

Aprovador = Callable[[str, dict], bool]


# 1) Chamada única: os dados já estão em mãos; o modelo só redige.
def chamada_unica(client, pergunta: str, dados_do_pedido: dict) -> str:
    msg = client.beta.messages.create(
        model=MODEL, max_tokens=1024, **FALLBACK,
        messages=[{"role": "user", "content": f"<pedido>{json.dumps(dados_do_pedido)}</pedido>\n"
                                              f"Responda ao cliente: {pergunta}"}],
    )
    return texto_da_resposta(msg)


# 2) Workflow: os PASSOS são do seu código (enumeráveis, auditáveis); o modelo entra num passo.
def workflow(client, pergunta: str, pedido_id: str) -> str:
    dados = json.loads(loja.executar("buscar_pedido", {"pedido_id": pedido_id}))   # passo 1
    if dados["status"] == "enviado":                                                 # passo 2 (regra)
        dados = json.loads(loja.executar("rastrear_entrega", {"pedido_id": pedido_id}))
    return chamada_unica(client, pergunta, dados)                                    # passo 3


# 3) Agent: objetivo + tools; o MODELO escolhe o caminho. Com HITL e exit condition.
def com_hitl(aprovar: Aprovador, executar=loja.executar):
    """Embrulha o executor: tool destrutiva só roda com aprovação humana."""
    def executar_com_aprovacao(nome: str, entrada: dict) -> str:
        if nome in loja.DESTRUTIVAS and not aprovar(nome, entrada):
            # Vira tool_result com is_error (c3): o modelo sabe que foi barrado e explica ao cliente.
            raise PermissionError("rejeitado pelo revisor humano")
        return executar(nome, entrada)
    return executar_com_aprovacao


def agent(client, pergunta: str, aprovar: Aprovador, max_turnos: int = 6) -> str:
    resposta, _ = rodar_loop(client, pergunta, executar=com_hitl(aprovar), max_turnos=max_turnos)
    return resposta


def escolher_padrao(*, dados_ja_disponiveis: bool, passos_enumeraveis: bool) -> str:
    if dados_ja_disponiveis:
        return "chamada única"
    if passos_enumeraveis:
        return "workflow"
    return "agent"


if __name__ == "__main__":
    pergunta = "Onde está meu pedido A100?"
    resp = mensagem(texto("Seu pedido A100 está no CD São Paulo, previsão 18/12."))
    print("chamada única:", chamada_unica(FakeClient([resp]), pergunta, loja.PEDIDOS["A100"]))
    print("workflow:     ", workflow(FakeClient([resp]), pergunta, "A100"))

    roteiro = [
        mensagem(tool_use("toolu_1", "cancelar_pedido", {"pedido_id": "A200"})),
        mensagem(texto("O cancelamento do A200 precisa de aprovação e foi recusado; vou encaminhar.")),
    ]
    negar = lambda nome, entrada: (print(f"  [HITL] aprovar {nome}({entrada})? não"), False)[1]
    print("agent:        ", agent(FakeClient(roteiro), "Cancela o A200", aprovar=negar))
    print("  status do A200 continua:", loja.PEDIDOS["A200"]["status"])
