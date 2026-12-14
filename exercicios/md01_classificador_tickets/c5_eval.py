"""(5) Eval com dois corretores (code check + model-graded judge), barra e baseline.

O eval é o loop inteiro: casos → respostas → corretores → nota → decisão.
O judge é só UM dos corretores, o que julga significado.

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c5_eval
"""

from __future__ import annotations

from dataclasses import dataclass, field

from playground import FALLBACK, MODEL, texto_da_resposta

from .c4_non_determinism import classificar_texto, problemas_de_estrutura
from .fake import escolher_cliente

# Casos de teste (na vida real: dezenas de tickets reais, incluindo casos de borda).
CASOS = [
    "Fui cobrado duas vezes este mês.",
    "A tela de login trava depois do update.",
    "Quero o reembolso da fatura de março.",
    "Dá erro 500 quando salvo o relatório.",
    "Vocês abrem no feriado?",
    "O boleto veio com valor errado.",
    "Posso mudar o nome da minha empresa no cadastro?",
    "O app fecha sozinho e não funciona offline.",
]

BARRA = 0.90  # nota mínima para aprovar

RUBRICA = (
    "A categoria escolhida (billing, bug ou other) é a mais adequada para o ticket? "
    "Responda só PASS ou FAIL."
)


def judge(client, ticket: str, resposta: str, modelo_judge: str = MODEL) -> bool:
    """Model-graded judge: OUTRA chamada ao modelo avalia a resposta segundo a rubrica."""
    prompt = (f"<rubrica>{RUBRICA}</rubrica>\n<ticket>{ticket}</ticket>\n"
              f"<resposta>{resposta}</resposta>")
    msg = client.beta.messages.create(
        model=modelo_judge, max_tokens=1024,
        messages=[{"role": "user", "content": prompt}], **FALLBACK,
    )
    return texto_da_resposta(msg).strip().upper().startswith("PASS")


@dataclass
class Relatorio:
    aprovados: int = 0
    total: int = 0
    falhas: list[tuple[str, str]] = field(default_factory=list)  # (ticket, motivo)

    @property
    def nota(self) -> float:
        return self.aprovados / self.total if self.total else 0.0


def rodar_eval(client, casos: list[str], n_exemplos: int) -> Relatorio:
    rel = Relatorio()
    for ticket in casos:
        resposta = classificar_texto(client, ticket, n_exemplos)
        rel.total += 1
        if problemas := problemas_de_estrutura(resposta):      # corretor 1: code check
            rel.falhas.append((ticket, "estrutura: " + problemas[0]))
        elif not judge(client, ticket, resposta):              # corretor 2: judge
            rel.falhas.append((ticket, "judge: FAIL"))
        else:
            rel.aprovados += 1
    return rel


def decidir(nota: float, baseline: float | None, barra: float = BARRA) -> str:
    """Aprova só se passa da barra E não regride em relação à versão atual (baseline)."""
    if nota < barra:
        return f"reprovar: {nota:.0%} abaixo da barra {barra:.0%}"
    if baseline is not None and nota < baseline:
        return f"reprovar: regrediu ({nota:.0%} < baseline {baseline:.0%})"
    return f"aprovar: {nota:.0%}"


if __name__ == "__main__":
    client = escolher_cliente()
    baseline = rodar_eval(client, CASOS, n_exemplos=3)   # o que está em produção (multi-shot)
    print(f"baseline multi-shot: {baseline.nota:.0%} -> {decidir(baseline.nota, None)}")

    candidato = rodar_eval(client, CASOS, n_exemplos=0)  # proposta: zero-shot, mais barato
    print(f"candidato zero-shot: {candidato.nota:.0%} -> {decidir(candidato.nota, baseline.nota)}")
    for ticket, motivo in candidato.falhas:
        print(f"   - {ticket!r}: {motivo}")
