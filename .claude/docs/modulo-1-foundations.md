# CCDV-F · Módulo 1: fundamentos do modelo e da plataforma

Fonte: https://claude.ai/artifact/X83nVP2pfVXq9SbL1Y27hk

**Claude Certified Developer – Foundations**

Tokens, context window, sampling, família de modelos, modos de prompting e as formas de chamar a API. É a base que o resto do curso pressupõe.

- Documentação consultada em 26/11/2026
- Guia do exame v1.0 (julho de 2026)
- 15 questões no simulado

> O texto colado traz as cinco lições do Módulo 1 e não parece cortado. Os rótulos “module 02” a “module 05” do texto são lições dentro do Módulo 1, não outros módulos.

---

## Resumo: o que eu preciso saber

1. Tudo é contado em tokens: prompt, histórico, definições de ferramentas, tool results e a resposta. Token é a unidade de custo e de limite, e a proporção de caracteres por token muda conforme o tokenizer de cada modelo.
2. A context window é um orçamento fixo por requisição. Entrada maior que a janela é rejeitada com 400 error antes de gerar. Se a entrada cabe e a geração bate no teto, a resposta volta truncada com `stop_reason` igual a `model_context_window_exceeded`.
3. A saída é sorteada (sampling), então o mesmo prompt pode render textos diferentes: isso é non-determinism. Teste propriedades, não texto exato. Para julgar significado, use eval com model-graded judge.
4. Escolher o modelo (Fable, Opus, Sonnet ou Haiku) é uma decisão. Quanto ele raciocina (adaptive thinking com effort) é outra, feita por requisição. Quem autoriza subir ou descer de tier é o eval.
5. Exemplos no prompt (zero-shot, one-shot, multi-shot) melhoram o formato e custam tokens em toda chamada. Acesso por SDK ou REST, que são a mesma API. Resposta synchronous ou em streaming. Para volume: client async quando há alguém esperando, Message Batches API quando o trabalho é offline e o custo pesa mais.

---

## Explicação

### 1. Como um LLM se comporta

#### Tokens: a unidade de entrada, saída e custo

O modelo não lê letras nem palavras. Ele lê tokens, pedaços de texto definidos pelo tokenizer. Tudo o que passa pela API é contado assim: o prompt, o histórico da conversa, as definições de ferramentas, os tool results e a resposta gerada.

Token é ao mesmo tempo a unidade de **preço** e de **limite**. Para saber quanto custa uma feature ou se um documento cabe, conte tokens. A proporção de caracteres por token muda de um tokenizer para outro, então uma regra medida em um modelo não vale para o seguinte.

> **Analogia:** Um taxímetro não cobra por “viagem”: cobra por fração de quilômetro. A API não cobra por “pergunta”: cobra por fração de texto. E cada geração de modelo pode vir com o taxímetro calibrado de outro jeito.

*Contar antes de enviar (Python)*

```python
import anthropic

client = anthropic.Anthropic()   # reads ANTHROPIC_API_KEY

count = client.messages.count_tokens(
    model="claude-sonnet-5-5",   # count against the model you will use
    system=SYSTEM_PROMPT,
    messages=history,
)
print(count.input_tokens)        # an estimate, free to call
```

#### Context window: um orçamento fixo

A context window é o total de tokens que o modelo consegue considerar em **uma** requisição. Entram nela, ao mesmo tempo: o system prompt, toda a conversa até aqui, os documentos injetados, cada tool result e também a saída que o modelo vai escrever.

É um orçamento fixo com duas bordas diferentes:

- **A entrada já passa do limite:** a requisição é rejeitada com erro de validação (400 error) antes de gerar qualquer coisa.
- **A entrada cabe, mas a geração bate no teto:** nos modelos atuais a geração para ali e a resposta volta com `stop_reason` igual a `model_context_window_exceeded`. Não é exceção: é uma resposta válida, só que truncada.

Nos dois casos, quem mantém uma sessão longa viva é a aplicação, aparando ou resumindo o histórico antes de cada chamada. Em desenvolvimento isso quase não aparece, porque os testes são curtos. Em produção, entradas maiores e mais turnos enchem a janela.

> **Analogia:** Uma mesa de trabalho de tamanho fixo. Tudo o que o modelo precisa enxergar fica sobre a mesa, inclusive a folha em que ele escreve a resposta. Se os papéis já não cabem, ele nem começa. Se cabem, mas a folha de resposta acaba no meio, ele entrega o que escreveu até ali.

*Tratar as duas situações de limite (Python)*

```python
resp = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=4096,
    messages=history,
)

if resp.stop_reason == "model_context_window_exceeded":
    # valid but truncated: the window filled up during generation
    history = summarize_or_trim(history)
elif resp.stop_reason == "max_tokens":
    # your own output cap was reached (a different situation)
    ...
# input alone larger than the window never gets here: HTTP 400
```

#### Sampling: por que o mesmo prompt dá respostas diferentes

A cada passo o modelo calcula uma distribuição de probabilidade sobre os próximos tokens possíveis e **sorteia** um deles. Isso é sampling. Por isso o mesmo prompt, rodado duas vezes, pode voltar com redações diferentes, e as duas podem estar corretas.

Parâmetros como temperature moldam essa distribuição. Valor baixo concentra a probabilidade nos tokens mais prováveis e deixa a saída mais repetível. Valor alto espalha a probabilidade e deixa a saída mais variada.

O ponto que mais mudou: os modelos mais novos **não aceitam** valores não padrão de `temperature`, `top_p` ou `top_k` e devolvem 400 error. Neles o comportamento é dirigido pelo prompt. Mesmo onde temperature ainda é aceita, o valor 0 deixa a saída mais repetível, sem garantir resultados idênticos.

> **Analogia:** Um dado viciado: as faces mais prováveis pesam mais, mas continua sendo um sorteio. Temperature baixa vicia mais o dado, temperature alta deixa o dado mais honesto. Nos modelos novos você não mexe mais no dado: você muda a pergunta.

#### Non-determinism: o que muda em testes e evals

A consequência prática do sampling é o non-determinism: entrada idêntica não garante saída idêntica. Um teste que compara o texto exato da resposta falha de forma intermitente, porque existem muitas formas corretas de dizer a mesma coisa.

- **Para estrutura:** verifique a propriedade que precisa valer. O campo obrigatório existe? O valor está na faixa? O JSON faz parse?
- **Para significado:** quando a pergunta é se a resposta está certa, use um eval com model-graded judge, em que outro modelo avalia a resposta segundo um critério.

É por isso que o curso trata o eval como o padrão para saber se uma feature está correta.

**Como eval e model-graded judge se relacionam.** O eval é o teste de regressão inteiro: casos de entrada, regra de aprovação e nota no fim. O model-graded judge é uma das formas de corrigir cada resposta dentro dele. A checagem por código resolve estrutura, e o judge entra quando é preciso julgar significado. Rodando o mesmo eval em dois modelos, a nota diz se vale subir de tier.

Fluxo do eval:

1. **Casos de teste** — 50 tickets reais
2. **Modelo + prompt avaliados** — gera 50 respostas
3. **Corretor: decide se cada resposta passou**
   - **Checagem por código** — estrutura: campo presente, valor na faixa, JSON faz parse
   - **Model-graded judge** — significado: outro modelo avalia com uma rubrica
4. **Nota: 46 de 50** — orienta a escolha de tier, prompt e effort

*O eval é o processo inteiro. O model-graded judge é uma das formas de corrigir cada resposta. Números ilustrativos.*

> **Analogia:** Corrigir uma redação com rubrica, e não comparando com um gabarito palavra por palavra. Dois alunos podem tirar 10 com textos diferentes.

*Teste por propriedade em vez de texto exato (Python)*

```python
import json

text = next(b.text for b in resp.content if b.type == "text")
data = json.loads(text)                                # structure parses
assert "summary" in data                               # required field
assert data["priority"] in {"low", "medium", "high"}   # value in range

# brittle, fails at random:
# assert text == '{"priority": "high", "summary": "..."}'
```

*Um eval com os dois tipos de corretor (pseudocódigo em Python, notas ilustrativas)*

```python
def run_eval(model, prompt, cases):
    passed = 0
    for case in cases:                       # the eval is this whole loop
        answer = call_claude(model, prompt, case.input)
        ok_structure = check_json(answer)    # grader 1: code check
        ok_meaning = judge(                  # grader 2: model-graded judge
            rubric="Is the summary faithful to the ticket? PASS or FAIL.",
            ticket=case.input, answer=answer)
        passed += ok_structure and ok_meaning
    return passed / len(cases)

run_eval("claude-haiku-5-5", PROMPT, cases)    # e.g. 0.78
run_eval("claude-sonnet-5-5", PROMPT, cases)   # e.g. 0.94 -> worth the tier?
```

> [!WARNING]
> **Pegadinhas de prova**
>
> - Token não é palavra nem caractere. Alternativa que estima custo por palavras ou por uma proporção fixa de caracteres está errada.
> - A context window inclui a **saída**. Não é só o que você envia.
> - Entrada grande demais dá 400 error antes de gerar. Geração que bate no teto dá resposta com `model_context_window_exceeded`. São situações diferentes, e a segunda não é erro.
> - Não confunda com `max_tokens`: esse é o limite de saída que **você** definiu, e tem o seu próprio `stop_reason`.
> - Respostas diferentes para o mesmo prompt não são bug: são sampling.
> - Temperature 0 não é sinônimo de determinístico. E nos modelos mais novos nem pode ser enviada com valor não padrão.
> - Teste de texto exato é a alternativa errada. Propriedade ou eval é a certa.

### 2. Modelos e modos de raciocínio

#### A família Claude

Claude é uma família de modelos em quatro tiers. Cada um é um ponto diferente na troca entre custo, latency e capacidade.

| Tier | Para quê |
| --- | --- |
| **Haiku** | Velocidade e custo baixo, para tarefas dentro do seu alcance. |
| **Sonnet** | Equilíbrio. Segundo o módulo, o padrão para a maioria das cargas em produção. |
| **Opus** | Trabalho exigente, acima do alcance do Sonnet. |
| **Fable** | O tier mais capaz: raciocínio, código e trabalho agêntico mais difíceis. |

A regra prática do módulo: comece pelo Sonnet. Suba um tier só quando um eval mostrar que o atual não atinge a sua barra de qualidade. Desça para Haiku só quando um eval mostrar que a perda é aceitável. A decisão é do eval, nunca do palpite.

> A doc atual recomenda outro ponto de partida (Opus 5.5). Veja “O que mudou”.

O lineup de hoje na documentação:

| Modelo | ID na API | Entrada / saída por MTok | Context window | Saída máx. | Thinking | Effort padrão |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Fable 5.2 | `claude-fable-5-2` | $8 / $40 | 1M | 128K | adaptive, sempre ligado | high |
| Claude Opus 5.5 | `claude-opus-5-5` | $4 / $20 | 1M | 128K | adaptive, sempre ligado | medium |
| Claude Sonnet 5.5 | `claude-sonnet-5-5` | $2 / $10 | 1M | 128K | adaptive, ligado por padrão | high |
| Claude Haiku 5.5 | `claude-haiku-5-5` | $0.10 / $0.50 * | 1M | 128K | adaptive, ligado por padrão | medium |

\* Haiku 5.5: preço para prompts de até 100.000 tokens. Acima disso, $0.50 / $2.50 por MTok.

**Quanto isso dá em dinheiro.** A conta é sempre tokens ÷ 1.000.000 × preço, com um preço para a entrada e outro para a saída. (No artefato original há uma calculadora interativa com tokens de entrada por chamada, tokens de saída por chamada e número de chamadas, comparando os quatro tiers no mesmo cenário.) Thinking é cobrado como saída. Com mais de 100.000 tokens de entrada por chamada, o Haiku 5.5 passa a US$ 0,50 / US$ 2,50 por milhão.

> **Analogia:** Uma equipe. Haiku resolve rápido o que é simples e repetitivo. Sonnet é o profissional versátil do dia a dia. Opus é o sênior para o problema difícil. Fable é o especialista que você chama quando nada mais resolve. Ninguém põe o especialista para carimbar formulário.

#### Raciocínio é uma configuração separada

Escolher o modelo é uma decisão. Decidir se e quanto ele raciocina antes de responder é **outra**, tomada a cada requisição.

Nos modelos atuais o modo de raciocínio é o adaptive thinking: o próprio modelo decide quando e quanto pensar, e você regula a profundidade com effort em vez de um orçamento fixo de tokens. O controle antigo, `budget_tokens`, está deprecated e devolve 400 error nas gerações mais novas.

O texto do raciocínio vem omitido por padrão nos modelos mais novos. Para exibi-lo, peça a versão resumida. Raciocínio vale o custo em problemas difíceis, de várias etapas, e é desperdício em consulta e classificação. Os padrões variam por modelo (alguns pensam sempre), então confirme na doc do modelo que você usa.

**Effort não é quantidade fixa nem teto.** É um sinal de quanto empenho você pede. Em uma pergunta fácil o modelo pensa pouco em qualquer nível. Em um problema difícil ele pensa mais em `high` do que em `medium`. O limite rígido é `max_tokens`, e o raciocínio conta dentro dele.

Quanto o modelo raciocina (ilustrativo, sem escala real):

| Effort | Pergunta fácil | Problema difícil |
| --- | --- | --- |
| low | 3% | 22% |
| medium | 6% | 54% |
| high | 11% | 100% |

> **Analogia:** O modelo é o carro que você escolheu. Effort é o quanto você pisa no acelerador. Dá para andar devagar num carro potente e dá para forçar um carro pequeno. São dois controles.

*As duas alavancas na mesma chamada (Python)*

```python
resp = client.messages.create(
    model="claude-sonnet-5-5",            # lever 1: which model
    max_tokens=16000,                      # thinking counts toward this
    thinking={"type": "adaptive", "display": "summarized"},
    output_config={"effort": "high"},      # lever 2: how deep it reasons
    messages=[{"role": "user", "content": question}],
)
```

#### Como as duas alavancas se combinam

- Modelo capaz com pouco raciocínio: rápido e direto.
- Modelo menor com raciocínio: gasta mais tokens para pensar.
- Tarefa mais exigente: modelo capaz com effort mais alto.

Como são independentes, você ajusta uma sem mexer na outra, e mede o efeito de cada mudança no eval.

> [!WARNING]
> **Pegadinhas de prova**
>
> - “Qual modelo” e “quanto ele pensa” são perguntas separadas. Alternativa que mistura as duas (por exemplo, “trocar de modelo já ajusta o raciocínio”) está errada.
> - Quem autoriza subir ou descer de tier é o eval.
> - `budget_tokens` é o controle antigo. O atual é adaptive thinking com effort.
> - Thinking vazio na resposta não quer dizer que o modelo não pensou: nos modelos novos o texto vem omitido por padrão, e o raciocínio é cobrado do mesmo jeito.
> - Mais raciocínio não é sempre melhor. Em consulta e classificação é custo sem ganho.
> - Effort `medium` não significa “sempre gasta o médio” nem “no máximo o médio”: é um sinal de comportamento. O corte rígido é `max_tokens`.
> - O módulo fala em “modelo capaz com raciocínio desligado”. Na doc de hoje, os modelos Fable 5.x e o Opus 5.5 pensam sempre e não aceitam desligar: neles você só reduz effort.

### 3. Modos de prompting

#### Os três modos

Além de como você redige o prompt, existe a decisão de quantos exemplos resolvidos colocar dentro dele:

- **zero-shot:** só a instrução, nenhum exemplo.
- **one-shot:** um exemplo de entrada com a saída desejada.
- **multi-shot**, também chamado few-shot: vários exemplos.

Exemplos **não são treinamento**. Eles ficam no prompt e mostram a forma exata da resposta, algo que uma descrição muitas vezes não consegue fixar.

Abaixo, a mesma tarefa nos três modos: classificar um ticket de suporte. Em cada caso você vê o que é enviado e o que costuma voltar. A instrução e o ticket não mudam. Só muda a quantidade de exemplos. (Respostas ilustrativas.)

**zero-shot** — nenhum exemplo

Prompt enviado:

```text
Classifique o ticket como billing, bug ou other.

Ticket: "Fui cobrado duas vezes este mês."
```

Resposta típica:

```text
Esse ticket trata de uma cobrança duplicada, então a categoria é billing.
```

A categoria está certa, mas o formato é imprevisível: pode vir uma frase, pode vir só a palavra. O seu código não consegue fazer parse com segurança.

**one-shot** — um exemplo

Prompt enviado:

```text
Classifique o ticket como billing, bug ou other.

<example>
Ticket: "O botão de exportar não faz nada."
Resposta: {"category": "bug"}
</example>

Ticket: "Fui cobrado duas vezes este mês."
```

Resposta típica:

```json
{"category": "billing"}
```

Um exemplo bastou para fixar a forma: JSON, chave category, valor em minúsculas. O custo são os tokens do exemplo em toda chamada.

**multi-shot** — vários exemplos (o mesmo que few-shot)

Prompt enviado:

```text
Classifique o ticket como billing, bug ou other.

<examples>
<example>
Ticket: "O botão de exportar não faz nada."
Resposta: {"category": "bug"}
</example>
<example>
Ticket: "Meu cartão foi recusado na renovação."
Resposta: {"category": "billing"}
</example>
<example>
Ticket: "Vocês têm desconto para ONGs?"
Resposta: {"category": "other"}
</example>
</examples>

Ticket: "Fui cobrado duas vezes este mês."
```

Resposta típica:

```json
{"category": "billing"}
```

Vários exemplos cobrem também os casos de borda, como o ticket que não é billing nem bug. O custo sobe: mais tokens por chamada. Use quando o eval mostrar que one-shot não basta.

> **Analogia:** Pedir a um marceneiro “uma cadeira simples” (zero-shot), mostrar a foto de uma cadeira (one-shot) ou mostrar três cadeiras do estilo que você quer (multi-shot).

*Os três modos em forma de prompt*

```text
# zero-shot: instruction only
Classify the ticket as billing, bug or other.
Ticket: "I was charged twice this month."

# one-shot: one worked example
Classify the ticket as billing, bug or other.
<example>
Ticket: "The export button does nothing."
Answer: {"category": "bug"}
</example>
Ticket: "I was charged twice this month."

# multi-shot: the same prompt with several varied examples
```

#### A troca entre custo e qualidade

Cada exemplo custa tokens em **toda** chamada e ocupa context window. A escolha troca qualidade por custo.

- Use zero-shot quando a tarefa é simples e o formato da saída é óbvio.
- Passe para one-shot ou multi-shot quando a saída tem estrutura, caixa ou caso de borda que a descrição continua errando.

Um ou dois exemplos corretos costumam resolver mais rápido do que mais um parágrafo de instruções. A disciplina é usar o menor prompt que dá resultado confiável.

#### O modo interage com a escolha do modelo

Modo de prompting e escolha de modelo são alavancas relacionadas. Um modelo mais capaz muitas vezes acerta em zero-shot o que um modelo menor só acerta com alguns exemplos. Ou seja: exemplos podem permitir que um modelo mais barato faça o trabalho.

Decida as duas coisas juntas. Tente o modelo mais simples e o menor número de exemplos que passam no eval, e acrescente capacidade ou exemplos só onde o eval pedir.

> [!WARNING]
> **Pegadinhas de prova**
>
> - Exemplos no prompt não treinam nem alteram o modelo.
> - multi-shot e few-shot são o mesmo conceito.
> - Exemplo não é grátis: paga tokens em cada chamada.
> - Diante de “o formato continua errado apesar das instruções”, a resposta esperada é adicionar exemplos, não mais texto.
> - “Mais exemplos é sempre melhor” contraria o módulo: o alvo é o mínimo que passa no eval.

### 4. A base técnica: SDK, REST, streaming e async

#### SDK ou REST direto

No fundo, o Claude é acessado por uma API REST sobre HTTP: seu código envia uma requisição a um endpoint, com a API key e um corpo JSON, e lê um JSON de volta. Qualquer cliente HTTP serve.

O mais comum é usar um SDK oficial, que é uma camada fina de conveniência sobre a **mesma** API. Ele cuida de autenticação, montagem da requisição, retries e parse da resposta. SDK e REST chegam à mesma API e ao mesmo modelo.

> **Analogia:** REST direto é cozinhar do zero. O SDK é o kit com os mesmos ingredientes já porcionados. O prato é o mesmo.

*A mesma chamada por REST e por SDK*

```bash
# REST: you assemble the request yourself
curl https://api.anthropic.com/v1/messages \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -H "content-type: application/json" \
  -d '{"model": "claude-sonnet-5-5", "max_tokens": 1024,
       "messages": [{"role": "user", "content": "Hello"}]}'
```

```python
# SDK: same endpoint, same model, less boilerplate
client = anthropic.Anthropic()
msg = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello"}],
)
```

#### Resposta de uma vez ou em streaming

**Chamada synchronous:** você envia e espera a resposta inteira chegar de uma vez. Serve para respostas curtas e jobs de backend em que ninguém está olhando.

**Streaming:** a resposta chega em partes conforme o modelo gera. O texto aparece logo, sem tela em branco, e o seu código remonta as partes na mensagem final. O Claude faz isso na mesma conexão HTTP, usando server-sent events.

> **Analogia:** A chamada synchronous é receber a carta pronta pelo correio. Streaming é ver a pessoa digitando a mensagem na sua frente.

*Consumir um stream com o SDK (Python)*

```python
with client.messages.stream(
    model="claude-sonnet-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Explain SSE in 3 lines"}],
) as stream:
    for text in stream.text_stream:       # pieces arrive as generated
        print(text, end="", flush=True)
    final = stream.get_final_message()    # the reassembled message
```

#### Dois padrões para alto volume

Eles resolvem problemas **diferentes**:

- **Client async:** no SDK de Python existe o `AsyncAnthropic`, que usa async/await para chamar a API sem prender a thread da aplicação. No SDK de TypeScript o client padrão já devolve Promise, e não existe uma classe separada. A resposta continua voltando em tempo real: o ganho é concorrência sem bloqueio.
- **Message Batches API:** para carga offline em lote. Você envia muitas requisições em uma chamada, recebe um identificador e faz polling até terminar. Pode levar até 24 horas e custa menos por token em troca dessa espera. Serve para pipelines offline, rodadas de eval e jobs em massa.

> **Analogia:** Async é o garçom que anota o pedido de várias mesas sem ficar parado esperando a cozinha: cada mesa ainda recebe o prato na hora. Batch é a lavanderia: você deixa a trouxa, leva o ticket e volta depois, pagando menos.

*Concorrência em tempo real (Python e TypeScript)*

```python
# Python: a separate async client
from anthropic import AsyncAnthropic
client = AsyncAnthropic()

async def answer(q: str):
    return await client.messages.create(
        model="claude-sonnet-5-5", max_tokens=1024,
        messages=[{"role": "user", "content": q}],
    )

results = await asyncio.gather(*(answer(q) for q in questions))
```

```typescript
// TypeScript: the standard client already returns Promises
const client = new Anthropic();
const msg = await client.messages.create({
  model: "claude-sonnet-5-5", max_tokens: 1024,
  messages: [{ role: "user", content: q }],
});
```

*Lote offline com polling e custom_id (Python)*

```python
batch = client.messages.batches.create(requests=[
    {"custom_id": f"case-{i}",
     "params": {"model": "claude-haiku-5-5", "max_tokens": 512,
                "messages": [{"role": "user", "content": doc}]}}
    for i, doc in enumerate(docs)
])

while client.messages.batches.retrieve(batch.id).processing_status != "ended":
    time.sleep(60)                          # polling

for r in client.messages.batches.results(batch.id):
    if r.result.type == "succeeded":        # order is not guaranteed
        save(r.custom_id, r.result.message)
```

> [!WARNING]
> **Pegadinhas de prova**
>
> - O SDK não é outra API nem outro modelo. É conveniência sobre o mesmo REST.
> - Streaming não deixa a geração mais rápida nem mais barata: reduz a espera percebida.
> - Async não é batch. Async: tempo real, sem bloquear. Batch: offline, até 24 horas, mais barato.
> - “Muitas requisições” sozinho não leva a batch. Pergunte: tem alguém esperando cada resposta?
> - No TypeScript não existe “AsyncAnthropic”: o client padrão já é baseado em Promise.
> - Em batch a ordem dos resultados não é garantida. O vínculo é pelo `custom_id`.

---

## O que mudou

O módulo está, no geral, alinhado com a documentação de hoje. As diferenças abaixo são pontos em que a doc avançou ou detalha mais. Em cada item: o que o módulo diz, o que a doc diz, por que importa e o que a prova pode cobrar.

### Ponto de partida na escolha do modelo

- **O módulo diz:** Sonnet é o padrão equilibrado. Comece por ele, suba um tier só com eval mostrando falha, desça para Haiku só com eval mostrando que a perda é aceitável.
- **A doc diz hoje:** A maioria das cargas começa no Claude Opus 5.5. Para custo ou latency apertados, a doc oferece começar pelo Claude Haiku 5.5 e subir só onde faltar capacidade. O Claude Fable 5.2 entra quando os evals no Opus 5.5 com effort `xhigh` ou `max` ainda não bastam. A doc também diz que ajustar effort costuma ser alavanca melhor do que trocar de modelo.
- **O que mudou e por que importa:** O princípio é o mesmo (o eval decide). O que mudou foi o nome do modelo padrão, de Sonnet para Opus 5.5.
- **Na prova:** O guia do exame é a versão 1.0, vigente desde julho de 2026. Uma questão pode esperar “comece pelo Sonnet”. Uma alternativa que fale em decidir por eval vale nas duas versões.
- **Fontes:** [Choosing a model](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model) · [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)

### Lineup, preços e janelas

- **O módulo diz:** Cita os quatro tiers (Fable, Opus, Sonnet, Haiku) sem IDs nem preços e manda confirmar na doc.
- **A doc diz hoje:** Modelos atuais: Claude Fable 5.2, Claude Opus 5.5, Claude Sonnet 5.5 e Claude Haiku 5.5, todos com context window de 1M tokens e até 128K tokens de saída (tabela completa na Explicação). O Fable 5.2 saiu em 9 de novembro de 2026. O Haiku 5.5 cobra mais quando o prompt passa de 100.000 tokens. Aposentadorias: Claude Opus 4.1 foi retirado em 5 de agosto de 2026, Claude Sonnet 4.5 sai em 30 de novembro de 2026 e Claude Opus 4.5 está deprecated, com saída em 22 de janeiro de 2027.
- **O que mudou e por que importa:** IDs e preços mudam em semanas. Um ID fixo no código pode parar de funcionar na data de aposentadoria.
- **Na prova:** É improvável cobrar preço exato. Saiba a ordem dos tiers e o papel de cada um.
- **Fontes:** [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview) · [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) · [API release notes](https://platform.claude.com/docs/en/release-notes/api)

### Parâmetros de sampling

- **O módulo diz:** Os modelos mais novos não aceitam valores não padrão de temperature, `top_p` ou `top_k` (400 error). Temperature 0 não garante saídas idênticas.
- **A doc diz hoje:** Confirmado para Claude 4.7 em diante. Além disso, a versão de API `2026-10-21`, lançada em 21 de outubro de 2026, devolve 400 error para qualquer requisição que envie um desses três parâmetros, mesmo com o valor padrão, em todos os modelos. Os SDKs novos removeram esses parâmetros. Quem precisa de valor não padrão em um modelo que ainda aceita (por exemplo, Claude Sonnet 4.6) mantém a requisição na versão `2023-06-01`.
- **O que mudou e por que importa:** Código que fixa temperature 0 “para estabilizar” quebra ao atualizar o SDK. A consistência passa a vir do prompt e de exemplos.
- **Na prova:** A prova pode trazer a versão do módulo (valor não padrão dá 400 nos modelos novos). A regra da versão de API é mais recente que o guia do exame.
- **Fontes:** [Migrating to API version 2026-10-21](https://platform.claude.com/docs/en/api/migration-2026-10-21) · [API release notes](https://platform.claude.com/docs/en/release-notes/api)

### Thinking: o que cada modelo aceita

- **O módulo diz:** Adaptive thinking com effort. `budget_tokens` está deprecated e dá 400 error nas gerações mais novas. Alguns modelos pensam por padrão ou sempre.
- **A doc diz hoje:** Confirmado, com o mapa completo. Claude 4.5 e anteriores só têm extended thinking e rejeitam o modo adaptive. Nos modelos Claude 4.6 o modo antigo ainda funciona, mas está deprecated. De Claude 4.7 em diante só existe adaptive thinking, e `type: "enabled"` dá 400 error. Os modelos Fable 5.x e o Opus 5.5 pensam sempre e rejeitam `disabled`. O Sonnet 5.5 também rejeita `disabled` e usa `between_tools` para tirar o raciocínio inicial. Effort fica em `output_config.effort`, com os níveis `low`, `medium`, `high`, `xhigh` e `max`. O padrão é `high` na maioria e `medium` no Opus 5.5 e no Haiku 5.5.
- **O que mudou e por que importa:** A mesma requisição pode dar 400 em um modelo e funcionar em outro. E “desligar o raciocínio” não existe nos modelos do topo: ali o controle é só effort.
- **Na prova:** A versão do módulo basta: adaptive thinking com effort, `budget_tokens` é legado, modelo e raciocínio são alavancas separadas.
- **Fontes:** [Troubleshooting thinking](https://platform.claude.com/docs/en/build-with-claude/thinking-troubleshooting) · [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) · [Extended thinking](https://platform.claude.com/docs/en/build-with-claude/extended-thinking)

### Thinking: exibição e cobrança

- **O módulo diz:** O conteúdo de thinking vem omitido por padrão nos modelos mais novos. Peça a exibição resumida quando precisar mostrar.
- **A doc diz hoje:** Confirmado. `display` aceita `summarized` e `omitted`, além de `updates` em beta. O padrão é `omitted` de Claude 4.7 em diante e `summarized` no Opus 4.6, no Sonnet 4.6 e anteriores. A doc acrescenta que thinking é cobrado como tokens de saída pelo raciocínio completo, mesmo omitido ou resumido, e que ele conta dentro de `max_tokens`.
- **O que mudou e por que importa:** Omitir reduz latency, não custo. Um `max_tokens` apertado pode ser consumido pelo raciocínio e cortar a resposta.
- **Na prova:** O detalhe de cobrança não está no módulo, mas é uma pegadinha natural.
- **Fontes:** [Thinking](https://platform.claude.com/docs/en/build-with-claude/thinking)

### Context window: limites e gestão

- **O módulo diz:** Entrada maior que a janela dá erro de validação. Geração que bate no teto dá `model_context_window_exceeded` nos modelos atuais. A aplicação deve aparar ou resumir o histórico.
- **A doc diz hoje:** Confirmado. Entrada acima da janela devolve HTTP 400 com `invalid_request_error` (“prompt is too long”). O `stop_reason` vale de Claude 4.5 em diante. Modelos anteriores devolvem erro de validação, a menos que a requisição envie um beta header. Os modelos atuais têm 1M tokens por padrão e os demais, 200k. A doc hoje também oferece gestão no servidor: compaction (em beta), que resume a conversa antiga, e context editing, que limpa tool results e thinking blocks antigos.
- **O que mudou e por que importa:** “A aplicação resume o histórico” continua valendo, mas já não é a única forma de fazer.
- **Na prova:** Espere a versão do módulo: orçamento fixo, duas bordas, responsabilidade da aplicação.
- **Fontes:** [Context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows) · [Stop reasons and fallback](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)

### Tokenizer e contagem

- **O módulo diz:** A média de caracteres por token depende do tokenizer e muda entre gerações. Confirme na hora de construir.
- **A doc diz hoje:** Claude 4.7 em diante, incluindo os modelos Fable, usa um tokenizer mais novo que gera cerca de 30% mais tokens para o mesmo texto, variando com o conteúdo. A API de token counting (`POST /v1/messages/count_tokens`) é gratuita, tem rate limit próprio e devolve uma estimativa.
- **O que mudou e por que importa:** Preço por token igual não significa custo igual depois de migrar. Conte contra o modelo de destino.
- **Na prova:** O conceito é o mesmo do módulo.
- **Fontes:** [Token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting)

### SDKs e versão da API

- **O módulo diz:** Há SDK oficial para Python e TypeScript, entre outros. Python tem `AsyncAnthropic` e o TypeScript é baseado em Promise.
- **A doc diz hoje:** São sete SDKs oficiais (Python, TypeScript, C#, Go, Java, PHP e Ruby), além da CLI `ant`. Em 21 de outubro de 2026 saíram versões principais novas (Python 2.0, TypeScript 1.0, C# 13.0 e as demais), que enviam a versão de API `2026-10-21` por padrão e mandam a API key como `Authorization: Bearer`. Python e TypeScript fazem 2 retries por padrão e têm timeout de 10 minutos. `AsyncAnthropic` e o client único do TypeScript continuam como o módulo descreve.
- **O que mudou e por que importa:** Atualizar o SDK troca a versão de API usada, o que ativa a regra nova de sampling. Proxies que leem o header `X-Api-Key` precisam de ajuste.
- **Na prova:** A prova deve cobrar o conceito: o SDK é uma camada sobre o mesmo REST.
- **Fontes:** [SDKs, CLI, and libraries](https://platform.claude.com/docs/en/cli-sdks-libraries/overview) · [Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python) · [TypeScript SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/typescript) · [Migrating to API version 2026-10-21](https://platform.claude.com/docs/en/api/migration-2026-10-21)

### Message Batches API em números

- **O módulo diz:** Você envia tudo em uma chamada, recebe um identificador e faz polling. Leva até 24 horas e custa menos por token.
- **A doc diz hoje:** Confirmado, com números: 50% do preço padrão. A maioria dos batches termina em menos de 1 hora, e um batch expira se não concluir em 24 horas. O limite é de 100.000 requisições ou 256 MB por batch. Os resultados ficam disponíveis por 29 dias, em arquivo JSONL. A ordem não é garantida, então use `custom_id`. `stream: true` não é aceito dentro de batch. O desconto soma com prompt caching.
- **O que mudou e por que importa:** “Até 24 horas” é o teto, não o prazo típico.
- **Na prova:** O exemplo oficial do guia do exame cobra exatamente este cenário: lote noturno com custo em primeiro lugar leva à Message Batches API.
- **Fontes:** [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)

### Quantos exemplos usar

- **O módulo diz:** Um ou dois exemplos corretos costumam resolver. Use o mínimo que dá resultado confiável.
- **A doc diz hoje:** A doc de prompting recomenda de 3 a 5 exemplos para melhores resultados, relevantes, variados e dentro de tags `<example>`.
- **O que mudou e por que importa:** Não há contradição de princípio: os dois pedem exemplos bons e medidos. Muda o número de referência.
- **Na prova:** Se a questão falar em custo, a resposta do módulo é “o mínimo que passa no eval”.
- **Fontes:** [Prompting best practices: examples](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/multishot-prompting)

### Não verificado nesta consulta

- A afirmação de que temperature 0 não garante saídas idênticas (o módulo afirma; não reconferi na doc hoje).
- A recomendação de usar model-graded judge em evals (não consultei a página de evals).
- O limite “cerca de 21k de max_tokens sem streaming” no SDK de Python aparece na página de stop reasons; não conferi na página do SDK.

---

## Simulado

Escolha uma alternativa antes de abrir a resposta. A explicação de cada alternativa está dentro do bloco recolhível.

### Questão 1 · Médio

Sua equipe estima o custo de uma feature multiplicando o número de caracteres por uma proporção fixa de caracteres por token, medida meses atrás em um modelo mais antigo. Depois de migrar para um modelo de geração mais nova, com o mesmo preço por token, a fatura sobe cerca de 30% para os mesmos textos. Qual é a explicação mais provável e a correção?

- A. O modelo novo cobra por palavra, não por token. Refaça a estimativa em palavras.
- B. O tokenizer mudou entre gerações e o mesmo texto vira mais tokens. Conte os tokens contra o modelo que será usado.
- C. A context window ficou menor. Reduza o system prompt.
- D. O sampling ficou mais aleatório. Reduza a temperature.

<details>
<summary>Resposta</summary>

**Correta: B**

- A. Incorreta. A API cobra em tokens em todos os modelos. Palavra nunca é a unidade de cobrança.
- B. **Correta.** A proporção de caracteres por token depende do tokenizer. A doc indica cerca de 30% mais tokens nos modelos com o tokenizer novo, então a contagem tem de ser refeita por modelo.
- C. Incorreta. O tamanho da context window não altera quantos tokens um texto gera.
- D. Incorreta. Sampling muda a redação da saída, não a contagem de tokens da entrada.

</details>

### Questão 2 · Fácil

Um chatbot de suporte funciona bem em desenvolvimento. Em produção, depois de conversas longas com vários documentos anexados, as chamadas passam a ser rejeitadas com 400 error antes de gerar qualquer texto. O que está acontecendo?

- A. A entrada acumulada (system prompt, histórico, documentos e tool results) ficou maior que a context window. A aplicação precisa aparar ou resumir o histórico.
- B. O rate limit foi excedido. Basta aguardar e repetir.
- C. O `max_tokens` está baixo demais para a resposta.
- D. O modelo ficou mais sujeito a non-determinism em conversas longas. Fixe a temperature.

<details>
<summary>Resposta</summary>

**Correta: A**

- A. **Correta.** Entrada maior que a janela é rejeitada com erro de validação antes da geração. Em produção, entradas maiores e mais turnos enchem a janela.
- B. Incorreta. Rate limit é outro tipo de erro e não depende do tamanho da conversa.
- C. Incorreta. `max_tokens` baixo corta a resposta com o seu próprio `stop_reason`. Ele não rejeita a requisição.
- D. Incorreta. Non-determinism afeta a redação da saída, não o tamanho da entrada.

</details>

### Questão 3 · Médio

Em um modelo atual, uma requisição com entrada grande é aceita, mas a resposta chega incompleta, com `stop_reason` igual a `model_context_window_exceeded`. Qual leitura está correta?

- A. A API devolveu um erro. A requisição deve ser repetida sem alterações.
- B. O limite de `max_tokens` foi atingido. Basta aumentar `max_tokens`.
- C. O modelo recusou o pedido por política de segurança.
- D. A entrada coube, mas a geração bateu no teto da context window. A resposta é válida, porém truncada, e o histórico deve ser reduzido antes de continuar.

<details>
<summary>Resposta</summary>

**Correta: D**

- A. Incorreta. Um `stop_reason` vem em resposta bem-sucedida, não em erro. Repetir sem mudar nada bate no mesmo teto.
- B. Incorreta. Esse caso tem valor próprio, `max_tokens`. Aqui o que acabou foi a janela, não o seu limite de saída.
- C. Incorreta. Uma recusa tem outro `stop_reason` (`refusal`).
- D. **Correta.** Nos modelos atuais a geração para no teto e devolve o que foi gerado até ali, em vez de lançar erro.

</details>

### Questão 4 · Fácil

Um teste automatizado compara a resposta do modelo com um texto esperado, caractere por caractere. Ele passa em algumas execuções e falha em outras, embora as respostas estejam corretas. Qual é a melhor correção?

- A. Repetir o teste até passar três vezes seguidas.
- B. Aumentar `max_tokens` para a resposta ficar mais completa.
- C. Verificar propriedades que precisam valer (campo obrigatório presente, valor na faixa, estrutura que faz parse) e usar eval com model-graded judge quando for preciso julgar o significado.
- D. Trocar para um tier mais alto, que responde sempre igual.

<details>
<summary>Resposta</summary>

**Correta: C**

- A. Incorreta. Repetir só esconde a instabilidade. O teste continua medindo a coisa errada.
- B. Incorreta. O tamanho da resposta não torna o texto idêntico entre execuções.
- C. **Correta.** Sampling causa non-determinism: a mesma resposta correta pode ser escrita de várias formas. O teste deve checar a propriedade, e o eval julga o significado.
- D. Incorreta. Todo tier gera por sampling. Nenhum garante texto idêntico.

</details>

### Questão 5 · Médio

Ao migrar um serviço para um dos modelos mais novos, as chamadas que enviam temperature 0.2 passam a devolver 400 error. O restante da requisição não mudou. O que fazer?

- A. Remover temperature, `top_p` e `top_k` da requisição e orientar o comportamento pelo prompt.
- B. Trocar temperature por `top_p` com o mesmo valor.
- C. Enviar temperature 0, que é sempre aceita e garante saídas idênticas.
- D. Ativar streaming, que libera os parâmetros de sampling.

<details>
<summary>Resposta</summary>

**Correta: A**

- A. **Correta.** Os modelos mais novos não aceitam valores não padrão de sampling. Neles o controle passa a ser o prompt.
- B. Incorreta. `top_p` e `top_k` têm a mesma restrição.
- C. Incorreta. Zero também é valor não padrão e é rejeitado nesses modelos. E, onde é aceita, temperature 0 não garante saídas idênticas.
- D. Incorreta. Streaming muda a forma de entrega da resposta, não os parâmetros aceitos.

</details>

### Questão 6 · Fácil

Um endpoint classifica milhares de tickets por hora em cinco categorias fixas. A latency precisa ser baixa e o custo por chamada, mínimo. Por onde começar?

- A. Fable com effort máximo, para garantir a melhor qualidade.
- B. Haiku, confirmando com um eval que a qualidade atende à tarefa.
- C. Opus, porque classificação exige raciocínio em várias etapas.
- D. Qualquer modelo, desde que a temperature seja alta.

<details>
<summary>Resposta</summary>

**Correta: B**

- A. Incorreta. Raciocínio profundo é desperdício em classificação e aumenta custo e latency.
- B. **Correta.** Haiku é o tier de velocidade e custo para tarefas dentro do seu alcance. O eval confirma se a queda de qualidade é aceitável.
- C. Incorreta. Classificar em categorias fixas é tarefa simples. Opus é para trabalho acima do alcance do Sonnet.
- D. Incorreta. Temperature não substitui a escolha de modelo, e valor não padrão nem é aceito nos modelos mais novos.

</details>

### Questão 7 · Médio

Um código legado envia thinking com `type: "enabled"` e `budget_tokens` de 10000. Em um modelo de geração mais nova, a chamada devolve 400 error. Qual é a migração correta?

- A. Aumentar `budget_tokens` até o erro desaparecer.
- B. Remover thinking e aumentar a temperature para compensar.
- C. Manter `budget_tokens` e acrescentar effort na mesma requisição.
- D. Usar adaptive thinking e ajustar a profundidade com effort.

<details>
<summary>Resposta</summary>

**Correta: D**

- A. Incorreta. O parâmetro em si deixou de ser aceito nesses modelos. O valor não importa.
- B. Incorreta. Temperature não controla raciocínio.
- C. Incorreta. `budget_tokens` continua sendo rejeitado. Effort substitui o orçamento fixo, não se soma a ele.
- D. **Correta.** Nos modelos atuais o modelo decide quando e quanto pensar, e effort regula a profundidade.

</details>

### Questão 8 · Difícil

Você quer mostrar ao usuário um resumo do raciocínio do modelo. Em um dos modelos mais novos, cada thinking block chega com o campo de texto vazio. O que explica isso e como resolver?

- A. O modelo não raciocinou. Aumente `max_tokens`.
- B. O texto de thinking só é devolvido quando streaming está desligado.
- C. O conteúdo vem omitido por padrão nesses modelos. Peça a exibição resumida na configuração de thinking.
- D. É preciso voltar a usar `budget_tokens` para receber o texto.

<details>
<summary>Resposta</summary>

**Correta: C**

- A. Incorreta. Campo vazio não significa ausência de raciocínio: ele ocorreu e é cobrado como saída.
- B. Incorreta. Streaming não decide se o texto do raciocínio é devolvido.
- C. **Correta.** Nos modelos mais novos o padrão é omitir. Com `display: "summarized"` o resumo volta na resposta.
- D. Incorreta. `budget_tokens` é rejeitado nos modelos mais novos e nunca controlou exibição.

</details>

### Questão 9 · Difícil

Um endpoint de consulta simples (status de pedido) roda no modelo mais capaz com effort alto. Está lento e caro, e o eval mostra a mesma taxa de acerto com configurações menores. Qual afirmação descreve a melhor mudança?

- A. Modelo e modo de raciocínio são alavancas independentes: reduza effort, desça de tier ou faça as duas coisas, mantendo o que o eval aprovar.
- B. As duas alavancas são a mesma coisa: trocar de modelo já ajusta o raciocínio.
- C. Raciocínio sempre melhora a qualidade. Mantenha effort alto e reduza só `max_tokens`.
- D. Adicione exemplos em multi-shot para o modelo raciocinar menos.

<details>
<summary>Resposta</summary>

**Correta: A**

- A. **Correta.** Consulta e classificação não aproveitam raciocínio profundo. Como as alavancas se combinam, cada uma é ajustada separadamente, com o eval como juiz.
- B. Incorreta. Escolher o modelo e configurar o raciocínio são decisões separadas. A segunda é feita por requisição.
- C. Incorreta. Raciocínio compensa em problemas difíceis de várias etapas e é desperdício em consultas simples.
- D. Incorreta. Exemplos ajustam o formato da saída e ainda acrescentam tokens a cada chamada.

</details>

### Questão 10 · Fácil

Um prompt de extração devolve datas em formatos diferentes e nomes de campos com maiúsculas inconsistentes. Você já acrescentou dois parágrafos de instruções e o problema continua. Qual é o próximo passo mais eficiente?

- A. Escrever mais um parágrafo detalhando cada regra.
- B. Incluir um ou dois exemplos de entrada com a saída desejada (one-shot ou multi-shot).
- C. Subir direto para o tier mais alto.
- D. Aumentar a context window.

<details>
<summary>Resposta</summary>

**Correta: B**

- A. Incorreta. Quando a descrição continua falhando, mais descrição costuma render menos do que um exemplo.
- B. **Correta.** Exemplos mostram a forma exata da resposta (estrutura, caixa, casos de borda) que a descrição não consegue fixar.
- C. Incorreta. Pode até funcionar, mas é a opção mais cara e não ataca a causa, que é a forma da saída.
- D. Incorreta. A context window é fixa por modelo e não tem relação com o formato da saída.

</details>

### Questão 11 · Médio

Em uma tarefa de formatação estruturada, o modelo maior acerta em zero-shot e o modelo menor erra a estrutura. O volume é alto e o custo importa. Qual caminho testar primeiro?

- A. Ficar no modelo maior, porque exemplos não mudam o resultado de modelos menores.
- B. Usar o modelo menor em zero-shot e aceitar os erros.
- C. Dar alguns exemplos ao modelo menor e verificar no eval se ele atinge a qualidade exigida.
- D. Usar o modelo maior e adicionar muitos exemplos para garantir.

<details>
<summary>Resposta</summary>

**Correta: C**

- A. Incorreta. Exemplos costumam permitir que um modelo mais barato alcance a estrutura pedida.
- B. Incorreta. Aceitar erro de estrutura sem medir não atende ao requisito.
- C. **Correta.** Modo de prompting e modelo são alavancas relacionadas. O alvo é o menor modelo com o menor número de exemplos que passa no eval.
- D. Incorreta. Soma dois custos sem necessidade: modelo caro e mais tokens por chamada.

</details>

### Questão 12 · Fácil

Um colega afirma que chamar a API por HTTP direto dá acesso a um modelo diferente do que o SDK oficial usa. Qual afirmação está correta?

- A. Verdadeiro: o SDK usa um endpoint próprio com modelos exclusivos.
- B. Falso, mas por outro motivo: REST direto não permite streaming.
- C. Verdadeiro: o SDK injeta um system prompt oculto.
- D. Falso: o SDK é uma camada fina sobre a mesma API REST e o mesmo modelo. Ele cuida de autenticação, montagem da requisição, retries e parse da resposta.

<details>
<summary>Resposta</summary>

**Correta: D**

- A. Incorreta. Não existe endpoint nem modelo exclusivo do SDK.
- B. Incorreta. Streaming funciona na mesma conexão HTTP por SSE, com ou sem SDK.
- C. Incorreta. O SDK só monta e envia a requisição que você escreveu.
- D. **Correta.** SDK e REST chegam à mesma API. A diferença é quanto código repetitivo você escreve.

</details>

### Questão 13 · Fácil

Uma interface de chat gera respostas longas. Os usuários reclamam de olhar para uma tela em branco por vários segundos até o texto inteiro aparecer. Qual mudança resolve?

- A. Usar streaming, que entrega a resposta em partes por SSE conforme o modelo gera.
- B. Enviar as requisições pela Message Batches API.
- C. Trocar para o client async.
- D. Reduzir `max_tokens` pela metade.

<details>
<summary>Resposta</summary>

**Correta: A**

- A. **Correta.** O texto aparece imediatamente em vez de depois de uma espera em branco, e o código remonta as partes.
- B. Incorreta. Batch é para trabalho offline e pode levar até 24 horas. Piora a espera.
- C. Incorreta. Async libera a thread da aplicação, mas a resposta continua chegando inteira no final.
- D. Incorreta. Isso corta a resposta em vez de mostrar o texto mais cedo.

</details>

### Questão 14 · Difícil

Um serviço web em Python atende dezenas de usuários ao mesmo tempo. Cada um espera a resposta do Claude em tempo real, e as chamadas atuais bloqueiam a thread do servidor. Qual padrão se aplica?

- A. Message Batches API, porque há muitas requisições.
- B. O client `AsyncAnthropic` com async/await, que faz as chamadas sem bloquear enquanto cada resposta ainda volta em tempo real.
- C. Chamadas em sequência, uma por usuário.
- D. Aumentar a temperature para respostas mais rápidas.

<details>
<summary>Resposta</summary>

**Correta: B**

- A. Incorreta. Volume sozinho não define batch. Aqui há usuário esperando, e um batch pode levar até 24 horas.
- B. **Correta.** É o padrão para concorrência sem bloqueio: a aplicação faz outro trabalho enquanto espera.
- C. Incorreta. Em sequência, cada usuário espera todos os anteriores.
- D. Incorreta. Temperature não afeta concorrência nem velocidade de atendimento.

</details>

### Questão 15 · Difícil

Toda noite você roda 20.000 casos de eval. Ninguém espera cada resultado, e o custo pesa mais que o prazo. Você envia tudo pela Message Batches API e, ao baixar os resultados, percebe que eles não estão na ordem de envio. Como tratar?

- A. Reenviar o batch: a ordem trocada indica falha de processamento.
- B. Trocar para chamadas em tempo real em paralelo, que mantêm a ordem e custam o mesmo.
- C. Batch é a escolha certa aqui. Relacione cada resultado à sua requisição pelo `custom_id`, pois a ordem não é garantida.
- D. Ativar streaming dentro do batch para receber os resultados em ordem.

<details>
<summary>Resposta</summary>

**Correta: C**

- A. Incorreta. Ordem diferente é comportamento documentado, não falha.
- B. Incorreta. Chamadas em tempo real não têm o desconto do batch, e o cenário não exige rapidez.
- C. **Correta.** Batch serve a carga offline com custo menor por token. A doc orienta casar resultados por `custom_id`.
- D. Incorreta. Streaming não é aceito em requisições de batch.

</details>

---

## Glossário

Todos os termos destacados no texto, em ordem alfabética.

- **400 error** — Resposta HTTP de requisição inválida: algo no que você enviou não é aceito. Repetir sem mudar nada não resolve.
- **adaptive thinking** — Modo de raciocínio em que o próprio modelo decide quando e quanto pensar antes de responder. A profundidade é regulada com effort.
- **API key** — A chave secreta que identifica a sua conta em cada requisição. Quem tem a chave gasta o seu crédito.
- **async** — Programação não bloqueante: a aplicação dispara a chamada e faz outras coisas enquanto espera. A resposta continua em tempo real.
- **AsyncAnthropic** — O client assíncrono do SDK de Python. No TypeScript não existe equivalente separado, porque o client padrão já devolve Promise.
- **beta header** — Cabeçalho HTTP que liga um recurso ainda em teste na API.
- **budget_tokens** — O controle antigo de raciocínio: um número fixo de tokens para pensar. Foi substituído por adaptive thinking com effort.
- **CLI** — Ferramenta de linha de comando, usada no terminal.
- **compaction** — Resumo automático da parte antiga da conversa, feito no servidor, para ela continuar além do limite da context window.
- **context editing** — Limpeza automática de itens antigos do histórico, como resultados de ferramentas, para liberar espaço na context window.
- **context window** — O total de tokens que o modelo considera em uma requisição: tudo o que entra mais o que ele vai gerar. É um limite fixo por modelo.
- **custom_id** — O identificador que você dá a cada requisição de um batch para casar o resultado com o pedido, já que a ordem não é garantida.
- **deprecated** — Ainda funciona, mas está marcado para ser removido. Não use em código novo.
- **effort** — Parâmetro que diz quanto trabalho o modelo deve investir na resposta, incluindo quanto pensa. Vai de low a max.
- **endpoint** — O endereço da API para onde uma requisição é enviada.
- **eval** — Uma avaliação sistemática: um conjunto de casos de teste com critério de acerto, usado para medir se o modelo e o prompt atendem à tarefa.
- **extended thinking** — O modo de raciocínio antigo, manual, com orçamento fixo de tokens (budget_tokens). Está deprecated e é rejeitado pelos modelos mais novos.
- **few-shot** — Outro nome para multi-shot: alguns exemplos no prompt para mostrar o formato da resposta.
- **header** — Campo de metadados enviado junto com uma requisição HTTP, como a chave de acesso ou a versão da API.
- **HTTP** — O protocolo da web usado para enviar a requisição e receber a resposta da API.
- **JSON** — Formato de texto para dados estruturados em chaves e valores. É o que a API recebe e devolve.
- **JSONL** — Arquivo de texto em que cada linha é um objeto JSON completo. É o formato dos resultados de batch.
- **latency** — O tempo entre enviar a requisição e receber a resposta (ou o primeiro pedaço dela).
- **max_tokens** — O teto de tokens de saída que você define para uma requisição. Thinking também conta dentro dele.
- **Message Batches API** — API para enviar um lote grande de requisições de uma vez e buscar os resultados depois. Mais barata, sem resposta em tempo real.
- **model_context_window_exceeded** — Valor de stop_reason que indica que a geração encheu a context window. A resposta é válida, mas veio cortada.
- **model-graded judge** — Um modelo usado como avaliador: ele lê a resposta e dá nota segundo um critério. Serve para julgar significado, não só formato.
- **MTok** — Um milhão de tokens. É a unidade em que os preços da API são publicados.
- **multi-shot** — Dar ao modelo vários exemplos de entrada e saída dentro do prompt. É o mesmo que few-shot.
- **non-determinism** — A mesma entrada não garante a mesma saída. É consequência direta do sampling.
- **one-shot** — Dar ao modelo um único exemplo de entrada com a saída desejada, dentro do prompt.
- **parse** — Ler um texto e transformá-lo em uma estrutura de dados que o programa consegue usar.
- **polling** — Perguntar de tempos em tempos se um trabalho já terminou, em vez de ficar com a conexão aberta.
- **Promise** — Em JavaScript e TypeScript, o objeto que representa um resultado que chega depois. Você usa await para esperar por ele sem travar o programa.
- **prompt** — O texto que você envia ao modelo para pedir algo: instrução, contexto e, se quiser, exemplos.
- **prompt caching** — Recurso que guarda um trecho inicial do prompt para reutilizar em chamadas seguintes, pagando menos por ele.
- **rate limit** — O limite de requisições ou tokens por minuto que a sua conta pode usar.
- **REST** — Estilo de API sobre HTTP: você envia uma requisição com JSON para um endereço e recebe JSON de volta.
- **retries** — Novas tentativas automáticas quando uma chamada falha por motivo passageiro, como sobrecarga ou timeout.
- **sampling** — O sorteio do próximo token a partir das probabilidades que o modelo calculou. É o que faz a saída variar entre execuções.
- **SDK** — Biblioteca oficial para chamar a API na sua linguagem. Cuida de autenticação, retries e parse, sobre a mesma API REST.
- **server-sent events (SSE)** — Padrão HTTP em que o servidor mantém a conexão aberta e vai enviando eventos. É como o streaming do Claude funciona.
- **stop_reason** — Campo da resposta que diz por que o modelo parou de gerar: terminou, bateu em um limite, pediu uma ferramenta e assim por diante.
- **streaming** — Receber a resposta em pedaços, conforme o modelo gera, em vez de esperar o texto inteiro.
- **synchronous** — Chamada em que você envia a requisição e espera a resposta completa chegar de uma vez.
- **system prompt** — As instruções fixas que você dá ao modelo antes da conversa: papel, regras e contexto que valem para todos os turnos.
- **temperature** — Parâmetro que controla o quanto o sorteio é concentrado: baixo deixa a saída mais repetível, alto mais variada. Os modelos mais novos não aceitam valor não padrão.
- **thinking block** — O bloco da resposta que carrega o raciocínio do modelo. Nos modelos mais novos o texto vem vazio por padrão.
- **thread** — Uma linha de execução do programa. Se ela fica parada esperando a rede, não atende mais ninguém.
- **tier** — Um degrau da família de modelos (Haiku, Sonnet, Opus, Fable), cada um com um equilíbrio diferente de custo, velocidade e capacidade.
- **timeout** — O tempo máximo que o cliente espera por uma resposta antes de desistir da chamada.
- **token** — Pedaço de texto (parte de palavra, palavra ou símbolo) que o modelo lê e escreve. É a unidade em que a API cobra e limita.
- **token counting** — Endpoint gratuito que diz quantos tokens uma requisição teria antes de você enviá-la. O número é uma estimativa.
- **tokenizer** — O componente que corta o texto em tokens. Cada geração de modelo pode ter o seu, então o mesmo texto pode render contagens diferentes.
- **tool result** — O retorno de uma ferramenta que o modelo pediu para executar, devolvido a ele na conversa. Ocupa espaço na context window.
- **top_k** — Parâmetro de sampling que limita o sorteio aos k tokens mais prováveis.
- **top_p** — Parâmetro de sampling que limita o sorteio aos tokens que somam uma certa fatia de probabilidade.
- **zero-shot** — Pedir algo ao modelo sem dar nenhum exemplo de resposta. Ele se vira só com a instrução.

---

## Fontes consultadas

Todas as páginas foram lidas em 26 de novembro de 2026.

- [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
- [Choosing a model](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model)
- [Pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- [Context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [Stop reasons and fallback](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)
- [Token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting)
- [Thinking](https://platform.claude.com/docs/en/build-with-claude/thinking)
- [Troubleshooting thinking](https://platform.claude.com/docs/en/build-with-claude/thinking-troubleshooting)
- [Effort](https://platform.claude.com/docs/en/build-with-claude/effort)
- [Extended thinking](https://platform.claude.com/docs/en/build-with-claude/extended-thinking)
- [Migrating to API version 2026-10-21](https://platform.claude.com/docs/en/api/migration-2026-10-21)
- [API release notes](https://platform.claude.com/docs/en/release-notes/api)
- [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [Streaming messages](https://platform.claude.com/docs/en/build-with-claude/streaming)
- [SDKs, CLI, and libraries](https://platform.claude.com/docs/en/cli-sdks-libraries/overview)
- [Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)
- [TypeScript SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/typescript)
- [Prompting best practices: examples](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/multishot-prompting)
- Guia do exame “Claude Certified Developer – Foundations”, versão 1.0 (arquivo do projeto)
