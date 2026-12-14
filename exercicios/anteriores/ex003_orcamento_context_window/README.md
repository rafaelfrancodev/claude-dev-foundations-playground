# 003 · Orçamento de context window: cabe na janela? Se não, apara o histórico

**Módulo da prova:** 1 · Foundations ([doc](../../../.claude/docs/modulo-1-foundations.md)),
com a parte de context engineering do módulo 2 ([doc](../../../.claude/docs/modulo-2-prompting-agents-tools.md))

## A tarefa

Escrever uma função que recebe os tokens de entrada e o `max_tokens` e diz se a requisição
cabe na janela de 1M. Se não couber, a função remove os turnos mais antigos do histórico
até caber.

## O conceito

**A context window é um orçamento fixo por requisição**, e ela inclui a saída. Tudo divide
o mesmo espaço: system prompt, tool definitions, histórico, tool results e a resposta que
o modelo vai escrever. Nos modelos atuais (Fable 5.2, Opus 5.5, Sonnet 5.5 e Haiku 5.5) a
janela tem **1M tokens** e a saída máxima é **128K**.

```
entrada (system + tools + mensagens)  +  max_tokens  ≤  1.000.000
```

Existem duas bordas, e a prova cobra a diferença entre elas:

| Situação | O que a API faz |
| --- | --- |
| A **entrada** já passa da janela | Rejeita com **400** (`invalid_request_error`, "prompt is too long") antes de gerar |
| A entrada cabe, mas a **geração** enche a janela | Resposta válida, mas cortada: `stop_reason == "model_context_window_exceeded"` |
| A geração bate no **seu** `max_tokens` | Outro caso: `stop_reason == "max_tokens"` |

Por isso o orçamento soma `max_tokens`: reservar o espaço da saída evita a segunda borda.

**A API nunca apara o histórico sozinha.** Quem mantém uma sessão longa viva é a sua
aplicação, e ela tem que fazer isso *antes* da chamada, não depois do erro. Este exercício
implementa a estratégia mais simples, o **pruning** (tirar o que é mais antigo). As
alternativas são **compaction** (resumir a parte antiga, no cliente ou no servidor),
**context editing** (o servidor limpa tool results e thinking antigos) e passar a tarefa
para um **subagent**.

**Como medir:** com `client.messages.count_tokens(...)`. É gratuito, não roda inferência e
tem rate limit próprio. Mande `system` e `tools` junto, porque eles também ocupam a janela.

## A implementação

`solucao.py`:

| Função | O que faz |
| --- | --- |
| `verificar_orcamento(entrada, max_tokens, janela=1M)` | Devolve um `Orcamento` com `total`, `cabe` e `excesso`. Recusa `max_tokens` acima de 128K |
| `aparar_historico(mensagens, contar, max_tokens, janela)` | Tira os turnos mais antigos até caber e devolve `(mensagens_aparadas, orcamento)` |
| `_remover_turno_mais_antigo(mensagens)` | Tira a primeira mensagem e o que ficaria órfão depois dela |
| `contador_da_api(client, system=, tools=)` | Cria o `contar` real, que chama `count_tokens` com system e tools |

O ponto delicado é **por onde cortar**. Não basta tirar a mensagem `[0]`, porque o histórico
precisa continuar válido:

```python
def _remover_turno_mais_antigo(mensagens):
    resto = mensagens[1:]
    # Não pode começar com assistant, nem com um tool_result cujo tool_use já saiu:
    # os dois casos dão 400. Então continuamos tirando até chegar num user "de verdade".
    while resto and (resto[0]["role"] != "user" or _so_tool_result(resto[0])):
        resto = resto[1:]
    return resto
```

E o laço principal mede de novo a cada corte. Se nem a última mensagem couber, ele levanta
`ValueError`, porque aí aparar não adianta e o caso é de resumir ou dividir a tarefa:

```python
orcamento = verificar_orcamento(contar(atual), max_tokens, janela)
while not orcamento.cabe:
    proximo = _remover_turno_mais_antigo(atual)
    if not proximo:
        raise ValueError(...)
    atual = proximo
    orcamento = verificar_orcamento(contar(atual), max_tokens, janela)
```

`contar` é injetado: nos testes é uma função falsa (100 tokens por mensagem), e em produção
é o `count_tokens`. Cada corte faz uma contagem nova. Com históricos longos, dá para estimar
o custo por mensagem uma vez só, ou fazer busca binária no ponto de corte.

## Os testes

| Teste | O que prova |
| --- | --- |
| `test_a_janela_padrao_e_1M` | A constante bate com a janela dos modelos atuais |
| `test_cabe_quando_entrada_mais_saida_nao_passa_da_janela` | 872K + 128K = 1M exato ainda cabe |
| `test_nao_cabe_por_causa_da_saida_reservada` | 950K de entrada cabe sozinha, mas com 64K de saída passa 14K |
| `test_valores_invalidos` | Entrada negativa, `max_tokens` 0 ou acima de 128K dão erro |
| `test_se_ja_cabe_nao_mexe_e_conta_uma_vez_so` | Sem corte desnecessário nem contagem extra |
| `test_remove_os_turnos_mais_antigos_ate_caber` | Mantém o máximo que cabe e a pergunta atual nunca sai |
| `test_o_historico_aparado_sempre_comeca_com_user` | Não deixa um `assistant` abrindo o histórico |
| `test_nao_deixa_tool_result_orfao_no_comeco` | Tira o `tool_result` junto com o `tool_use` dele |
| `test_erro_quando_nem_a_ultima_mensagem_cabe` | Aparar tem limite: aí é caso de compaction |
| `test_nao_altera_a_lista_original` | A função não muta a lista que recebeu |
| `test_contador_da_api_manda_system_e_tools_no_count_tokens` | A contagem real inclui system e tools |
| `test_live_apara_com_count_tokens_real` (`live`) | O aparo funciona com o tokenizer real |

```bash
uv run pytest exercicios/anteriores/ex003_orcamento_context_window -q         # offline
uv run pytest -m live exercicios/anteriores/ex003_orcamento_context_window    # count_tokens real (gratuito)
uv run python -m exercicios.anteriores.ex003_orcamento_context_window.solucao # demo com janela reduzida
```

## Pegadinhas de prova

- A context window inclui a **saída**. Um orçamento que olha só para o que você envia está
  errado.
- Entrada acima da janela dá **400 antes de gerar**. Entrada que cabe com geração que enche a
  janela dá `model_context_window_exceeded`, que **não é erro**: a resposta é válida, só que
  cortada.
- `max_tokens` é o limite que **você** definiu e tem `stop_reason` próprio. Não confunda com a
  janela.
- A API **nunca** corta o histórico em silêncio. Aparar ou resumir é trabalho da aplicação, e
  deve acontecer antes da requisição.
- Um orçamento do time (o teto de 40k do postmortem do módulo 2) não é o limite do modelo.
  E janela maior não resolve tarefa grande: a solução é decompor com subagents.
