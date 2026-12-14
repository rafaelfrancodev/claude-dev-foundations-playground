"""(4) Graders: escolha pelo FORMATO da saída.

| Saída                        | Grader          | Pega                         | Fraqueza                      |
| um valor certo (label)       | exact match     | resposta errada, custo ~0    | reprova paráfrase             |
| estruturada (JSON, faixa)    | code check      | JSON inválido, campo faltando| "bem formado" ≠ "bom"         |
| aberta (resumo, tom)         | LLM-as-judge    | fidelidade, completude       | caro, ruidoso: CALIBRE        |

Rode:  uv run python -m exercicios.md04_resumidor_producao.c4_graders
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from playground import FALLBACK, MODEL, texto_da_resposta

from .fake import FakeClient, mensagem


def escolher_grader(formato: str) -> str:
    return {"label": "exact match", "estruturada": "code check", "aberta": "llm judge"}[formato]


# 1) exact match: a categoria do documento.
def exact_match(saida: str, esperado: str) -> bool:
    return saida.strip().lower() == esperado.strip().lower()


# 2) code check: a forma do JSON. Não diz se o conteúdo está certo.
def code_check(saida: str) -> list[str]:
    try:
        dados = json.loads(saida)
    except json.JSONDecodeError:
        return ["não é JSON"]
    problemas = []
    resumo = dados.get("resumo")
    if not isinstance(resumo, str) or not resumo:
        problemas.append("falta resumo")
    elif len(re.findall(r"[.!?](\s|$)", resumo)) > 2:
        problemas.append("resumo com mais de 2 frases")
    for item in dados.get("action_items", None) or []:
        if not item.get("dono"):
            problemas.append(f"action item sem dono: {item.get('item')!r}")
    if "action_items" not in dados:
        problemas.append("falta action_items")
    return problemas


# 3) LLM-as-judge: rubric com cada nota definida + raciocínio ANTES da nota.
RUBRIC = """Avalie se o RESUMO é fiel ao DOCUMENTO.
5 = todos os fatos e action items corretos, nada inventado
4 = correto, falta um detalhe secundário
3 = um fato importante faltando OU um dono errado
2 = um fato inventado ou uma data trocada
1 = não corresponde ao documento
Responda nesta ordem: <pontos_fortes>, <pontos_fracos>, <raciocinio> e só então <nota>1-5</nota>.
Sem o raciocínio antes, o modelo tende a dar uma nota segura do meio para tudo."""


@dataclass(frozen=True)
class Veredito:
    nota: int
    raciocinio: str

    @property
    def aprovado(self) -> bool:
        return self.nota >= 4


def judge(client, documento: str, resumo: str) -> Veredito:
    msg = client.beta.messages.create(
        model=MODEL, max_tokens=2048, **FALLBACK,
        messages=[{"role": "user", "content":
                   f"{RUBRIC}\n<documento>{documento}</documento>\n<resumo>{resumo}</resumo>"}],
    )
    texto = texto_da_resposta(msg)
    nota = re.search(r"<nota>\s*([1-5])\s*</nota>", texto)
    if not nota:
        raise ValueError("judge não devolveu <nota>: trate como falha do grader, não como nota 0")
    raciocinio = re.search(r"<raciocinio>(.*?)</raciocinio>", texto, re.S)
    return Veredito(int(nota.group(1)), raciocinio.group(1).strip() if raciocinio else "")


def calibrar(client, casos_rotulados: list[tuple[str, str, bool]], *, minimo: float = 0.8) -> tuple[float, bool]:
    """Roda o judge em casos que um HUMANO já rotulou (aprovado ou não) e mede a concordância.
    Abaixo do mínimo: ajuste a rubric e meça de novo. Sem isso, a nota é chute com cara de número."""
    acertos = sum(judge(client, doc, resumo).aprovado == humano for doc, resumo, humano in casos_rotulados)
    concordancia = acertos / len(casos_rotulados)
    return concordancia, concordancia >= minimo


def resposta_do_judge(nota: int, raciocinio: str = "confere fatos e donos") -> object:
    """Para o cliente falso: uma resposta no formato que a rubric pede."""
    return mensagem(f"<pontos_fortes>...</pontos_fortes><pontos_fracos>...</pontos_fracos>"
                    f"<raciocinio>{raciocinio}</raciocinio><nota>{nota}</nota>")


if __name__ == "__main__":
    print("exact match:", exact_match(" Contrato ", "contrato"), exact_match("é um contrato", "contrato"))
    print("code check (ok):  ", code_check('{"resumo": "Reunião aprovou o orçamento.", '
                                            '"action_items": [{"item": "enviar ata", "dono": "Ana"}]}'))
    print("code check (ruim):", code_check('{"resumo": "A. B. C.", "action_items": [{"item": "x"}]}'))

    doc = "Pedido feito em 3 de março, entregue em 12 de abril."
    v = judge(FakeClient([resposta_do_judge(2, "a data do pedido foi trocada pela de entrega")]),
              doc, "Pedido feito em 12 de abril.")
    print(f"judge: nota {v.nota} -> aprovado={v.aprovado} ({v.raciocinio})")

    rotulados = [(doc, "r1", True), (doc, "r2", False), (doc, "r3", True), (doc, "r4", False), (doc, "r5", True)]
    judge_ruidoso = FakeClient([resposta_do_judge(n) for n in (4, 4, 3, 4, 5)])  # erra 3 de 5
    print("calibration:", calibrar(judge_ruidoso, rotulados))
