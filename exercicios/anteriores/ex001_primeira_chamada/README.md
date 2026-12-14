# 001 · Primeira chamada, streaming e contagem de tokens

**Módulo da prova:** 1 · Foundations ([doc](../../../.claude/docs/modulo-1-foundations.md))

## A tarefa

Chamar o Claude pela Messages API de três jeitos: resposta inteira, resposta em
streaming e só contando os tokens da entrada.

## O conceito

- **Tudo passa por `POST /v1/messages`.** O SDK `anthropic` é um wrapper tipado
  desse endpoint. A API não guarda estado: cada chamada leva o histórico inteiro.
- **`max_tokens` é obrigatório** e limita só a saída. Se a resposta bater nele,
  `stop_reason == "max_tokens"` e o texto vem cortado.
- **A resposta é uma lista de blocos** (`text`, `thinking`, `tool_use`...). No Opus 5.5
  o thinking adaptativo vem ligado e chega como bloco `thinking` com texto vazio,
  por isso a gente filtra só `type == "text"`.
- **Streaming (SSE)** entrega o texto aos pedaços. Use para respostas longas ou
  `max_tokens` alto: evita timeout HTTP e mostra algo ao usuário mais cedo.
  `get_final_message()` devolve a mensagem completa no fim.
- **`count_tokens`** diz quanto a entrada custaria, sem gerar nada. Tokens não são
  palavras nem caracteres; cada família de modelo tem seu tokenizer.
- **`stop_reason` sempre antes de ler o conteúdo:** `end_turn`, `max_tokens`,
  `stop_sequence`, `tool_use`, `pause_turn`, `refusal`.

## A implementação

`solucao.py`:

| Função | O que faz |
| --- | --- |
| `perguntar` | `client.beta.messages.create` com fallback no servidor |
| `perguntar_em_streaming` | `client.beta.messages.stream` + `text_stream` |
| `contar_tokens` | `client.messages.count_tokens` |

O `**FALLBACK` (de `playground/claude.py`) liga o fallback do servidor: se o modelo
recusar por política, a API reexecuta a mesma requisição em outro modelo. Por isso
a chamada usa `client.beta.messages` em vez de `client.messages`.

## Os testes

- Offline, com um `FakeClient` que imita o SDK: conferem os argumentos enviados,
  o filtro de blocos, os `stop_reason` e a ordem dos pedaços do streaming.
- `test_live_chamada_real` chama a API de verdade e só roda com `-m live`.

```bash
uv run pytest exercicios/anteriores/ex001_primeira_chamada          # offline
uv run pytest -m live exercicios/anteriores/ex001_primeira_chamada  # API real
uv run python -m exercicios.anteriores.ex001_primeira_chamada.solucao
```

## Pegadinhas de prova

- `temperature`/`top_p`/`top_k` dão 400 nos modelos atuais; controle por prompt e `effort`.
- Prefill (terminar `messages` com uma mensagem `assistant`) dá 400 nos modelos 4.6+.
- O default de `effort` no Opus 5.5 é `medium`; mude em `output_config={"effort": ...}`.
- A janela de contexto (1M no Opus 5.5) soma entrada + saída.
