# MD01 · Classificador de tickets: o Módulo 1 inteiro em um mini-projeto

**Módulo da prova:** 1 · Foundations ([doc](../../.claude/docs/modulo-1-foundations.md))

## A tarefa

Um classificador de tickets de suporte (`billing`, `bug` ou `other`) que passa pelos 8 conceitos
do Módulo 1, um arquivo por conceito. Código curto e comentado, tudo rodando offline com o
cliente falso.

## O conceito

O Módulo 1 trata de quatro coisas: **tokens e janela** (o que você paga e quanto cabe),
**non-determinism** (a mesma entrada não garante a mesma saída, então você testa propriedades e
roda evals), **modelo × raciocínio** (escolher o tier e ajustar o effort são decisões separadas)
e **formas de chamar** (sync, streaming, async e batch). O classificador é o fio que liga tudo:
o mesmo ticket é contado, orçado, tratado, testado, avaliado e enviado de quatro jeitos.

## Os arquivos

| Arquivo | O que faz (2 linhas) |
| --- | --- |
| [c1_tokens_custo.py](c1_tokens_custo.py) | Conta o prompt com `count_tokens` em cada um dos 4 modelos e calcula o custo de entrada e de saída.<br>Inclui a faixa do Haiku acima de 100k tokens e o desconto de 50% do batch. |
| [c2_context_window.py](c2_context_window.py) | `Orcamento` soma entrada + `max_tokens` e compara com 1M; `verificar_requisicao` conta system + mensagens antes de enviar.<br>Recusa `max_tokens` acima do teto de saída (128K). |
| [c3_stop_reason.py](c3_stop_reason.py) | `tratar(msg)` lê o `stop_reason` **antes** do conteúdo e mapeia cada motivo para uma ação.<br>Só `end_turn` devolve texto; resposta cortada ou recusada nunca sai como resultado. |
| [c4_non_determinism.py](c4_non_determinism.py) | Compara `teste_fragil` (texto exato) com `problemas_de_estrutura` (JSON faz parse, campo existe, valor na faixa).<br>A demo roda o mesmo prompt 6 vezes: o frágil falha à toa e a propriedade sempre passa. |
| [c5_eval.py](c5_eval.py) | `rodar_eval` passa cada caso por dois corretores: code check (estrutura) e model-graded judge (significado, com rubrica).<br>`decidir` aprova só se a nota passa da `BARRA` **e** não regride em relação ao baseline. |
| [c6_thinking_effort.py](c6_thinking_effort.py) | `montar_request` usa `thinking: {"type": "adaptive"}` + `output_config.effort`; `validar_request` barra antes de enviar.<br>Barra `temperature`/`top_p`/`top_k`, `budget_tokens`, `type` ≠ adaptive e effort inválido. |
| [c7_shots.py](c7_shots.py) | `montar_prompt(ticket, n_exemplos)`: mesma instrução e mesmo ticket, só muda o número de `<example>`.<br>`comparar_tokens` mostra quanto cada exemplo custa por chamada. Os outros arquivos usam este builder. |
| [c8_formas_de_chamar.py](c8_formas_de_chamar.py) | Os mesmos `params` em `sync`, `streaming`, `async_varios` (gather) e batch (`enviar`/`aguardar`/`coletar` por `custom_id`).<br>`decidir_async_ou_batch` pergunta "tem alguém esperando?", não "quantos são?". |
| [fake.py](fake.py) | Cliente falso: classifica por palavra-chave, varia a formatação (non-determinism) e às vezes responde em prosa sem exemplos.<br>Força `stop_reason`, faz streaming em pedaços e devolve batch embaralhado. `--live` troca pelo cliente real. |

O trecho que resume o conceito 5, com os dois corretores dentro do loop do eval:

```python
for ticket in casos:
    resposta = classificar_texto(client, ticket, n_exemplos)
    if problemas := problemas_de_estrutura(resposta):   # corretor 1: code check (estrutura)
        falha("estrutura")
    elif not judge(client, ticket, resposta):           # corretor 2: judge (significado)
        falha("judge")
```

## A pegadinha de prova de cada conceito

1. **Tokens e custo:** token não é palavra nem caractere, e cada tokenizer conta diferente.
   Conte no modelo de destino, porque a mesma contagem não vale para outro tier. A saída custa
   5× a entrada.
2. **Context window:** a janela inclui a **saída**. Entrada maior que a janela dá **HTTP 400**
   antes de gerar. Já a geração que enche a janela volta **200** com
   `model_context_window_exceeded`, que não é erro.
3. **stop_reason:** `max_tokens` quer dizer que bateu no **seu** limite de saída, e
   `model_context_window_exceeded` quer dizer que a **janela** encheu. São motivos diferentes,
   com ações diferentes. `refusal` não é saída válida, nem o texto parcial.
4. **Non-determinism:** respostas diferentes não são bug, são sampling. `temperature=0` não
   garante saída igual e nem pode ser enviado nos modelos atuais. Teste por texto exato é sempre
   a alternativa errada.
5. **Eval:** o eval é o processo inteiro (casos, corretores, nota). O judge é **um** dos
   corretores: o code check resolve estrutura e o judge julga significado. Quem autoriza trocar
   tier, prompt ou effort é o eval, e só com nota ≥ barra e sem regredir em relação ao baseline.
6. **Thinking e effort:** `budget_tokens` é legado (400 nos modelos atuais). O controle atual é
   adaptive thinking + effort. Effort é um sinal de empenho, não teto: o teto rígido é
   `max_tokens`, e o raciocínio conta dentro dele. Escolher o modelo e o effort são alavancas
   separadas. No Opus 5.5 não dá para desligar o raciocínio, só reduzir o effort.
7. **Shots:** exemplo não treina o modelo e não é grátis, porque paga tokens em **toda** chamada.
   Multi-shot e few-shot são a mesma coisa. "O formato continua errado" se resolve com exemplos,
   não com mais texto. O alvo é o mínimo de exemplos que passa no eval.
8. **Sync, streaming, async e batch:** streaming não deixa a geração mais rápida nem mais barata,
   só diminui a espera percebida. Async **não** é batch: async é tempo real e concorrente; batch
   é offline, leva até 24h e custa 50% menos. Volume sozinho não leva a batch. A ordem dos
   resultados do batch não é garantida (case pelo `custom_id`), e `stream` não é aceito dentro
   do batch. No TypeScript não existe `AsyncAnthropic`.

## Os testes

[test_solucao.py](test_solucao.py) tem um bloco por arquivo. Eles provam:

- (1) há uma contagem **por modelo**, o custo segue a ordem dos tiers, o Haiku muda de faixa e o
  batch custa metade;
- (2) 999.000 + 1.024 não cabe: é a saída que estoura;
- (3) nenhum texto parcial sai de `max_tokens`, de `model_context_window_exceeded` ou de `refusal`;
- (4) em 10 chamadas há saídas diferentes, o teste frágil falha e o de propriedade nunca falha;
- (5) o judge reprova uma resposta com estrutura perfeita e categoria errada, o zero-shot fica
  abaixo da barra, e a regressão em relação ao baseline reprova;
- (6) o request enviado tem adaptive + effort e nenhum parâmetro proibido; 6 variantes erradas
  são barradas;
- (7) zero < one < multi em tokens;
- (8) as 4 formas mandam os mesmos parâmetros, o stream remonta o texto, o async preserva a
  ordem, o batch casa pelo `custom_id` mesmo com a ordem trocada, e a decisão async/batch segue
  a regra.

```bash
uv run pytest exercicios/md01_classificador_tickets -q          # offline
uv run python -m exercicios.md01_classificador_tickets.c5_eval   # qualquer cN_* roda a demo
uv run python -m exercicios.md01_classificador_tickets.c7_shots --live   # count_tokens real (grátis)
uv run pytest -m live exercicios/md01_classificador_tickets      # 1 chamada real
```

## Notas

- As contagens de tokens do cliente falso são aproximadas (cerca de 4 caracteres por token).
  Os números reais vêm só com `--live`.
- O batch não usa o `FALLBACK` (server-side fallback, beta). Os params de cada item são os do
  `messages.create` comum, e eu não verifiquei se esse beta vale dentro de batch.
- `decidir_async_ou_batch` usa "prazo < 24h → async" de forma conservadora. A doc diz que a
  maioria dos batches termina em menos de 1h, mas o que é garantido é só o limite de 24h.
