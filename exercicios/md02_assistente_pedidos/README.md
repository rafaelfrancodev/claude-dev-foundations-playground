# MD02 · Assistente de pedidos: o Módulo 2 inteiro em um mini-projeto

**Módulo da prova:** 2 · Production-Grade Prompting, Agents & Tool-use ([doc](../../.claude/docs/modulo-2-prompting-agents-tools.md))

## A tarefa

Um assistente de pedidos de uma loja (consultar, rastrear e cancelar) que passa pelos 9 conceitos
do Módulo 2, um arquivo por conceito. Código curto e comentado, tudo rodando offline com o
cliente falso.

## O conceito

O Módulo 2 é sobre fazer o modelo trabalhar **dentro de um sistema**. São quatro partes:

- **Prompting:** prompt que falha se conserta por diagnóstico, não com mais texto. Quando o parser
  não pode falhar, a garantia vem da API (structured outputs).
- **Tools:** Claude só **pede** a tool. Quem executa é o seu código, que devolve o `tool_result`
  com o mesmo ID. A description decide qual tool é escolhida.
- **Histórico:** o turno do assistant volta inteiro, com o thinking incluso. Em streaming, só entra
  no histórico o que chegou até `message_stop`. A context é um orçamento: meça antes de enviar e
  escolha como reduzir.
- **Arquitetura:** comece pelo padrão mais simples (chamada única → workflow → agent). Antes de uma
  ação irreversível, um humano aprova (HITL).

## Os arquivos

| Arquivo | O que faz (2 linhas) |
| --- | --- |
| [c1_diagnostico.py](c1_diagnostico.py) | `DIAGNOSTICO` mapeia cada sintoma da saída para a peça que falta (output constraint, system prompt, few-shot, XML tags, structured outputs).<br>Cada linha traz um prompt antes e depois; `diagnosticar()` nunca receita "escrever mais". |
| [c2_structured_outputs.py](c2_structured_outputs.py) | `extrair_intencao` usa `output_config.format` (JSON schema) e `extrair_via_tool` usa uma tool `strict: true` com `tool_choice` auto.<br>As duas checam `stop_reason` antes do parse e normalizam a caixa do enum. |
| [c3_tool_loop.py](c3_tool_loop.py) | `rodar_loop`: anexa o turno do assistant inteiro e responde **todos** os `tool_use` numa única mensagem user, com o mesmo `tool_use_id`.<br>Exceção da tool vira `is_error: true`. O loop sai por `end_turn`, por outro `stop_reason` ou por `max_turnos`. |
| [c4_descriptions.py](c4_descriptions.py) | Compara `TOOL_RUIM` (`get_data`: "Gets data.") com 3 tools boas. `problemas()` confere o que faz, quando usar, quando não usar e o que retorna.<br>As duas tools parecidas (buscar × rastrear) têm, cada uma, uma exclusion condition que aponta para a outra. |
| [c5_thinking_history.py](c5_thinking_history.py) | `turno_certo` devolve `resp.content` sem tocar. `turno_errado` filtra o thinking "para economizar".<br>A demo mostra o 400: o thinking tem assinatura e precisa voltar inteiro num turno com tool. |
| [c6_streaming.py](c6_streaming.py) | `ler_stream` monta os blocos pelos eventos crus (`create(stream=True)`). O JSON parcial do input só vira dict em `content_block_stop`.<br>`turno_em_streaming` grava o turno só depois de `message_stop`. Se o stream cai, descarta o turno e refaz. |
| [c7_context_cheia.py](c7_context_cheia.py) | `escolher_estrategia` decide entre sessão nova, pruning, subagent e compaction, nessa ordem de prioridade. `medir` usa `count_tokens`.<br>`compactar` resume com o prompt que preserva IDs, ações, decisões e erros, e não com um simples "resuma a conversa". |
| [c8_padroes.py](c8_padroes.py) | A mesma resposta ao cliente de três formas: `chamada_unica` (os dados já estão à mão), `workflow` (o código define os passos) e `agent` (o modelo escolhe).<br>`com_hitl` exige aprovação humana antes de `cancelar_pedido`. Se o humano nega, vira `is_error`. A exit condition é o `max_turnos`. |
| [c9_prompt_caching.py](c9_prompt_caching.py) | `cache_control` vai no fim do bloco estável do system (cacheia tools + system). O dado variável (cliente) entra **depois** do breakpoint.<br>`montar_request_errado` põe o cliente dentro do bloco cacheado, e o cache nunca é lido. Há um limite de 4 breakpoints. |
| [loja.py](loja.py) / [fake.py](fake.py) | `loja.py` são as tools de verdade (o **seu** código) e define quais são destrutivas.<br>`fake.py` segue um roteiro e dá 400 nos erros estruturais (par `tool_use`/`tool_result`, thinking editado, prefill, temperature), como a API. |

O trecho central do módulo (c3), com a regra do pareamento:

```python
messages.append({"role": "assistant", "content": resp.content})   # turno INTEIRO
if resp.stop_reason != "tool_use":
    return texto_da_resposta(resp), messages
messages.append({"role": "user", "content": [                      # UMA mensagem user
    {"type": "tool_result", "tool_use_id": b.id, "content": executar(b.name, b.input)}
    for b in resp.content if b.type == "tool_use"                   # (+ is_error se falhar)
]})
```

## A pegadinha de prova de cada conceito

1. **Diagnóstico:** "reescrever com mais clareza" quase nunca é a resposta. A resposta é a peça
   estrutural que falta: forma errada pede output constraint, desvio de escopo pede system prompt,
   estrutura inventada pede few-shot, instrução misturada com dado pede XML tags. Depois de três
   re-prompts sem resultado, pare e diagnostique.
2. **Structured outputs:** ter o schema garantido não é ter sucesso garantido, porque `refusal` e
   `max_tokens` escapam do schema. JSON outputs restringem o que Claude **diz**; strict tool use
   restringe como Claude **chama** a tool. JSON outputs não combinam com prefill nem com
   citations, e `tool_choice` `any`/`tool` dá 400 nos modelos atuais.
3. **Tool loop:** "Claude executa a tool" é falso. Com tools paralelas, os resultados vão numa
   **única** mensagem user. ID diferente, resultado faltando ou turno fora de ordem é erro
   estrutural, e ajustar o prompt não resolve.
4. **Descriptions:** quando duas tools parecidas se confundem, a correção é uma exclusion condition
   em **cada uma**. Se nem assim se separam, funda as duas numa tool com um parâmetro `type`.
   Tools demais pioram a escolha (over-tooling).
5. **Thinking:** filtrar `type == "thinking"` para economizar context é o erro clássico. Num turno
   com tool, o bloco volta inteiro e sem alteração (inclusive `redacted_thinking`). Pressão de
   context se resolve com compaction ou context editing.
6. **Streaming:** o loop de leitura terminar não quer dizer que a mensagem está completa; o
   marcador de fim é `message_stop`. Se um retry dá `tool_use` malformado, desconfie de um turno
   parcial gravado por um stream que caiu, não do schema.
7. **Context cheia:** um teto como "40k" costuma ser o orçamento do time, não o limite do modelo.
   Janela maior não resolve tarefa grande; decompor com subagents resolve. O prompt do sumarizador
   define o que o agent vai saber depois da compaction.
8. **Padrões:** suba de chamada única para workflow e para agent só quando o mais simples não der
   conta. A exit condition não pode depender de Claude "resolver parar". O HITL fica antes da tool
   destrutiva, e a pergunta que decide é: qual o pior resultado se este passo rodar sem revisão?
9. **Prompt caching:** o cache exige prefixo idêntico, e qualquer mudança antes do breakpoint o
   invalida (trocar effort ou a configuração de thinking também invalida). O limite é de 4
   breakpoints. A ordem do prefixo é tools → system → messages.

## Os testes

[test_solucao.py](test_solucao.py) tem 37 testes offline, um bloco por arquivo. Os principais
provam que:

- os resultados de tools paralelas saem numa só mensagem user, com os IDs na ordem;
- `tool_result` em mensagens separadas dá 400;
- `max_tokens`/`refusal` nunca chegam ao `json.loads`;
- filtrar **ou** editar o thinking dá 400;
- um pedaço de `partial_json` sozinho não é JSON;
- sem `message_stop` o turno é descartado, e o retry reenvia só o histórico completo;
- com o HITL negado, o pedido continua `processando` e o modelo recebe `is_error`;
- o cache é lido na 2ª chamada e nunca lido quando o dado variável fica antes do breakpoint.

```bash
uv run pytest exercicios/md02_assistente_pedidos -q              # offline
uv run python -m exercicios.md02_assistente_pedidos.c3_tool_loop  # qualquer cN_* roda a demo
uv run pytest -m live exercicios/md02_assistente_pedidos          # loop de tools real (2-3 chamadas)
```

## Notas

- O cliente falso só imita a API: a contagem de tokens e de cache é aproximada (cerca de 4
  caracteres por token). O tamanho mínimo de prefixo cacheável, que existe na API real e varia
  por modelo, não é simulado.
- No c6, o `create(stream=True)` entrega os eventos crus. O `messages.stream()` do SDK faz essa
  montagem por você, mas aqui o objetivo é ver as regras de cada evento.
- O c7 é a compaction **no cliente**. A doc atual também oferece compaction no servidor (beta) e
  context editing.
- Algumas formas do SDK (`output_config.format` e `stream=True` no endpoint `beta` com fallback)
  seguem as docs do módulo, mas só foram exercitadas offline. Se o teste `live` divergir, vale a
  doc oficial.
