"""(8) A mesma classificação em sync, streaming, async e Message Batches API.

Mais `decidir_async_ou_batch`: a pergunta é "tem alguém esperando?", não "quantas são?".

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c8_formas_de_chamar
"""

from __future__ import annotations

import asyncio
import time
from typing import Callable

from playground import FALLBACK, MODEL, texto_da_resposta

from .c7_shots import montar_prompt
from .fake import escolher_cliente, escolher_cliente_async


def params(ticket: str) -> dict:
    """Os MESMOS parâmetros nas quatro formas: o que muda é só o transporte."""
    return {
        "model": MODEL,
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": montar_prompt(ticket)}],
    }


# 1) Sync: envia e espera a resposta inteira.
def sync(client, ticket: str) -> str:
    return texto_da_resposta(client.beta.messages.create(**params(ticket), **FALLBACK))


# 2) Streaming: mesma geração, em pedaços (SSE). Não fica mais rápida nem mais barata;
#    só reduz a espera percebida.
def streaming(client, ticket: str, ao_receber: Callable[[str], None]) -> str:
    with client.beta.messages.stream(**params(ticket), **FALLBACK) as stream:
        for pedaco in stream.text_stream:
            ao_receber(pedaco)
        return texto_da_resposta(stream.get_final_message())


# 3) Async: várias chamadas em tempo real, concorrentes, sem bloquear a thread.
async def async_varios(async_client, tickets: list[str]) -> list[str]:
    async def um(ticket: str) -> str:
        msg = await async_client.beta.messages.create(**params(ticket), **FALLBACK)
        return texto_da_resposta(msg)

    return await asyncio.gather(*(um(t) for t in tickets))  # gather preserva a ordem


# 4) Batch: offline, até 24h, 50% mais barato. O vínculo é o custom_id, não a ordem.
#    (Sem FALLBACK aqui: params de batch são os do messages.create comum, sem stream.)
def enviar_batch(client, tickets: dict[str, str]) -> str:
    requests = [{"custom_id": cid, "params": params(t)} for cid, t in tickets.items()]
    return client.messages.batches.create(requests=requests).id


def aguardar_batch(client, batch_id: str, *, intervalo: float = 60,
                   dormir: Callable[[float], None] = time.sleep) -> None:
    while client.messages.batches.retrieve(batch_id).processing_status != "ended":
        dormir(intervalo)  # polling


def coletar_batch(client, batch_id: str) -> dict[str, str | None]:
    """custom_id -> texto (None se o item falhou, expirou ou foi cancelado)."""
    saida: dict[str, str | None] = {}
    for r in client.messages.batches.results(batch_id):
        ok = r.result.type == "succeeded"
        saida[r.custom_id] = texto_da_resposta(r.result.message) if ok else None
    return saida


def decidir_async_ou_batch(*, alguem_esperando: bool, prazo_horas: float | None = None) -> str:
    """Volume NÃO entra na decisão: 10.000 pedidos com usuário esperando continuam sendo async.

    - alguém esperando cada resposta  -> "async" (tempo real, concorrência)
    - ninguém esperando, prazo >= 24h -> "batch" (barato, pode levar até 24h)
    - ninguém esperando, prazo < 24h  -> "async" (batch costuma terminar em <1h, mas não garante)
    """
    if alguem_esperando:
        return "async"
    if prazo_horas is None or prazo_horas >= 24:
        return "batch"
    return "async"


if __name__ == "__main__":
    client = escolher_cliente()
    tickets = {"t-1": "Fui cobrado duas vezes.", "t-2": "O botão de salvar trava.",
               "t-3": "Vocês abrem no feriado?"}

    print("sync:     ", sync(client, tickets["t-1"]))
    print("streaming: ", end="")
    streaming(client, tickets["t-2"], lambda p: print(p, end="|", flush=True))
    print()
    print("async:    ", asyncio.run(async_varios(escolher_cliente_async(), list(tickets.values()))))

    batch_id = enviar_batch(client, tickets)
    aguardar_batch(client, batch_id, intervalo=0)
    print("batch:    ", coletar_batch(client, batch_id), "(ordem embaralhada, casada por custom_id)")

    print("\nchat com cliente esperando ->", decidir_async_ou_batch(alguem_esperando=True))
    print("reclassificar 20k tickets à noite ->", decidir_async_ou_batch(alguem_esperando=False))
