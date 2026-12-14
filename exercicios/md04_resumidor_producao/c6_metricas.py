"""(6) Instrumentar toda chamada (tokens, latency, erro) e calcular as alavancas de custo.

A pergunta deixa de ser "por que a conta está alta?" e vira "qual passo, em qual request?".
Costuma ser um passo só com quase todo o gasto.

Prompt caching: escrita 1.25x o input (TTL 5 min), leitura 0.1x. Só compensa se houver leitura.
Batches API: 50% do preço; soma com caching. Troca latency por custo (até 24 h).

Rode:  uv run python -m exercicios.md04_resumidor_producao.c6_metricas
"""

from __future__ import annotations

import statistics
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable

from .fake import FakeClient, mensagem

MTOK = 1_000_000
PRECO = {"entrada": 4.00, "saida": 20.00}  # US$/MTok do Opus 5.5 (ver md01)
ESCRITA_CACHE, LEITURA_CACHE, DESCONTO_BATCH = 1.25, 0.10, 0.50


@dataclass(frozen=True)
class Registro:
    passo: str
    entrada: int
    saida: int
    latency_ms: float
    erro: bool


class Metricas:
    def __init__(self, relogio: Callable[[], float] = time.perf_counter):
        self.registros: list[Registro] = []
        self._relogio = relogio

    def chamar(self, passo: str, fazer_chamada: Callable[[], object]):
        """Wrapper de TODA chamada: mede mesmo quando dá erro (erro também é métrica)."""
        inicio = self._relogio()
        try:
            resp = fazer_chamada()
        except Exception:
            self.registros.append(Registro(passo, 0, 0, (self._relogio() - inicio) * 1000, True))
            raise
        u = resp.usage
        self.registros.append(Registro(passo, u.input_tokens, u.output_tokens,
                                       (self._relogio() - inicio) * 1000, False))
        return resp

    def por_passo(self) -> dict[str, dict]:
        grupos: dict[str, list[Registro]] = defaultdict(list)
        for r in self.registros:
            grupos[r.passo].append(r)
        return {
            passo: {
                "chamadas": len(rs),
                "taxa_erro": sum(r.erro for r in rs) / len(rs),
                "tokens_entrada": sum(r.entrada for r in rs),
                "tokens_saida": sum(r.saida for r in rs),
                "latency_p50_ms": statistics.median(r.latency_ms for r in rs),
                "custo_usd": sum(r.entrada for r in rs) / MTOK * PRECO["entrada"]
                             + sum(r.saida for r in rs) / MTOK * PRECO["saida"],
            }
            for passo, rs in grupos.items()
        }


def custo_prefixo(tokens_prefixo: int, chamadas: int, *, com_cache: bool, escritas: int = 1,
                  preco_entrada: float = PRECO["entrada"]) -> float:
    """Custo só do PREFIXO repetido (system prompt + tools) em N chamadas dentro do TTL."""
    base = tokens_prefixo / MTOK * preco_entrada
    if not com_cache:
        return chamadas * base
    escritas = min(escritas, chamadas)
    return escritas * base * ESCRITA_CACHE + (chamadas - escritas) * base * LEITURA_CACHE


def economia_caching(tokens_prefixo: int, chamadas: int, **kw) -> float:
    """Positivo = economiza. Com 1 chamada é NEGATIVO: escrita custa 1.25x e ninguém lê."""
    return custo_prefixo(tokens_prefixo, chamadas, com_cache=False, **kw) - \
        custo_prefixo(tokens_prefixo, chamadas, com_cache=True, **kw)


def com_batch(custo: float) -> float:
    return custo * DESCONTO_BATCH


if __name__ == "__main__":
    tempo = iter(x / 1000 for x in range(0, 100_000, 350))  # relógio de mentira: 350 ms por leitura
    m = Metricas(relogio=lambda: next(tempo))
    client = FakeClient([mensagem("c", entrada=200, saida=5)] * 3
                        + [mensagem("r", entrada=12_000, saida=400)] * 3 + [500, 500, 500])
    for _ in range(3):
        m.chamar("classificar", lambda: client.beta.messages.create(messages=[]))
    for _ in range(4):
        try:
            m.chamar("resumir", lambda: client.with_options(max_retries=0).beta.messages.create(messages=[]))
        except Exception:
            pass
    for passo, d in m.por_passo().items():
        print(f"{passo:<12} chamadas={d['chamadas']} erro={d['taxa_erro']:.0%} "
              f"in={d['tokens_entrada']:>6} out={d['tokens_saida']:>4} p50={d['latency_p50_ms']:.0f}ms "
              f"US$ {d['custo_usd']:.4f}")

    print("\nprefixo de 5.000 tokens:")
    for n in (1, 2, 10, 1000):
        sem = custo_prefixo(5_000, n, com_cache=False)
        com = custo_prefixo(5_000, n, com_cache=True)
        print(f"  {n:>5} chamadas: sem cache US$ {sem:8.4f} | com cache US$ {com:8.4f} "
              f"| + batch US$ {com_batch(com):8.4f} | economia cache {economia_caching(5_000, n):+.4f}")
