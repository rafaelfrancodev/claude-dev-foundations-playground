"""(4) Non-determinism: teste frágil por texto exato vs teste por propriedade.

Rode (offline):  uv run python -m exercicios.md01_classificador_tickets.c4_non_determinism
"""

from __future__ import annotations

import json

from playground import FALLBACK, MODEL, texto_da_resposta

from .c7_shots import montar_prompt
from .fake import CATEGORIAS, escolher_cliente


def classificar_texto(client, ticket: str, n_exemplos: int = 1) -> str:
    msg = client.beta.messages.create(
        model=MODEL, max_tokens=1024,
        messages=[{"role": "user", "content": montar_prompt(ticket, n_exemplos)}], **FALLBACK,
    )
    return texto_da_resposta(msg)


def teste_fragil(texto: str, esperado: str) -> bool:
    """ERRADO: compara o texto exato. Falha à toa com espaço, ordem de chave, aspas..."""
    return texto == json.dumps({"category": esperado})


def problemas_de_estrutura(texto: str) -> list[str]:
    """CERTO para estrutura: checa as propriedades que precisam valer. Lista vazia = passou."""
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        return ["não é JSON"]
    if not isinstance(dados, dict) or "category" not in dados:
        return ["falta o campo category"]
    if dados["category"] not in CATEGORIAS:
        return [f"category fora da faixa: {dados['category']!r}"]
    return []


if __name__ == "__main__":
    client = escolher_cliente()
    ticket = "Fui cobrado duas vezes este mês."
    print("Mesmo prompt, 6 vezes:\n")
    for i in range(6):
        texto = classificar_texto(client, ticket)
        frag = "passa" if teste_fragil(texto, "billing") else "FALHA"
        prop = "passa" if not problemas_de_estrutura(texto) else "FALHA"
        print(f"{i + 1}. {texto:<26} texto exato: {frag}   propriedade: {prop}")
