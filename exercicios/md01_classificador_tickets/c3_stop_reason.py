"""(3) Tratar stop_reason: ler o motivo da parada ANTES de ler o conteúdo.

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c3_stop_reason
"""

from __future__ import annotations

from dataclasses import dataclass

from playground import FALLBACK, MODEL, texto_da_resposta

from .c7_shots import montar_prompt
from .fake import FakeClient

# stop_reason -> o que a aplicação faz. É exatamente isso que a prova cobra.
ACOES = {
    "end_turn": "usar a resposta",
    "max_tokens": "cortada pelo SEU limite: aumentar max_tokens ou pedir continuação",
    "model_context_window_exceeded": "cortada porque a JANELA encheu: aparar/resumir o histórico",
    "refusal": "recusa: não usar como saída; registrar e tentar fallback",
}


@dataclass(frozen=True)
class Tratado:
    stop_reason: str
    acao: str
    texto: str = ""          # só preenchido quando a resposta é utilizável

    @property
    def utilizavel(self) -> bool:
        return self.stop_reason == "end_turn"


def tratar(msg) -> Tratado:
    acao = ACOES.get(msg.stop_reason, f"tratar '{msg.stop_reason}' em outro fluxo (tool_use etc.)")
    if msg.stop_reason != "end_turn":
        # Texto parcial de uma resposta cortada ou recusada não é saída válida: não devolvemos.
        return Tratado(msg.stop_reason, acao)
    return Tratado(msg.stop_reason, acao, texto_da_resposta(msg))


def classificar(client, ticket: str, max_tokens: int = 1024) -> Tratado:
    msg = client.beta.messages.create(
        model=MODEL, max_tokens=max_tokens,
        messages=[{"role": "user", "content": montar_prompt(ticket)}], **FALLBACK,
    )
    return tratar(msg)


if __name__ == "__main__":
    for motivo in ACOES:
        t = classificar(FakeClient(stop_reason=motivo), "Fui cobrado duas vezes.")
        print(f"{motivo:<31} utilizável={t.utilizavel!s:<5} -> {t.acao}  {t.texto!r}")
