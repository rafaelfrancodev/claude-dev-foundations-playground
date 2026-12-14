"""(5) Os 4 níveis de teste, um bug que só o integration test pega, e um trace.

| Nível       | Isola                                   | Não enxerga               |
| unit        | uma função (parser, montar_prompt)      | como as peças se encaixam |
| functional  | uma chamada ao modelo, formato certo    | o sistema em volta        |
| integration | a EMENDA entre dois componentes          | o fluxo inteiro           |
| end-to-end  | o fluxo como o usuário roda             | ONDE quebrou (-> trace)   |

O bug: `buscar_trechos` devolve list[dict]; `montar_prompt` espera str. Cada um passa no
próprio unit test. Ligados direto, o prompt leva o repr da lista, o modelo responde de memória
e o parser quebra 2 passos depois. Só o integration test aponta a emenda.

Rode:  uv run python -m exercicios.md04_resumidor_producao.c5_niveis_teste
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Callable

from playground import FALLBACK, MODEL, texto_da_resposta

from .fake import FakeClient, mensagem

BASE = {"ata-42": ["A reunião aprovou o orçamento de 2027.", "Ana envia a ata até sexta."]}


# ---- os componentes -------------------------------------------------------------------
def buscar_trechos(doc_id: str) -> list[dict]:          # retrieval
    return [{"texto": t, "pos": i} for i, t in enumerate(BASE[doc_id])]


def montar_prompt(contexto: str) -> str:                # espera TEXTO
    return (f"<documento>\n{contexto}\n</documento>\n"
            'Resuma em JSON: {"resumo": "...", "action_items": [{"item": "...", "dono": "..."}]}')


def juntar_trechos(trechos: list[dict]) -> str:         # o adaptador que faltava na emenda
    return "\n".join(t["texto"] for t in sorted(trechos, key=lambda t: t["pos"]))


def chamar_modelo(client, prompt: str) -> str:
    msg = client.beta.messages.create(model=MODEL, max_tokens=1024, **FALLBACK,
                                      messages=[{"role": "user", "content": prompt}])
    return texto_da_resposta(msg)


def parsear(texto: str) -> dict:
    dados = json.loads(texto)
    return {"resumo": dados["resumo"], "action_items": dados["action_items"]}  # KeyError se faltar


# ---- trace: cada passo, com saída, tempo e erro --------------------------------------
@dataclass
class Passo:
    nome: str
    saida: str
    ms: float
    erro: str | None = None


@dataclass
class Trace:
    passos: list[Passo] = field(default_factory=list)

    def rodar(self, nome: str, fn: Callable, *args):
        inicio = time.perf_counter()
        try:
            saida = fn(*args)
        except Exception as e:
            self.passos.append(Passo(nome, "", (time.perf_counter() - inicio) * 1000, f"{type(e).__name__}: {e}"))
            raise
        self.passos.append(Passo(nome, repr(saida)[:70], (time.perf_counter() - inicio) * 1000))
        return saida

    def __str__(self):
        return "\n".join(f"  {i}. {p.nome:<15} {p.ms:6.2f} ms  " + (f"ERRO {p.erro}" if p.erro else p.saida)
                         for i, p in enumerate(self.passos, 1))


def resumir(client, doc_id: str, *, corrigido: bool, trace: Trace | None = None) -> dict:
    t = trace or Trace()
    trechos = t.rodar("buscar_trechos", buscar_trechos, doc_id)
    contexto = t.rodar("juntar_trechos", juntar_trechos, trechos) if corrigido else trechos  # <- a emenda
    prompt = t.rodar("montar_prompt", montar_prompt, contexto)
    texto = t.rodar("chamar_modelo", chamar_modelo, client, prompt)
    return t.rodar("parsear", parsear, texto)


# ---- o integration test, como função: o contrato da emenda retrieval -> prompt --------
def emenda_ok(corrigido: bool, doc_id: str = "ata-42") -> bool:
    trechos = buscar_trechos(doc_id)
    prompt = montar_prompt(juntar_trechos(trechos) if corrigido else trechos)
    return all(f"\n{t['texto']}" in prompt for t in trechos) and "{'" not in prompt


def modelo_falso(kw: dict):
    """Com contexto bom, resume. Com contexto malformado, 'responde de memória' (sem os campos)."""
    prompt = kw["messages"][0]["content"]
    if "{'texto'" in prompt:
        return mensagem('{"resposta": "Atas costumam registrar decisões e responsáveis."}')
    return mensagem(json.dumps({"resumo": "Orçamento de 2027 aprovado.",
                                "action_items": [{"item": "enviar a ata", "dono": "Ana"}]}, ensure_ascii=False))


if __name__ == "__main__":
    for corrigido in (False, True):
        trace = Trace()
        try:
            r = resumir(FakeClient([modelo_falso]), "ata-42", corrigido=corrigido, trace=trace)
            print(f"corrigido={corrigido}: e2e OK -> {r}")
        except Exception:
            print(f"corrigido={corrigido}: e2e FALHOU. O trace mostra onde:")
        print(trace)
        print(f"  integration test da emenda: {'passa' if emenda_ok(corrigido) else 'FALHA'}\n")
