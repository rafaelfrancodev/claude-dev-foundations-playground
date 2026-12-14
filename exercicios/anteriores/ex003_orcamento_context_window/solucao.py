"""Exercício 003: orçamento de context window e aparo do histórico mais antigo.

A context window (1M tokens nos modelos atuais) precisa comportar a ENTRADA e a SAÍDA
da mesma requisição. Este exercício:
  1. diz se `tokens_de_entrada + max_tokens` cabe na janela;
  2. se não couber, remove os turnos mais antigos do histórico até caber.

Rode de verdade (só usa count_tokens, que é gratuito e não gera texto):
    uv run python -m exercicios.anteriores.ex003_orcamento_context_window.solucao
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from playground import MODEL, get_client

JANELA = 1_000_000  # context window dos modelos atuais (Fable/Opus/Sonnet/Haiku 5.x)
SAIDA_MAXIMA = 128_000  # teto de max_tokens dos modelos atuais

Mensagens = list[dict]
Contador = Callable[[Mensagens], int]


@dataclass(frozen=True)
class Orcamento:
    entrada: int
    max_tokens: int
    janela: int = JANELA

    @property
    def total(self) -> int:
        return self.entrada + self.max_tokens

    @property
    def cabe(self) -> bool:
        return self.total <= self.janela

    @property
    def excesso(self) -> int:
        """Quantos tokens passam da janela (0 se cabe)."""
        return max(0, self.total - self.janela)


def verificar_orcamento(tokens_de_entrada: int, max_tokens: int, janela: int = JANELA) -> Orcamento:
    """Monta o orçamento da requisição: entrada + saída reservada contra a janela.

    Por que somar `max_tokens`? Porque a janela inclui a saída. Se só a entrada coubesse,
    a API aceitaria a chamada, mas a geração poderia parar no meio com
    stop_reason == "model_context_window_exceeded".
    """
    if tokens_de_entrada < 0 or max_tokens < 1:
        raise ValueError("tokens_de_entrada >= 0 e max_tokens >= 1")
    if max_tokens > SAIDA_MAXIMA:
        raise ValueError(f"max_tokens passa do teto de saída do modelo ({SAIDA_MAXIMA})")
    return Orcamento(tokens_de_entrada, max_tokens, janela)


def _so_tool_result(msg: dict) -> bool:
    """Mensagem de user que só carrega tool_result (não pode abrir o histórico)."""
    conteudo = msg.get("content")
    return (
        msg.get("role") == "user"
        and isinstance(conteudo, list)
        and bool(conteudo)
        and all(b.get("type") == "tool_result" for b in conteudo)
    )


def _remover_turno_mais_antigo(mensagens: Mensagens) -> Mensagens:
    """Tira a mensagem mais antiga e o que ficaria órfão depois dela.

    O histórico precisa começar com uma mensagem `user` de verdade. Um `assistant` no
    começo, ou um `tool_result` sem o `tool_use` que o pediu, dá erro 400.
    """
    resto = mensagens[1:]
    while resto and (resto[0]["role"] != "user" or _so_tool_result(resto[0])):
        resto = resto[1:]
    return resto


def aparar_historico(
    mensagens: Mensagens, contar: Contador, max_tokens: int, janela: int = JANELA
) -> tuple[Mensagens, Orcamento]:
    """Remove os turnos mais antigos até `entrada + max_tokens` caber na janela.

    `contar` recebe a lista de mensagens e devolve os tokens de entrada da requisição
    inteira (system + tools + mensagens). Na prática é `count_tokens` da API; nos
    testes, uma função falsa.

    Levanta ValueError se nem a última mensagem sozinha couber: aí aparar não resolve,
    é caso de resumir (compaction) ou dividir a tarefa.
    """
    atual = list(mensagens)
    orcamento = verificar_orcamento(contar(atual), max_tokens, janela)
    while not orcamento.cabe:
        proximo = _remover_turno_mais_antigo(atual)
        if not proximo:
            raise ValueError(
                f"Nem o último turno cabe: faltam {orcamento.excesso} tokens. "
                "Resuma o conteúdo ou reduza max_tokens."
            )
        atual = proximo
        orcamento = verificar_orcamento(contar(atual), max_tokens, janela)
    return atual, orcamento


def contador_da_api(client, *, system: str | None = None, tools: list | None = None) -> Contador:
    """Contador real: mede a requisição inteira com count_tokens (gratuito, sem inferência)."""
    extras = {}
    if system:
        extras["system"] = system
    if tools:
        extras["tools"] = tools

    def contar(mensagens: Mensagens) -> int:
        return client.messages.count_tokens(model=MODEL, messages=mensagens, **extras).input_tokens

    return contar


if __name__ == "__main__":
    client = get_client()
    historico = []
    for i in range(1, 6):
        historico.append({"role": "user", "content": f"Pergunta {i}: " + "bla " * 200})
        historico.append({"role": "assistant", "content": f"Resposta {i}: " + "ok " * 200})
    historico.append({"role": "user", "content": "E agora, qual o resumo?"})

    contar = contador_da_api(client, system="Você é um assistente conciso.")
    inteiro = verificar_orcamento(contar(historico), max_tokens=1024)
    print(f"Histórico inteiro: {len(historico)} mensagens, {inteiro.entrada} tokens de entrada")

    # Janela de mentira, bem menor, só para ver o aparo acontecer.
    janela_demo = inteiro.total // 2
    aparado, orc = aparar_historico(historico, contar, max_tokens=1024, janela=janela_demo)
    print(f"Janela de demo: {janela_demo} tokens")
    print(f"Aparado: {len(aparado)} mensagens, {orc.entrada} + {orc.max_tokens} = {orc.total} (cabe={orc.cabe})")
    print(f"Começa em: {aparado[0]['content'][:20]!r}")
