"""(1) Design document de uma página: as 4 decisões ANTES de escrever código de produção.

  1. Critérios de sucesso  -> verificáveis; viram o eval
  2. Tratamento de falhas  -> retriable, terminal, refusal, e o que o usuário recebe
  3. Orçamento             -> custo por request, teto mensal, latency, reliability floor
  4. Fronteira de confiança -> o que vem de terceiros e o MENOR conjunto de ações

Rode:  uv run python -m exercicios.md04_resumidor_producao.c1_design_doc
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Criterio:
    descricao: str
    grader: str  # "exact match" | "code check" | "llm judge" (ver c4)


@dataclass(frozen=True)
class Orcamento:
    custo_por_request_usd: float
    teto_mensal_usd: float
    latency_p95_ms: int
    reliability_floor: str  # definido ANTES de otimizar custo


@dataclass(frozen=True)
class Fronteira:
    conteudo_nao_confiavel: list[str]  # quem mais pode escrever o que o agente lê
    acoes_permitidas: list[str]        # least privilege: só o que a tarefa exige


@dataclass
class DesignDoc:
    feature: str
    criterios_sucesso: list[Criterio]
    falhas: dict[str, str]  # situação -> o que o sistema faz
    orcamento: Orcamento
    fronteira: Fronteira
    fora_de_escopo: list[str] = field(default_factory=list)

    def problemas(self) -> list[str]:
        """O que impede alguém de CONFERIR o sistema pronto contra este documento."""
        p = []
        vagos = re.compile(r"\b(bom|boa|bem|adequad\w*|claro|de qualidade)\b", re.I)
        for c in self.criterios_sucesso:
            if vagos.search(c.descricao) and not re.search(r"\d", c.descricao):
                p.append(f"critério não verificável: {c.descricao!r}")
        for obrigatoria in ("retriable", "terminal", "refusal"):
            if not any(obrigatoria in k for k in self.falhas):
                p.append(f"falhas: não diz o que fazer em {obrigatoria}")
        if self.orcamento.custo_por_request_usd <= 0 or self.orcamento.latency_p95_ms <= 0:
            p.append("orçamento sem número")
        if not self.fronteira.conteudo_nao_confiavel:
            p.append("fronteira: nada é não confiável? (documento enviado pelo usuário é)")
        return p

    def casos_de_eval(self) -> list[tuple[str, str]]:
        """Cada critério vira um caso de eval com o grader certo: é assim que 'pronto' é medido."""
        return [(c.descricao, c.grader) for c in self.criterios_sucesso]

    def markdown(self) -> str:
        o, f = self.orcamento, self.fronteira
        linhas = [f"# Design: {self.feature}", "", "## 1. Critérios de sucesso"]
        linhas += [f"- {c.descricao} _(grader: {c.grader})_" for c in self.criterios_sucesso]
        linhas += ["", "## 2. Falhas"] + [f"- **{k}**: {v}" for k, v in self.falhas.items()]
        linhas += ["", "## 3. Orçamento",
                   f"- US$ {o.custo_por_request_usd:.4f}/request · teto US$ {o.teto_mensal_usd:,.0f}/mês",
                   f"- latency p95 ≤ {o.latency_p95_ms} ms · floor: {o.reliability_floor}",
                   "", "## 4. Fronteira de confiança",
                   f"- Não confiável: {', '.join(f.conteudo_nao_confiavel)}",
                   f"- Ações permitidas: {', '.join(f.acoes_permitidas)}"]
        if self.fora_de_escopo:
            linhas += ["", "Fora de escopo: " + "; ".join(self.fora_de_escopo)]
        return "\n".join(linhas)


RESUMIDOR = DesignDoc(
    feature="Resumidor de documentos",
    criterios_sucesso=[
        Criterio("Categoria do documento é uma de: contrato, ata, relatório", "exact match"),
        Criterio("Saída é JSON com resumo de até 2 frases e lista action_items com dono", "code check"),
        Criterio("Resumo fiel ao documento (nota ≥ 4 de 5 na rubric, judge calibrado)", "llm judge"),
    ],
    falhas={
        "retriable (429, 5xx, 529)": "backoff com jitter, respeita retry-after, até 4 tentativas",
        "terminal (400, 401, 403, 404)": "falha rápido, loga e mostra 'não foi possível resumir'",
        "refusal (HTTP 200)": "não usa a saída; registra a categoria e oferece revisão humana",
    },
    orcamento=Orcamento(custo_por_request_usd=0.02, teto_mensal_usd=3_000, latency_p95_ms=8_000,
                        reliability_floor="99% dos resumos em até 8 s, no máximo 4 tentativas"),
    fronteira=Fronteira(
        conteudo_nao_confiavel=["documento enviado pelo usuário", "páginas buscadas na web"],
        acoes_permitidas=["salvar_resumo (caminho fixo em /workspace/output/)"],
    ),
    fora_de_escopo=["enviar e-mail", "editar o documento original"],
)


if __name__ == "__main__":
    print(RESUMIDOR.markdown())
    print("\nproblemas:", RESUMIDOR.problemas() or "nenhum")
    ruim = DesignDoc("Resumidor v0", [Criterio("Resumir bem o documento", "llm judge")], {},
                     Orcamento(0, 0, 0, ""), Fronteira([], ["write_file", "send_email"]))
    print("v0 sem design:", ruim.problemas())
