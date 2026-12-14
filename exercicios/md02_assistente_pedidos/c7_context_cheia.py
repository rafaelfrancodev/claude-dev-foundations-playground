"""(7) Context cheia: medir antes e escolher a estratégia certa.

| Estratégia  | Quando                                                   | O que se perde              |
| pruning     | o caminho recente foi improdutivo / ruído de debug       | o trabalho após o corte     |
| compaction  | perto do teto, mas quer continuar a MESMA tarefa         | o que o resumo não capturou |
| sessão nova | a próxima tarefa é totalmente diferente                  | tudo (persista o que importa)|
| subagent    | subtarefa autocontida, exploração longa, resposta curta  | os passos intermediários    |

Rode (offline):  uv run python -m exercicios.md02_assistente_pedidos.c7_context_cheia
"""

from __future__ import annotations

from dataclasses import dataclass

from playground import FALLBACK, MODEL, texto_da_resposta

from .fake import FakeClient, mensagem, texto

# Orçamento do TIME (custo/latência), não o limite do modelo (1M). A prova separa os dois.
ORCAMENTO_DO_TIME = 40_000

# O prompt do sumarizador decide o que o agent vai saber depois.
PROMPT_COMPACTION_RUIM = "Resuma a conversa."
PROMPT_COMPACTION_BOM = (
    "Resuma a conversa para continuar o atendimento. Preserve: todos os IDs de pedido citados, "
    "o que o cliente pediu, cada ação já executada (e o resultado), decisões tomadas, "
    "erros que apareceram e como foram resolvidos, e o que falta fazer."
)


@dataclass(frozen=True)
class Situacao:
    proxima_tarefa_e_outra: bool = False
    caminho_recente_improdutivo: bool = False
    subtarefa_autocontida: bool = False
    perto_do_teto: bool = False


def escolher_estrategia(s: Situacao) -> str:
    # A ordem importa: tarefa nova não precisa de nada do passado; lixo recente se corta
    # antes de resumir (senão o resumo carrega o lixo); subtarefa se isola antes de lotar.
    if s.proxima_tarefa_e_outra:
        return "sessão nova"
    if s.caminho_recente_improdutivo:
        return "pruning"
    if s.subtarefa_autocontida:
        return "subagent"
    if s.perto_do_teto:
        return "compaction"
    return "nada a fazer"


def medir(client, messages: list[dict], *, system: str | None = None, tools: list | None = None) -> int:
    """Mede a requisição inteira ANTES de enviar (count_tokens é gratuito, sem inferência)."""
    extras = {k: v for k, v in (("system", system), ("tools", tools)) if v}
    return client.messages.count_tokens(model=MODEL, messages=messages, **extras).input_tokens


def compactar(client, messages: list[dict]) -> list[dict]:
    """Compaction no cliente: troca o histórico por um resumo feito com o prompt BOM."""
    transcricao = "\n".join(f"{m['role']}: {m['content']}" for m in messages
                            if isinstance(m["content"], str))
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=2048, **FALLBACK,
        messages=[{"role": "user", "content":
                   f"{PROMPT_COMPACTION_BOM}\n<conversa>\n{transcricao}\n</conversa>"}],
    )
    return [{"role": "user", "content": f"<resumo_anterior>{texto_da_resposta(resp)}</resumo_anterior>"}]


if __name__ == "__main__":
    casos = {
        "cliente terminou o pedido e agora quer falar de outra conta": Situacao(proxima_tarefa_e_outra=True),
        "15 tentativas falhas de rastrear com o ID errado": Situacao(caminho_recente_improdutivo=True, perto_do_teto=True),
        "varrer 300 pedidos atrás de atrasos e trazer só a lista": Situacao(subtarefa_autocontida=True),
        "atendimento longo, mesma reclamação, perto do orçamento": Situacao(perto_do_teto=True),
    }
    for descricao, s in casos.items():
        print(f"{escolher_estrategia(s):<13} <- {descricao}")

    client = FakeClient([mensagem(texto("Pedido A100: cliente quer rastreio; já rastreado (CD SP)."))])
    historico = [{"role": "user", "content": "Onde está o A100? " + "detalhe " * 3000},
                 {"role": "assistant", "content": "Está no CD São Paulo."}]
    orcamento_demo = 5_000  # menor que o do time, só para ver a compaction acontecer
    n = medir(client, historico)
    print(f"\n{n} tokens > orçamento de demo {orcamento_demo} -> compacta ANTES de enviar:")
    if n > orcamento_demo:
        print(" ", compactar(client, historico))
