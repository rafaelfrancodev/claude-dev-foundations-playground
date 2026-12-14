"""Cliente falso do mini-projeto: imita só o pedaço do SDK que os 8 arquivos usam.

Por que existe: para rodar tudo offline, sem chave e sem gastar tokens. Ele "classifica"
tickets por palavra-chave e imita os comportamentos que a prova cobra:

- non-determinism: a mesma entrada pode voltar com formatação diferente (sorteio);
- zero-shot com formato imprevisível: sem `<example>` no prompt, às vezes responde em prosa;
- stop_reason forçado (max_tokens, refusal, model_context_window_exceeded);
- streaming em pedaços, client async e Message Batches API com resultados fora de ordem.

As contagens de tokens são APROXIMADAS (≈ 4 caracteres por token). O tokenizer real
é outro: no modo `--live` quem conta é o `count_tokens` da API.
"""

from __future__ import annotations

import asyncio
import json
import math
import random
import re
import sys
from types import SimpleNamespace

CATEGORIAS = ("billing", "bug", "other")

_PALAVRAS_CHAVE = {
    "billing": ("cobr", "cartão", "fatura", "pagamento", "reembolso", "renova", "boleto"),
    "bug": ("erro", "botão", "não funciona", "trava", "falha", "quebr", "não faz nada", "500"),
}

# Tokenizers diferem entre gerações; aqui só um fator para a demo mostrar contagens diferentes.
_FATOR_TOKENIZER = {
    "claude-haiku-5-5": 1.0,
    "claude-sonnet-5-5": 1.0,
    "claude-opus-5-5": 1.1,
    "claude-fable-5-2": 1.1,
}


def categoria_por_regra(ticket: str) -> str:
    """O "modelo" do cliente falso: regra por palavra-chave."""
    t = ticket.lower()
    for categoria, palavras in _PALAVRAS_CHAVE.items():
        if any(p in t for p in palavras):
            return categoria
    return "other"


def tokens_aproximados(texto: str, modelo: str) -> int:
    return max(1, math.ceil(len(texto) / 4 * _FATOR_TOKENIZER.get(modelo, 1.0)))


def _texto_de(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict))


def _prompt_inteiro(kw: dict) -> str:
    system = kw.get("system") or ""
    return _texto_de(system) + "\n" + "\n".join(_texto_de(m["content"]) for m in kw["messages"])


def mensagem(texto: str, *, stop_reason: str = "end_turn", entrada: int = 0, saida: int = 0,
             stop_details=None):
    """Monta um objeto com a mesma forma de `Message` do SDK."""
    blocos = [SimpleNamespace(type="text", text=texto)] if texto else []
    return SimpleNamespace(
        content=blocos,
        stop_reason=stop_reason,
        stop_details=stop_details,
        usage=SimpleNamespace(input_tokens=entrada, output_tokens=saida),
    )


class FakeClient:
    """Grava cada chamada em `self.chamadas` como (endpoint, kwargs)."""

    def __init__(self, *, seed: int = 0, stop_reason: str = "end_turn"):
        self.chamadas: list[tuple[str, dict]] = []
        self.stop_reason = stop_reason
        self._rng = random.Random(seed)
        self.beta = SimpleNamespace(messages=_BetaMessages(self))
        self.messages = _Messages(self)

    # ---- o "modelo" -------------------------------------------------------------
    def responder(self, kw: dict):
        prompt = _prompt_inteiro(kw)
        entrada = tokens_aproximados(prompt, kw.get("model", ""))

        if "<rubrica>" in prompt:  # é uma chamada de judge (arquivo 5)
            texto = self._julgar(prompt)
            return mensagem(texto, entrada=entrada, saida=2)

        if self.stop_reason == "refusal":
            return mensagem("", stop_reason="refusal", entrada=entrada,
                            stop_details=SimpleNamespace(category="policy"))

        achados = re.findall(r'Ticket:\s*"([^"]*)"', prompt)
        ticket = achados[-1] if achados else prompt
        categoria = categoria_por_regra(ticket)
        texto = self._formatar(categoria, com_exemplos="<example>" in prompt)

        if self.stop_reason in ("max_tokens", "model_context_window_exceeded"):
            texto = texto[: len(texto) // 2]  # saída cortada no meio
        return mensagem(texto, stop_reason=self.stop_reason, entrada=entrada,
                        saida=tokens_aproximados(texto, ""))

    def _formatar(self, categoria: str, *, com_exemplos: bool) -> str:
        # Várias formas CORRETAS de dizer o mesmo: é isso que quebra teste de texto exato.
        jsons = [
            json.dumps({"category": categoria}),
            json.dumps({"category": categoria}, separators=(",", ":")),
            "{ " + f'"category": "{categoria}"' + " }",
        ]
        if com_exemplos:
            return self._rng.choice(jsons)
        # Zero-shot: a categoria vem certa, mas o formato é imprevisível.
        prosa = f"Esse ticket trata de {categoria}, então a categoria é {categoria}."
        return self._rng.choice(jsons + [prosa, prosa])

    def _julgar(self, prompt: str) -> str:
        ticket = re.search(r"<ticket>(.*?)</ticket>", prompt, re.S).group(1)
        resposta = re.search(r"<resposta>(.*?)</resposta>", prompt, re.S).group(1)
        achou = re.search(r'"category"\s*:\s*"(\w+)"', resposta)
        return "PASS" if achou and achou.group(1) == categoria_por_regra(ticket) else "FAIL"


class FakeStream:
    def __init__(self, final):
        self._final = final
        texto = "".join(b.text for b in final.content if b.type == "text")
        self.text_stream = iter([texto[i:i + 6] for i in range(0, len(texto), 6)])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self._final


class _BetaMessages:
    def __init__(self, outer: FakeClient):
        self._o = outer

    def create(self, **kw):
        self._o.chamadas.append(("create", kw))
        return self._o.responder(kw)

    def stream(self, **kw):
        self._o.chamadas.append(("stream", kw))
        return FakeStream(self._o.responder(kw))


class _Messages:
    def __init__(self, outer: FakeClient):
        self._o = outer
        self.batches = _Batches(outer)

    def count_tokens(self, **kw):
        self._o.chamadas.append(("count_tokens", kw))
        return SimpleNamespace(input_tokens=tokens_aproximados(_prompt_inteiro(kw), kw["model"]))


class _Batches:
    """Batch falso: fica `in_progress` na 1ª consulta e devolve os resultados embaralhados."""

    def __init__(self, outer: FakeClient):
        self._o = outer
        self._lotes: dict[str, dict] = {}

    def create(self, *, requests: list[dict]):
        self._o.chamadas.append(("batches.create", {"requests": requests}))
        ids = [r["custom_id"] for r in requests]
        if len(ids) != len(set(ids)):
            raise ValueError("custom_id repetido no batch")
        if any(r["params"].get("stream") for r in requests):
            raise ValueError("stream não é aceito dentro de batch")
        resultados = [
            SimpleNamespace(custom_id=r["custom_id"],
                            result=SimpleNamespace(type="succeeded",
                                                   message=self._o.responder(r["params"])))
            for r in requests
        ]
        self._o._rng.shuffle(resultados)  # a ordem NÃO é garantida
        lote_id = f"msgbatch_fake_{len(self._lotes) + 1:03d}"
        self._lotes[lote_id] = {"resultados": resultados, "consultas_ate_terminar": 1}
        return SimpleNamespace(id=lote_id, processing_status="in_progress")

    def retrieve(self, lote_id: str):
        lote = self._lotes[lote_id]
        if lote["consultas_ate_terminar"] > 0:
            lote["consultas_ate_terminar"] -= 1
            return SimpleNamespace(id=lote_id, processing_status="in_progress")
        return SimpleNamespace(id=lote_id, processing_status="ended")

    def results(self, lote_id: str):
        return iter(self._lotes[lote_id]["resultados"])


class FakeAsyncClient:
    """Imita `AsyncAnthropic`: mesmos métodos, mas com `await`."""

    def __init__(self, **kw):
        self._sync = FakeClient(**kw)
        self.chamadas = self._sync.chamadas
        sync = self._sync

        class _AsyncBetaMessages:
            async def create(self, **kw):
                sync.chamadas.append(("async.create", kw))
                await asyncio.sleep(0)  # devolve o controle ao event loop, como uma chamada de rede
                return sync.responder(kw)

        self.beta = SimpleNamespace(messages=_AsyncBetaMessages())


def escolher_cliente():
    """Cliente falso por padrão; o real só com `--live` na linha de comando (gasta tokens)."""
    if "--live" in sys.argv:
        from playground import get_client

        return get_client()
    return FakeClient(seed=1)


def escolher_cliente_async():
    if "--live" in sys.argv:
        from anthropic import AsyncAnthropic

        import playground  # noqa: F401  (carrega o .env com a chave)

        return AsyncAnthropic()
    return FakeAsyncClient(seed=1)
