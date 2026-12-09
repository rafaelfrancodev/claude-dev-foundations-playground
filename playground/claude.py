"""Cliente do Claude configurado a partir do .env.

Uso:
    from playground import get_client, MODEL, FALLBACK, texto_da_resposta

    client = get_client()
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=16000, **FALLBACK,
        messages=[{"role": "user", "content": "Oi"}],
    )
    print(texto_da_resposta(resp))
"""

from __future__ import annotations

import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

# Uma linha "ANTHROPIC_API_KEY=" vazia no .env viraria uma chave vazia e
# esconderia outras credenciais (ex.: `ant auth login`). Removemos nesse caso.
if not os.environ.get("ANTHROPIC_API_KEY"):
    os.environ.pop("ANTHROPIC_API_KEY", None)

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")

# Fallback no servidor: se o modelo recusar por política (stop_reason == "refusal"),
# a API roda de novo a mesma requisição em outro modelo, na mesma chamada.
# Só existe no endpoint beta: client.beta.messages.create(..., **FALLBACK)
FALLBACK = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


def get_client() -> anthropic.Anthropic:
    """Cria o cliente. Credencial: ANTHROPIC_API_KEY do .env ou `ant auth login`."""
    return anthropic.Anthropic()


def texto_da_resposta(resposta) -> str:
    """Junta só os blocos de texto (ignora thinking, tool_use etc.)."""
    return "".join(b.text for b in resposta.content if b.type == "text")
