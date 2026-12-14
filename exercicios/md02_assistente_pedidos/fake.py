"""Cliente falso do md02: segue um ROTEIRO de respostas e valida o histórico como a API.

Por que roteiro: tool use é uma conversa em vários turnos. O teste diz "primeiro o modelo
pede a tool X, depois responde Y" e confere o que o SEU código mandou em cada turno.

O que ele imita da API real (e que a prova cobra):
- 400 se um `tool_use` não ganhar `tool_result` com o mesmo id no turno user seguinte;
- 400 se um thinking block voltar editado ou faltando num turno com tool;
- 400 com `temperature`/`top_p`/`top_k` ou `budget_tokens`;
- streaming por eventos (`create(stream=True)`), com opção de "derrubar" a conexão;
- prompt caching: `cache_creation_input_tokens` na 1ª vez, `cache_read_input_tokens` depois.
"""

from __future__ import annotations

import copy
import json
import math
import sys
from types import SimpleNamespace
from typing import Callable


class FakeBadRequest(Exception):
    """Faz o papel de `anthropic.BadRequestError` (HTTP 400)."""


# ---- construtores de blocos e mensagens (mesma forma dos objetos do SDK) ---------------
def texto(t: str):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_: str, nome: str, entrada: dict):
    return SimpleNamespace(type="tool_use", id=id_, name=nome, input=entrada)


def thinking(t: str, assinatura: str):
    return SimpleNamespace(type="thinking", thinking=t, signature=assinatura)


def mensagem(*blocos, stop_reason: str | None = None, entrada: int = 100, saida: int = 20):
    if stop_reason is None:
        stop_reason = "tool_use" if any(b.type == "tool_use" for b in blocos) else "end_turn"
    return SimpleNamespace(
        content=list(blocos), stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=entrada, output_tokens=saida,
                              cache_creation_input_tokens=0, cache_read_input_tokens=0),
    )


def _campo(bloco, nome, padrao=None):
    """Blocos podem ser dict (montados por você) ou objeto (vindos do SDK)."""
    return bloco.get(nome, padrao) if isinstance(bloco, dict) else getattr(bloco, nome, padrao)


def _blocos(msg: dict) -> list:
    c = msg["content"]
    return [{"type": "text", "text": c}] if isinstance(c, str) else list(c)


# ---- streaming ----------------------------------------------------------------------------
def _ev(tipo: str, **kw):
    return SimpleNamespace(type=tipo, **kw)


def eventos_de(msg) -> list:
    """Converte uma mensagem pronta na sequência de eventos SSE que a API mandaria."""
    eventos = [_ev("message_start", message=SimpleNamespace(content=[]))]
    for i, b in enumerate(msg.content):
        if b.type == "text":
            eventos.append(_ev("content_block_start", index=i, content_block=texto("")))
            for k in range(0, len(b.text), 8):
                eventos.append(_ev("content_block_delta", index=i,
                                   delta=SimpleNamespace(type="text_delta", text=b.text[k:k + 8])))
        elif b.type == "tool_use":
            eventos.append(_ev("content_block_start", index=i,
                               content_block=tool_use(b.id, b.name, {})))
            bruto = json.dumps(b.input)  # o input chega como JSON PARCIAL, em pedaços
            for k in range(0, len(bruto), 5):
                eventos.append(_ev("content_block_delta", index=i, delta=SimpleNamespace(
                    type="input_json_delta", partial_json=bruto[k:k + 5])))
        elif b.type == "thinking":
            eventos.append(_ev("content_block_start", index=i, content_block=thinking("", "")))
            eventos.append(_ev("content_block_delta", index=i,
                               delta=SimpleNamespace(type="thinking_delta", thinking=b.thinking)))
            eventos.append(_ev("content_block_delta", index=i,
                               delta=SimpleNamespace(type="signature_delta", signature=b.signature)))
        eventos.append(_ev("content_block_stop", index=i))
    eventos.append(_ev("message_delta", delta=SimpleNamespace(stop_reason=msg.stop_reason)))
    eventos.append(_ev("message_stop"))
    return eventos


class FakeEventStream:
    def __init__(self, eventos: list, cair_apos: int | None = None):
        self._eventos = eventos
        self._cair_apos = cair_apos

    def __iter__(self):
        for n, e in enumerate(self._eventos):
            if self._cair_apos is not None and n == self._cair_apos:
                raise ConnectionError("conexão caiu no meio do stream")
            yield e


# ---- o cliente ----------------------------------------------------------------------------
Roteiro = list  # lista de mensagens, ou de funções kw -> mensagem


class FakeClient:
    def __init__(self, roteiro: Roteiro | None = None, *, quedas: list[int | None] | None = None):
        self.chamadas: list[tuple[str, dict]] = []
        self._roteiro = list(roteiro or [])
        self._quedas = list(quedas or [])          # uma entrada por chamada com stream=True
        self._thinking_emitido: dict[str, list] = {}  # tool_use_id -> thinking blocks originais
        self._prefixos_em_cache: set[str] = set()
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.messages = SimpleNamespace(count_tokens=self._count_tokens)

    def _create(self, **kw):
        self.chamadas.append(("create", copy.deepcopy(kw)))
        self._validar(kw)
        if not self._roteiro:
            raise AssertionError("o roteiro do FakeClient acabou: o código chamou a API demais")
        proxima = self._roteiro.pop(0)
        msg = proxima(kw) if callable(proxima) else copy.deepcopy(proxima)
        self._registrar_thinking(msg)
        self._aplicar_cache(kw, msg)
        if kw.get("stream"):
            queda = self._quedas.pop(0) if self._quedas else None
            return FakeEventStream(eventos_de(msg), cair_apos=queda)
        return msg

    def _count_tokens(self, **kw):
        self.chamadas.append(("count_tokens", copy.deepcopy(kw)))
        bruto = json.dumps([kw.get("system"), kw.get("tools"), kw["messages"]], default=str)
        return SimpleNamespace(input_tokens=max(1, math.ceil(len(bruto) / 4)))

    # ---- validações que a API real faz --------------------------------------------------
    def _validar(self, kw: dict) -> None:
        for p in ("temperature", "top_p", "top_k"):
            if p in kw:
                raise FakeBadRequest(f"{p} não é aceito neste modelo")
        if "budget_tokens" in (kw.get("thinking") or {}):
            raise FakeBadRequest("budget_tokens não é aceito: use thinking adaptive + effort")
        msgs = kw["messages"]
        if msgs and msgs[-1]["role"] == "assistant":
            raise FakeBadRequest("prefill (última mensagem assistant) não é aceito")
        for i, m in enumerate(msgs):
            if m["role"] != "assistant":
                continue
            ids = [_campo(b, "id") for b in _blocos(m) if _campo(b, "type") == "tool_use"]
            if not ids:
                continue
            seguinte = msgs[i + 1] if i + 1 < len(msgs) else None
            respondidos = {_campo(b, "tool_use_id") for b in _blocos(seguinte)
                           if _campo(b, "type") == "tool_result"} if seguinte else set()
            if set(ids) - respondidos:
                raise FakeBadRequest(
                    f"tool_use sem tool_result no turno user seguinte: {sorted(set(ids) - respondidos)}")
            self._validar_thinking(m, ids)

    def _validar_thinking(self, msg: dict, ids: list[str]) -> None:
        originais = next((self._thinking_emitido[i] for i in ids if i in self._thinking_emitido), [])
        devolvidos = [(_campo(b, "thinking"), _campo(b, "signature"))
                      for b in _blocos(msg) if _campo(b, "type") == "thinking"]
        if originais and devolvidos != originais:
            raise FakeBadRequest("thinking blocks precisam voltar completos e sem alteração")

    def _registrar_thinking(self, msg) -> None:
        pensado = [(b.thinking, b.signature) for b in msg.content if b.type == "thinking"]
        for b in msg.content:
            if b.type == "tool_use" and pensado:
                self._thinking_emitido[b.id] = pensado

    def _aplicar_cache(self, kw: dict, msg) -> None:
        """Cacheia o prefixo (tools + system) até o ÚLTIMO bloco com cache_control."""
        system = kw.get("system")
        blocos = [*(kw.get("tools") or []), *(system if isinstance(system, list) else [])]
        marcados = [i for i, b in enumerate(blocos) if "cache_control" in b]
        if not marcados:
            return
        prefixo = json.dumps(blocos[: marcados[-1] + 1], sort_keys=True, default=str)
        tamanho = math.ceil(len(prefixo) / 4)
        if prefixo in self._prefixos_em_cache:
            msg.usage.cache_read_input_tokens = tamanho
        else:
            self._prefixos_em_cache.add(prefixo)
            msg.usage.cache_creation_input_tokens = tamanho


def escolher_cliente(roteiro: Roteiro, **kw):
    """Cliente falso com o roteiro; com `--live` na linha de comando, o cliente real."""
    if "--live" in sys.argv:
        from playground import get_client

        return get_client()
    return FakeClient(roteiro, **kw)


Executor = Callable[[str, dict], str]
