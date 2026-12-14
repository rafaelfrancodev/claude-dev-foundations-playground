---
name: playground
description: Use quando o usuário der uma tarefa ou conceito para estudar no playground (ex.: "/playground tool use com loop manual", "me mostra prompt caching", "quero entender streaming"). Cria um exercício novo em exercicios/exNNN_<slug>/ com explicação em PT-BR, implementação em Python usando o SDK anthropic e testes pytest, roda os testes e explica o resultado.
argument-hint: <tarefa ou conceito a estudar>
---

# Playground: tarefa → código + explicação + testes

Tarefa pedida: $ARGUMENTS

Objetivo: o usuário está estudando para a CCDV-F (Claude Certified Developer – Foundations)
e quer **entender** o conceito. Código curto e legível vale mais que código completo.

## Passo 1. Situe o conceito

1. Leia `.claude/docs/README.md` e descubra qual módulo cobre a tarefa.
2. Leia (por `Grep`, não o arquivo inteiro) as partes relevantes de
   `.claude/docs/modulo-*.md` e `.claude/docs/revisao-rapida.md`: definições, pegadinhas,
   questões do simulado sobre o tema.
3. Se a tarefa usa a Claude API, siga a skill `claude-api` para a forma certa do SDK
   (nomes de parâmetros, modelos, features). **Não invente assinatura do SDK.**
4. Se a tarefa for ambígua demais para escolher um recorte, pergunte uma vez; senão, escolha
   o recorte mais didático e diga qual escolheu.

## Passo 2. Crie o exercício

Próximo número: o maior `exercicios/exNNN_*` + 1. Pasta `exercicios/exNNN_<slug_snake_case>/`:

| Arquivo | Conteúdo |
| --- | --- |
| `__init__.py` | vazio |
| `README.md` | explicação (modelo abaixo) |
| `solucao.py` | a implementação |
| `test_solucao.py` | os testes |

Use `exercicios/anteriores/ex001_primeira_chamada/` como referência de estilo.

### `solucao.py`
- Python 3.11, type hints, docstrings e comentários **em PT-BR**, só onde explicam o *porquê*.
- Funções pequenas que recebem `client` como parâmetro (injeção de dependência → testável).
- Importe do helper: `from playground import get_client, MODEL, FALLBACK, texto_da_resposta`.
- Chamadas que geram texto: `client.beta.messages.create(..., **FALLBACK)` ou
  `client.beta.messages.stream(..., **FALLBACK)`.
- Um bloco `if __name__ == "__main__":` que roda a demo de verdade.
- Tarefa que não envolve a API (ex.: algoritmo, conceito de tokens)? Não force o SDK.

### `test_solucao.py`
- **Offline por padrão:** cliente falso (`SimpleNamespace`/classe fake) que imita só o
  pedaço do SDK usado e grava os argumentos recebidos. Teste o que importa para o
  conceito: o que foi enviado à API, como a resposta é lida, casos de borda
  (`stop_reason`, `tool_use`, erro, `is_error`, etc.).
- Um teste `@pytest.mark.live` + `skipif` sem `ANTHROPIC_API_KEY`, que chama a API real
  com `max_tokens` baixo.
- Imports absolutos: `from exercicios.exNNN_slug.solucao import ...`.

### `README.md` (o mais importante: é aqui que o usuário aprende)
```
# NNN · Título
**Módulo da prova:** N · Nome ([doc](../../.claude/docs/<arquivo>.md))
## A tarefa          — o que foi pedido, em 1-2 frases
## O conceito        — explicação do zero, com o vocabulário da prova
## A implementação   — tabela função → o que faz; o trecho-chave comentado
## Os testes         — o que cada teste prova; comandos para rodar
## Pegadinhas de prova — 3-5 bullets tirados das docs do módulo
```

## Passo 3. Rode e verifique

```bash
uv run pytest exercicios/exNNN_<slug> -q
```
Corrija até passar. Rode o teste `live` (`uv run pytest -m live exercicios/exNNN_<slug>`)
**só se o usuário pedir** ou já tiver dito que pode gastar tokens.

## Passo 4. Explique na resposta

Resposta curta no chat: onde ficou o exercício, a ideia central em 3-5 linhas, o resultado
dos testes e 1 pergunta de fixação no estilo da prova (com a resposta em spoiler).

## Regras da API (evite 400)

- Modelo padrão `claude-opus-5-5` (via `MODEL`). Outro modelo só se a tarefa pedir.
- Sem `temperature`/`top_p`/`top_k`, sem `budget_tokens`, sem `thinking: disabled`
  (Opus 5.5 rejeita). Profundidade: `output_config={"effort": "low|medium|high|xhigh|max"}`.
- Sem prefill (última mensagem `assistant`).
- Sem `tool_choice` `any`/`tool` (400 no Opus 5.5); use `auto` + instrução + `strict: true`.
- Saída estruturada: `output_config={"format": ...}` ou `client.messages.parse()`.
- Sempre cheque `stop_reason` antes de ler `content`; leia só blocos `type == "text"`.
- Streaming quando `max_tokens` for alto (> ~16000).
