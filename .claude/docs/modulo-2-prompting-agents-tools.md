# Módulo 02 · Production-Grade Prompting, Agents & Tool-use

Fonte: https://claude.ai/artifact/VS8XAsG3EHLZaJ3DvWhoe4

> **Claude Certified Developer – Foundations (CCDV-F).** Guia de estudo reescrito e conferido contra a documentação oficial em **27/11/2026**.

## Sumário

- [Resumo: o que eu preciso saber](#resumo-o-que-eu-preciso-saber)
- [Explicação por tópico](#explicação-por-tópico)
- [O que mudou](#o-que-mudou)
- [Simulado](#simulado)
- [Glossário](#glossário)
- [Fontes consultadas](#fontes-consultadas)

---

## Resumo: o que eu preciso saber

1. Prompt que falha se conserta por **diagnóstico**, e não por mais texto: forma errada pede output constraint, desvio de escopo pede system prompt, estrutura inventada pede few-shot. Quando o parser não pode falhar, a garantia sai do prompt e vai para a API com structured outputs.
2. No tool use, **quem executa a tool é o seu código**. Claude só pede (`tool_use`) e espera o `tool_result` com o mesmo ID no turno user seguinte. A escolha da tool depende quase toda da description, que precisa dizer quando usar e quando não usar.
3. Em streaming, **o stream acabar não significa que a mensagem está completa**. Só aja num bloco depois de `content_block_stop` e só grave o turno no histórico depois de `message_stop`. Thinking blocks voltam para a API sem edição.
4. A context window é um **orçamento**, e tool results gastam mais rápido que tudo. Meça com token counting usando dados reais; reduza com pruning, compaction, subagents e prompt caching. Memória entre sessões é decisão de design (in-context, external storage, resumo ou stateless).
5. Use o padrão mais simples que resolve: chamada única, depois workflow, depois agent. Ação irreversível pede HITL desenhado antes. Restrição regulatória (HIPAA, ZDR, residência de dados) escolhe o caminho antes da conveniência. Volume offline vai para a Message Batches API.

> **Sobre o texto colado.** O módulo chegou completo (orientação até o glossário). Dois elementos interativos vieram sem conteúdo: os cartões que comparam os dois prompts de sumarização (só os títulos) e os passos clicáveis do tool-use loop. Nada essencial se perdeu. O exercício de debug do módulo 09 está resolvido no fim da Explicação.

---

## Explicação por tópico

### 1. Prompting craft

Quatro peças dão forma previsível à saída. Cada uma resolve um tipo de falha, então o trabalho é olhar a saída errada e identificar qual peça falta.

| Sintoma | Peça que falta | Por quê |
| --- | --- | --- |
| Forma errada (frase no lugar de label, prosa no lugar de JSON) | Output constraint | Ninguém disse o formato, os campos nem onde parar. |
| Escopo ou tom desviando, piorando ao longo da conversa | System prompt (ou um mais específico) | É o contrato que vale para todos os turnos. |
| Tarefa certa, estrutura inventada | Few-shot | Um par entrada/saída mostra o que a descrição não consegue fixar. |
| Funciona no caminho feliz, quebra em variante | Regra ou exemplo cobrindo a variante | O prompt só foi validado com entradas estreitas. |

XML tags entram quando o prompt mistura instrução com dados: `<ticket>`, `<docs>`, `<sample_input>`. Os nomes são livres; o que importa é a fronteira ficar inequívoca.

> *Analogia:* um formulário de cartório. Você não pede "escreva seus dados com capricho"; você entrega campos com tamanho e tipo. Output constraint é o formulário, few-shot é o formulário preenchido de exemplo, system prompt é o regulamento do cartório.

**Structured outputs.** Instrução no prompt é um pedido. Para garantia, a API aceita um JSON schema e restringe a geração token a token (constrained decoding). São dois recursos que podem ser usados juntos: *JSON outputs* (`output_config.format`) controlam a resposta final, e *strict tool use* (`strict: true` na tool) controla os argumentos das tool calls.

Custos: a primeira chamada com um schema novo é mais lenta (a gramática compilada fica em cache por 24 h desde o último uso), a API injeta um system prompt extra que conta como input, e refusal ou truncamento ainda devolvem saída fora do schema. Por isso o código sempre confere `stop_reason`.

```python
resp = client.messages.create(
    model="claude-haiku-5-5", max_tokens=256,
    system="Classify the support ticket.",
    messages=[{"role": "user",
               "content": "<ticket>I was charged twice this month.</ticket>"}],
    output_config={"format": {"type": "json_schema", "schema": {
        "type": "object",
        "properties": {"category": {"type": "string",
                       "enum": ["BILLING", "TECHNICAL", "ESCALATION"]}},
        "required": ["category"], "additionalProperties": False}}},
)
if resp.stop_reason in ("refusal", "max_tokens"):
    handle_incomplete(resp)            # may not match the schema
else:
    text = next(b.text for b in resp.content if b.type == "text")
    category = json.loads(text)["category"]
```

**Pegadinhas de prova**

- "Reescrever com mais clareza" quase nunca é a resposta. A resposta é a técnica estrutural que falta.
- Prompt longo gera saída longa e mais latência sem ganho de acurácia (o caso das seis passadas). Regra prática do módulo: três re-prompts seguidos sem resultado, pare e diagnostique.
- Schema garantido não é sucesso garantido: `stop_reason: refusal` e `stop_reason: max_tokens` escapam.
- JSON outputs não combinam com prefilling nem com citations.
- JSON outputs restringem o que Claude *diz*; strict tool use restringe como Claude *chama* suas funções.

### 2. Extended thinking

Thinking é o rascunho que o modelo faz antes de responder. Ele chega em thinking blocks posicionados antes do texto, é cobrado como output e conta para `max_tokens`. Nos modelos atuais o modo é adaptive thinking: o modelo decide quanto pensar e você orienta a profundidade com effort (`output_config.effort`), sem orçamento fixo. O antigo `budget_tokens` está depreciado e devolve erro 400 nos modelos a partir do Claude 4.7.

O texto do raciocínio vem omitido por padrão nos modelos novos. Para ler um resumo, peça `display: "summarized"`. Omitir reduz latência, não custo.

| Tarefa | Thinking |
| --- | --- |
| Raciocínio em vários passos com restrições simultâneas, planejamento | Vale o custo; ajuste o effort à dificuldade |
| Classificação, extração, conversão de formato | Não melhora a resposta; um prompt com output constraint resolve |
| Agent loop que planeja várias tool calls | Ajuda a escolher a tool certa; atenção à regra de devolução |

> *Analogia:* prova com rascunho grampeado e rubricado pelo fiscal. Você pode entregar o rascunho junto, mas não pode reescrever nem arrancar uma folha do meio, porque a rubrica (signature) deixa de bater.

**Regra de devolução.** Em conversa com tools, os thinking blocks do turno do assistant voltam para a API completos e sem alteração, junto com o `tool_use` que acompanharam. Isso inclui blocos `redacted_thinking`, que são criptografados e ilegíveis.

```python
resp = client.messages.create(
    model="claude-opus-5-5", max_tokens=16000,
    thinking={"type": "adaptive", "display": "summarized"},
    output_config={"effort": "high"},
    tools=tools, messages=messages,
)
# append the WHOLE content array: thinking + text + tool_use, untouched
messages.append({"role": "assistant", "content": resp.content})
```

**Pegadinhas de prova**

- Filtrar por `block.type == "thinking"` para "economizar context" é o erro clássico. A pressão de context se resolve com compaction ou context editing, nunca editando o bloco.
- Effort não é teto de gasto. O limite rígido é `max_tokens`.
- Thinking não é a resposta para tarefa mecânica; só adiciona custo.
- Escolher o modelo é uma decisão separada de ligar o raciocínio.

### 3. Tool use, schemas e MCP

O loop tem seis passos: você define o schema, envia a mensagem com as tool definitions, Claude responde com `tool_use` (e `stop_reason: tool_use`), seu código executa, você devolve um `tool_result` com o mesmo ID, e Claude continua. O modelo não guarda estado entre chamadas: continuar é fazer uma requisição nova com todo o histórico mais o resultado.

> *Analogia:* restaurante. Claude é o garçom que anota a comanda (`tool_use`) com um número. A cozinha é o seu código. O prato volta com o número da comanda (`tool_use_id`). Se o prato não voltar, ou voltar sem número, a mesa trava.

| Bloco | Quem emite | Regra crítica |
| --- | --- | --- |
| `text` | assistant | Pode vir junto com `tool_use`; preserve o array de conteúdo inteiro no histórico. |
| `tool_use` | assistant | Todo bloco precisa de um `tool_result` no turno user imediatamente seguinte. |
| `tool_result` | user (seu código) | `tool_use_id` idêntico; `is_error: true` quando a tool falha. |
| `thinking` | assistant | Volta inalterado. |

**Anatomia do schema.** `name` específico (`get_account_balance`, não `get_data`), `description` de três a quatro frases dizendo o que faz, quando usar, quando *não* usar e o que retorna, e `input_schema` em JSON Schema. Marque como required só o que é indispensável; campo obrigatório sem base faz Claude inventar valor.

**Paralelo ou sequencial.** Chamadas independentes saem como vários `tool_use` no mesmo turno, e os resultados voltam todos numa única mensagem user. Quando a saída de uma alimenta a outra, são turnos separados.

**MCP.** É um protocolo padrão que tira definição e execução de tools do seu código e coloca em servidores. O loop é o mesmo; muda quem escreveu as tools. O cliente pede a lista ao servidor e repassa a Claude. Cuidado: cada servidor conectado ocupa context com suas tool definitions mesmo sem uso. No MCP connector da API você controla isso no `mcp_toolset` com `enabled` (allowlist/denylist) e `defer_loading`. Servidor local fala stdio; servidor remoto fala Streamable HTTP. O MCP connector só alcança servidores remotos.

```python
tools = [{
  "name": "search_knowledge_base",
  "description": "Search the product knowledge base when the user asks a question "
                 "that needs content not already in this conversation. Do NOT use "
                 "this if a prior search in this session already covers the question. "
                 "Returns up to 5 passages with title and URL.",
  "input_schema": {"type": "object",
                   "properties": {"query": {"type": "string"}},
                   "required": ["query"]},
}]

# three parallel tool_use blocks -> ONE user message with three tool_result blocks
results = [{"type": "tool_result", "tool_use_id": b.id, "content": run(b.name, b.input)}
           for b in resp.content if b.type == "tool_use"]
messages.append({"role": "assistant", "content": resp.content})
messages.append({"role": "user", "content": results})
```

**Pegadinhas de prova**

- "Claude executa a tool" é falso. Claude pede; seu código executa.
- Erro de pareamento (ID diferente, resultado ausente, turno fora de ordem) é estrutural. Ajustar o prompt não resolve.
- Duas descriptions parecidas: a correção é uma exclusion condition em *cada uma*. Se nem assim separam, funda as duas numa tool com parâmetro `type`.
- Exclusion conditions do tipo "se já buscou nesta sessão" dependem do histórico completo. Histórico truncado faz a regra falhar em silêncio.
- Over-tooling degrada a seleção. Comece com o mínimo de tools.
- Seleção de tool piorando depois de N turnos costuma ser context cheia, não schema.

### 4. Streaming

Sem streaming a API entrega a mensagem pronta. Com streaming ela narra a construção em eventos e o seu código monta os blocos. O resultado final é idêntico; o que muda é que você decide o que fazer se a narração parar no meio.

| Evento | O que o handler faz |
| --- | --- |
| `message_start` | Cria o array de conteúdo vazio. |
| `content_block_start` | Abre o slot no índice indicado (um `tool_use` chega com nome e id, sem input). |
| `content_block_delta` | Anexa o fragmento. O input de tool vem como JSON parcial em vários deltas. |
| `content_block_stop` | Fecha o bloco. Primeiro momento em que o JSON do input pode ser parseado. |
| `message_delta` | Registra `stop_reason` e uso final. |
| `message_stop` | Mensagem completa. Só agora o turno vai para o histórico. |

> *Analogia:* download. Arquivo de 60% não se executa, e "a conexão caiu" não é o mesmo que "o download terminou". O marcador de fim é `message_stop`.

Se o stream cair antes de `message_stop`: descarte o turno parcial, não grave no histórico e refaça a requisição a partir do último turno completo. Texto parcial na tela é defeito cosmético; `tool_use` parcial no histórico corrompe a próxima requisição, e o erro aparece no retry, longe da causa.

```python
stop_seen = False
with client.messages.stream(**params) as stream:
    for event in stream:
        if event.type == "message_stop":
            stop_seen = True
    final = stream.get_final_message() if stop_seen else None

if final is None:
    retry_from_last_complete_turn()        # discard the partial turn
else:
    messages.append({"role": "assistant", "content": final.content})
```

**Pegadinhas de prova**

- "O loop de leitura terminou" não equivale a "a mensagem está completa".
- Erro de `tool_use` malformado num retry: verifique antes se o turno anterior veio de um stream interrompido. O schema é o suspeito errado.
- Para resposta curta ou job de backend sem ninguém esperando, chamada sem streaming é mais simples e elimina o risco de estado parcial.
- `stop_reason: tool_use` indica que há tool calls prontas. Qualquer outro valor é outro caminho.

### 5. Context engineering

Tudo o que Claude vê num turno ocupa a context window: system prompt, histórico, tool definitions, cada tool result e a própria resposta. Se a entrada já excede a janela, a API devolve erro 400 antes de gerar. Se cabe mas a geração bate no teto, a resposta para com `stop_reason: model_context_window_exceeded`. A API nunca corta em silêncio o conteúdo antigo; aparar é trabalho da sua aplicação.

> *Analogia:* mesa de trabalho. Cada tool result é um documento que você deixa em cima da mesa. Se não arquivar nada, em poucos turnos o manual de instruções (system prompt) fica soterrado e você passa a trabalhar pior, mesmo sem a mesa ter "quebrado".

| Estratégia | Quando | O que se perde |
| --- | --- | --- |
| Pruning | O caminho recente foi improdutivo ou é só ruído de debug | O trabalho depois do ponto de corte |
| Compaction | Perto do teto, mas quer continuar a mesma tarefa | Detalhes que o resumo não capturou |
| Clearing (sessão nova) | A próxima tarefa é totalmente diferente | Tudo; o que importa precisa estar persistido (ex.: CLAUDE.md) |
| Subagent handoff | Subtarefa autocontida, exploração longa com resposta curta | Visibilidade dos passos intermediários |

Na compaction manual, o prompt do sumarizador define o que o agent vai saber depois. "Resuma a conversa" perde estado crítico; "resuma preservando todos os caminhos de arquivo modificados, decisões e erros com suas soluções" não perde.

**Duas alavancas de custo.** Prompt caching reaproveita o processamento de um prefixo estável (system prompt longo, tool definitions, documento de referência) marcando o fim dele com `cache_control`; até quatro breakpoints. Token counting (`count_tokens`) mede a requisição antes de enviar, sem rodar inferência.

**RAG.** Três pontos de falha: chunking (pedaço pequeno demais perde contexto, grande demais dilui o match; use sobreposição), o match por embedding (semelhança semântica pode perder um identificador exato, daí a busca lexical em paralelo) e a montagem no prompt (se os trechos não chegam na estrutura esperada, o modelo responde de memória). Índice próprio é inspecionável e vale para corpus estável; busca iterativa pelo modelo dispensa infraestrutura e serve para corpus que muda, ao custo de mais tokens por consulta.

**Seleção de modelo.** Mover de tier é decisão medida por eval, nunca só por custo. Veja em "O que mudou" qual é o ponto de partida recomendado hoje.

```python
system = [{"type": "text", "text": LONG_SYSTEM_PROMPT,
           "cache_control": {"type": "ephemeral"}}]     # cache breakpoint

n = client.messages.count_tokens(
    model=MODEL, system=system, tools=tools, messages=messages).input_tokens
if n > BUDGET:                                           # team budget, not the model limit
    messages = compact(messages)                         # before the request, not after it fails
```

**Pegadinhas de prova**

- O teto de 40k do postmortem era um *orçamento do time*, e não o limite do modelo. A prova pode testar essa distinção.
- Meça com o maior input real de produção. Fixtures de dev são sempre menores.
- Janela maior não é solução para tarefa grande; decomposição com subagents é.
- Subagent recebe só a tarefa, o contexto mínimo, as tools necessárias e condições de saída. Ele devolve um resumo.
- Caching exige prefixo idêntico; qualquer mudança antes do breakpoint invalida o cache.

### 6. Construção de agents

Um agent é um tool-use loop de vários passos com context gerenciado e um objetivo. Antes de construir, a pergunta é se o problema precisa mesmo de um.

| Workflow quando… | Agent quando… |
| --- | --- |
| Dá para enumerar os passos em código | Dá para especificar objetivo e tools, mas não o caminho |
| O custo de erro é real e guardrails por passo importam | O caminho não pode ser enumerado de antemão |
| Precisa de observabilidade com ferramentas padrão | Não determinismo é aceitável e as ações são limitadas pelas tools registradas |
| Entradas bem delimitadas, mesma sequência sempre | Entradas variam de forma imprevisível |

> *Analogia:* workflow é uma linha de montagem; agent é um prestador com caixa de ferramentas e uma ordem de serviço. Linha de montagem é mais barata e auditável; prestador resolve o que você não consegue prever.

**Três caminhos de implementação.** O padrão (loop) é o mesmo; muda quanto dele é seu.

| Caminho | Quem roda o loop | Você mantém | Verifique antes |
| --- | --- | --- | --- |
| Loop na Messages API | Seu código, a cada iteração | Tudo: loop, tools, context, retries, saída | O custo de manutenção é todo seu |
| Agent SDK | O SDK, dentro do seu processo | Execução das tools e a aplicação | Quais fontes de configuração carregam (`settingSources`) |
| Managed Agents (beta) | A Anthropic, com sandbox | A definição do agent e a camada de aplicação | Sessões stateful no servidor: fora de ZDR e de BAA HIPAA |

**Quatro passos em qualquer caminho:** registrar tools, escopar o system prompt à tarefa e às tools disponíveis, tratar o loop (toda `tool_use` recebe `tool_result`) e definir exit conditions que não dependam de Claude "resolver parar".

**HITL.** A pergunta que decide onde colocar: qual o pior resultado se este passo rodar sem revisão humana? Três pontos: antes de tool destrutiva (write, delete, send), depois do planejamento e diante de saída inesperada (erro, vazio, fora de faixa).

**Dados regulados.** Privilégio advogado-cliente, HIPAA, GDPR/residência, FedRAMP e política interna decidem endpoint, credenciais, região e destino dos logs antes de qualquer escolha de prompt ou tool. Se a carga tem PHI ou exige ZDR, Managed Agents sai da lista por melhor que seja o encaixe operacional.

```python
DESTRUCTIVE = {"write_file", "delete_record", "send_email"}

for block in tool_calls:
    if block.name in DESTRUCTIVE and env == "production":
        if not await human_approves(block.name, block.input):   # HITL branch
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": "Rejected by reviewer.", "is_error": True})
            continue
    results.append({"type": "tool_result", "tool_use_id": block.id,
                    "content": run(block.name, block.input)})
```

**Pegadinhas de prova**

- Progressão: chamada única → workflow → agent. Suba só quando o padrão mais simples não der conta da variabilidade.
- No caso do arquivo de config, o loop e a exit condition estavam corretos. Faltou o estado intermediário entre "mudança proposta" e "escrita confirmada".
- `validate_config` passar não significa que a mudança é segura; a validação só enxergava o arquivo.
- Agent SDK não é o Anthropic SDK. O primeiro roda um agent loop; o segundo é um wrapper fino da API.
- Do Agent SDK para Managed Agents existe uma etapa de reexpressão (código e arquivos viram recurso versionado da API); não há export direto.
- SOC 2 governa como o sistema é construído e operado; não escolhe endpoint.

### 7. Memória do agent e Skills

| Escopo | Use quando | Custo | Perde |
| --- | --- | --- | --- |
| In-context | Sessão curta, nada precisa sobreviver | Zero de recuperação; tokens crescem a cada turno | Tudo no fim da sessão |
| External storage | Estado atravessa sessões, usuários ou instâncias | Latência de leitura e lógica de read/write | Nada na persistência |
| Resumo | Conversa longa que estouraria o orçamento | Menos tokens; depende do prompt do sumarizador | O que o resumo não guardou |
| Stateless | Job que executa e encerra | Nenhum | Todo contexto anterior |

> *Analogia:* in-context é o que está na sua cabeça durante a reunião; external storage é o prontuário; resumo é a ata; stateless é atendimento de balcão sem cadastro.

O formato das sessões decide. O agent de escalonamento do postmortem rodava bem numa sessão longa em dev; em produção eram várias sessões curtas com histórico acumulado, e na quarta o histórico injetado passou de 40 mil tokens antes da primeira tool call.

**Skills.** Problema parecido, mas com instruções em vez de estado. Um Skill é uma pasta com `SKILL.md`: frontmatter com `name` e `description`, e as instruções abaixo. Só nome e descrição ficam no context desde o início; o conteúdo completo carrega quando o pedido casa com a descrição.

| Padrão | Quando carrega | Bom para |
| --- | --- | --- |
| Skill | Sob demanda, por match de descrição | Conhecimento de tarefa específica (checklist de review, formato de saída de um domínio) |
| CLAUDE.md | Toda sessão | Padrões do projeto que valem sempre |
| Instruções in-context | Todo turno daquela sessão | Trabalho exploratório pontual |

```markdown
---
name: pr-security-review
description: Review a pull request against the team's security checklist.
  Use when the user asks for a security review of a diff or PR.
---
1. List every changed endpoint and its auth requirement.
2. Flag string-built SQL, unvalidated redirects, secrets in code.
3. Output a table: file | line | finding | severity.
```

**Pegadinhas de prova**

- A description do Skill é o critério de match, como a description de uma tool. Vaga, ela não dispara.
- O módulo afirma que subagents *não herdam* Skills nem histórico do pai, mas *herdam* o contexto de permissões. Guarde as duas metades.
- Escolher in-context "porque a janela é grande" é a suposição que mais leva ao erro. Meça histórico + system prompt + tool definitions por sessão.
- Escolha de memória é barata no design e cara em produção, sob pressão.

### 8. Multimodal e batch

Imagem e PDF consomem context antes de Claude ler uma palavra do seu prompt. Claude enxerga a imagem em blocos de 28×28 px, e cada bloco é um visual token:

`tokens = ⌈largura/28⌉ × ⌈altura/28⌉`. Uma imagem de 1000×1000 dá 36 × 36 = 1.296. Imagens acima do limite do tier são reduzidas antes, e a fórmula roda nas dimensões reduzidas.

| Como enviar | Use quando | Custo |
| --- | --- | --- |
| base64 inline | Imagem avulsa, usada uma vez | O payload inteiro viaja em toda requisição |
| URL | Já hospedada em URL pública e estável | Depende de a URL responder na hora; nada de auth ou link que expira |
| Files API (`file_id`) | Mesmo arquivo em várias requisições ou turnos | Upload único; depois só o ID |

PDF usa bloco `document` (e não `image`), com as mesmas três fontes. `title` e `context` são opcionais. As técnicas de prompting continuam valendo, com um extra: diga como tratar ambiguidade visual (sobreposição, oclusão).

**Message Batches API.** Para centenas ou milhares de entradas sem ninguém esperando. Você envia até 100.000 requisições ou 256 MB num lote, recebe um ID, consulta o status até terminar e baixa os resultados. Custa menos por token. A troca é latência: pode levar até 24 h. Os resultados chegam fora de ordem; case pelo `custom_id`.

> *Analogia:* API síncrona é o caixa do banco, um cliente por vez na sua frente. Batch é o malote: você deixa tudo de uma vez, paga menos e busca depois. Fatiar a fila do caixa em grupos menores não vira malote.

```python
import math
def image_tokens(w, h):                 # after any downscaling
    return math.ceil(w / 28) * math.ceil(h / 28)
image_tokens(1000, 1000)                # 1296

batch = client.messages.batches.create(requests=[
    {"custom_id": f"rec-{r.id}",
     "params": {"model": MODEL, "max_tokens": 64,
                "messages": [{"role": "user", "content": r.text}]}}
    for r in records])
# poll until processing_status == "ended", then match results by custom_id
```

**Pegadinhas de prova**

- Loop na API síncrona, mesmo fatiado em chunks, não é batch: são as mesmas N chamadas e os mesmos rate limits.
- Batch em fluxo com usuário esperando passa nos testes e falha em produção.
- Ordem dos resultados é arbitrária. Sem `custom_id` você não sabe o que é de quem.
- Bloco `document` não tem campo `name` obrigatório.
- Calcule o custo com a maior imagem de produção. Um redimensionamento de dez minutos costuma resolver pipeline acima do orçamento.
- Combinação típica offline: Files API + Batches + structured outputs.

### 9. Exercício de debug do módulo: gabarito

| Camada | Bug | Efeito em runtime |
| --- | --- | --- |
| Schema | `"description": "Gets data."` | Claude não tem sinal para decidir quando chamar a tool e erra ou ignora a seleção. |
| Streaming | `stop_seen` é calculado e nunca consultado; o turno é gravado quando o loop de leitura termina | Stream interrompido grava `tool_use` parcial; a requisição seguinte falha na validação. |
| Context (estrutura da mensagem) | Os thinking blocks são filtrados antes de anexar o turno do assistant | O turno com tools volta sem o raciocínio que a regra de devolução exige; a próxima chamada é rejeitada ou perde o thinking. |
| Memória | `build_session_history` concatena todas as transcrições anteriores | O context infla a cada sessão e estoura antes do primeiro turno útil. |

Dois problemas extras que o código também tem e que valem ponto de atenção: cada `tool_result` é anexado numa mensagem user separada (com tool calls paralelas isso quebra o pareamento), e o `while True` só sai em `end_turn`, sem teto de iterações nem tratamento de outros valores de `stop_reason`.

```python
tools = [{
  "name": "get_customer_data",
  "description": "Retrieve the profile and account status of ONE customer by customer ID "
                 "(e.g. 'cus_123'). Use when the user asks about a specific customer. "
                 "Do not use for order history or billing transactions. "
                 "Returns JSON with name, plan and status.",
  "input_schema": {"type": "object",
                   "properties": {"id": {"type": "string", "description": "Customer ID"}},
                   "required": ["id"]},
}]

def run_agent(user_request, session_context, max_turns=10):
    messages = session_context + [{"role": "user", "content": user_request}]
    for _ in range(max_turns):                        # explicit exit condition
        blocks, stop_seen = {}, False
        try:
            with client.messages.stream(model=model, max_tokens=4096, tools=tools,
                                        messages=messages,
                                        thinking={"type": "adaptive"}) as stream:
                for event in stream:
                    if event.type == "content_block_start":
                        blocks[event.index] = init_block(event)
                    elif event.type == "content_block_delta":
                        apply_delta(blocks[event.index], event.delta)
                    elif event.type == "message_stop":
                        stop_seen = True
        except ConnectionError:
            pass
        if not stop_seen:
            continue                                  # discard partial turn, retry
        response = finalize(blocks)
        messages.append({"role": "assistant",
                         "content": assemble(blocks)})  # ALL blocks, thinking included
        if response.stop_reason != "tool_use":
            return response
        results = [{"type": "tool_result", "tool_use_id": b.id,
                    "content": execute_tool(b.name, b.input)}
                   for b in response.content if b.type == "tool_use"]
        messages.append({"role": "user", "content": results})   # one user turn
    raise RuntimeError("max_turns reached")

def build_session_context(user_id):
    summary = store.load_summary(user_id)             # external storage, not full transcripts
    return [{"role": "user", "content": f"<prior_context>{summary}</prior_context>"},
            {"role": "assistant", "content": "Understood."}] if summary else []
```

---

## O que mudou

Comparação do módulo com a documentação consultada em 27/11/2026. **[desatualizado]** o módulo diverge da doc. **[nuance]** o módulo está certo, mas a doc acrescenta um detalhe que muda uma resposta. Em todos os casos a prova pode cobrar a versão do módulo, então guarde as duas.

### [desatualizado] Modelo de partida

- **Módulo diz:** Comece no Sonnet. Suba para o Opus só quando um eval mostrar que o Sonnet não atinge a qualidade; desça para o Haiku só com eval.
- **Doc diz hoje:** A visão geral de modelos diz para começar no Claude Opus 5.5 na maioria das cargas e usar o Claude Fable 5.2 quando os evals no Opus com effort mais alto ainda ficarem aquém. A página de escolha de modelo oferece dois caminhos: começar pelo Haiku 5.5 (eficiência) ou pelo Opus 5.5 (capacidade).
- **Por que importa:** O princípio que a prova cobra continua igual: mudar de tier é decisão medida por eval. O que mudou foi o ponto de partida recomendado. Se a alternativa disser "Sonnet é o default equilibrado", é a versão do módulo.
- **Fonte:** https://platform.claude.com/docs/en/models/overview

### [desatualizado] Lineup, context window e preços

- **Módulo diz:** Quatro tiers (Fable, Opus, Sonnet, Haiku). Modelos atuais têm pelo menos 200k de context; os flagships servem 1M. A tabela do postmortem diz "1M no Opus e Sonnet atuais".
- **Doc diz hoje:** Lineup atual: Claude Fable 5.2 ($8 / $40 por MTok), Opus 5.5 ($4 / $20), Sonnet 5.5 ($2 / $10) e Haiku 5.5 (a partir de $0,10 / $0,50). Os quatro têm 1M de context por padrão, sem beta header, e 128K de saída máxima. Janela de 200k ficou para modelos anteriores, como Haiku 4.5 e Sonnet 4.5. No Haiku 5.5, prompts acima de 100 mil tokens custam mais.
- **Por que importa:** Cálculos de orçamento e de "quantas imagens ou páginas cabem" mudam: 600 por requisição em modelos de 1M, 100 nos de 200k. Para a prova, o número seguro do módulo é "no mínimo 200k".
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/context-windows

### [nuance] Thinking: ligado por padrão e nem sempre desligável

- **Módulo diz:** Você liga o thinking com o parâmetro onde ele ainda não vem ligado, e ajusta a profundidade com effort.
- **Doc diz hoje:** Nos modelos Claude 5 em diante o adaptive thinking já vem ligado. Opus 5.5 e os modelos Fable rejeitam "disabled" com erro 400; no Sonnet 5.5 o mínimo é o modo between_tools; o Haiku 5.5 aceita desligar até effort high. Níveis de effort: low, medium, high, xhigh, max, em output_config.effort. O default varia por modelo (medium no Opus 5.5 e Haiku 5.5, high no Fable 5.2 e Sonnet 5.5). O campo display aceita summarized, omitted e updates (beta).
- **Por que importa:** A linha da tabela do módulo "tarefa mecânica: deixe desligado" nem sempre é executável nos modelos novos. O equivalente prático é baixar o effort ou escolher um modelo que aceite desligar. A lógica de decisão do módulo segue valendo na prova.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/thinking

### [nuance] Regra de devolução dos thinking blocks

- **Módulo diz:** Todo thinking block tem de voltar exatamente como chegou; se você editar, resumir ou remover, a API rejeita a requisição.
- **Doc diz hoje:** A doc separa três casos. Obrigatório: dentro de um turno com tools, devolver os blocos completos. Bloco modificado, reordenado ou parcialmente removido dá erro 400. Fora de tool use, você pode omitir o thinking de turnos anteriores, e a própria API filtra o que não precisa. Se o histórico ficar incompatível (por exemplo, alternar o thinking no meio do turno), a API pode desativar o thinking daquela requisição em silêncio, sem erro. Nos modelos 5.5, 5.2 e 5.1 há ainda uma checagem de prefixo: alterar system, tools ou mensagens anteriores pode invalidar os blocos seguintes.
- **Por que importa:** Para a prova, fique com a regra simples do módulo: devolva tudo inalterado. No código real, saiba que o sintoma nem sempre é erro; pode ser perda silenciosa de raciocínio. E não edite o histórico antigo no cliente: use compaction ou context editing no servidor.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/thinking

### [nuance] Prefill, tool_choice forçado e parâmetros de amostragem

- **Módulo diz:** JSON outputs e prefilling não podem ser usados na mesma requisição; escolha um.
- **Doc diz hoje:** Os modelos Claude 4.6 em diante rejeitam prefill do turno final do assistant com erro 400, com ou sem structured outputs. Opus 5.5, Sonnet 5.5 e Fable 5.2/5.1 também rejeitam tool_choice forçado (any ou tool); a doc manda usar auto com strict tool use ou structured outputs. E temperature, top_p e top_k fora do default dão erro 400 nos modelos atuais.
- **Por que importa:** Padrões antigos de "forçar formato" (prefill com chave, tool_choice forçado, temperature 0) deixaram de funcionar nos modelos novos. Structured outputs é o mecanismo que sobrou. A incompatibilidade citada pelo módulo continua verdadeira.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/thinking

### [nuance] Structured outputs: limites que o módulo não cita

- **Módulo diz:** Uma restrição por schema "não escorrega"; só refusal e truncamento escapam.
- **Doc diz hoje:** Recurso em GA, sem beta header (o parâmetro antigo output_format foi depreciado). Limites por requisição: 20 tools com strict, 24 parâmetros opcionais e 16 parâmetros com union types; acima disso, erro 400. Um terceiro caso de saída inesperada: a capitalização de valores enum e const não é garantida, e a doc recomenda comparar sem diferenciar maiúsculas. Incompatível também com citations. Propriedades required saem antes das opcionais.
- **Por que importa:** O classificador do módulo sofria justamente com "Billing" e "billing". Com enum em structured outputs o problema fica raro, mas a doc avisa que não é impossível. Normalize o casing no parser.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/structured-outputs

### [nuance] Onde fica disable_parallel_tool_use

- **Módulo diz:** Use disable_parallel_tool_use para forçar uma tool call por turno.
- **Doc diz hoje:** O campo fica dentro do objeto tool_choice, e não no nível superior da requisição. Com tool_choice auto, significa no máximo uma tool por resposta; com any ou tool, exatamente uma.
- **Por que importa:** Pergunta de detalhe de API. Lembre que any e tool não são aceitos nos modelos mais novos, então na prática a combinação é auto com disable_parallel_tool_use.
- **Fonte:** https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use

### [desatualizado] MCP connector

- **Módulo diz:** Exige o beta header mcp-client-2025-11-20. defer_loading adia o carregamento da tool até o modelo precisar.
- **Doc diz hoje:** O header 2025-11-20 continua valendo, e já existe o mcp-client-2026-09-15, que inclui tudo do anterior e permite fixar a lista de tools de um servidor (campo tools no mcp_toolset e blocos mcp_tool_listing na resposta). Disponível na Claude API, Claude Platform on AWS, Google Cloud (gerenciado pela Anthropic) e Microsoft Foundry; fora do Amazon Bedrock. A doc descreve defer_loading como usado junto com a tool search tool. Só tool calls do MCP são suportadas (sem prompts nem resources). Não elegível a ZDR nem HIPAA.
- **Por que importa:** Se a prova perguntar o header, 2025-11-20 é a resposta do módulo e segue correta. Num projeto real, MCP connector não entra em carga com ZDR.
- **Fonte:** https://platform.claude.com/docs/en/agents-and-tools/mcp-connector

### [desatualizado] Files API

- **Módulo diz:** Em beta e indisponível no Bedrock e no Vertex AI.
- **Doc diz hoje:** A Files API saiu do beta e não precisa de beta header (o antigo files-api-2025-04-14 ainda funciona, com o formato de resposta antigo). Disponível na Claude API, Claude Platform on AWS, Google Cloud (gerenciado pela Anthropic) e Microsoft Foundry; o Bedrock não aparece na lista. Limites: 500 MB por arquivo e 1 TB por organização. Não elegível a ZDR nem HIPAA.
- **Por que importa:** A resposta "beta" pode aparecer na prova por causa do módulo. No código atual, use client.files em vez de client.beta.files.
- **Fonte:** https://platform.claude.com/docs/build-with-claude/files

### [desatualizado] Skills na Messages API

- **Módulo diz:** Integração em beta que exige dois headers: code-execution-2025-08-25 e skills-2025-10-02.
- **Doc diz hoje:** Skills na API saíram do beta e não exigem header (skills-2025-10-02 ainda é aceito). O requisito é a tool code_execution no array tools; os Skills vão no parâmetro container, com type anthropic ou custom, skill_id e version. Máximo de 20 Skills por requisição. Continuam rodando no container de code execution, sem acesso à rede e sem instalar pacotes. Não elegíveis a ZDR.
- **Por que importa:** O ponto conceitual do módulo segue correto: o Skill roda no container de code execution, e não no ambiente da sua aplicação. Os nomes dos headers são a parte que envelheceu.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/skills-guide

### [nuance] Compaction na API

- **Módulo diz:** Server-side compaction é uma estratégia em beta; a alternativa é resumir manualmente no cliente.
- **Doc diz hoje:** Hoje são duas modalidades em beta. Sob demanda: header compact-2026-09-04 e parâmetro compaction no nível superior; você decide quando compactar, e a doc recomenda esta onde estiver disponível. Por limite de tokens: header compact-2026-01-12 e edit do tipo compact_20260112 em context_management, com gatilho padrão de 150 mil tokens de entrada e mínimo de 50 mil. O parâmetro instructions substitui o prompt de resumo padrão por inteiro. Context editing é o recurso separado para limpar tool results ou thinking antigos por regra.
- **Por que importa:** A lição do módulo sobre o prompt do sumarizador vale também no servidor: instructions substitui, não complementa. Se você escrever um prompt vago, perde estado do mesmo jeito.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/compaction

### [desatualizado] Default de settingSources no Agent SDK

- **Módulo diz:** Não confie no default; defina settingSources explicitamente e confirme o comportamento atual na referência.
- **Doc diz hoje:** A doc atual é explícita: omitir settingSources equivale a ["user", "project", "local"], ou seja, o SDK carrega as mesmas configurações de disco do Claude Code CLI (CLAUDE.md, Skills, hooks). Para isolar, passe settingSources: []. Mesmo assim, política gerenciada, ~/.claude.json e auto memory são lidos de qualquer forma. Versões anteriores da doc diziam o contrário (nada carregava por padrão), o que explica a cautela do módulo.
- **Por que importa:** A recomendação do módulo (definir explicitamente) continua sendo a resposta segura na prova. O dado novo é o default e o aviso para multi-tenant: [] sozinho não isola tudo.
- **Fonte:** https://code.claude.com/docs/en/agent-sdk/claude-code-features

### [nuance] Managed Agents: detalhes novos

- **Módulo diz:** Beta, também disponível na Claude Platform on AWS; sessões stateful, fora de ZDR e de BAA HIPAA.
- **Doc diz hoje:** Tudo confirmado, com três acréscimos. Também está em beta no Google Cloud (gerenciado pela Anthropic). Existe um conceito de environment: sandbox na nuvem da Anthropic ou self-hosted na sua infraestrutura. E há uma exceção de ZDR para o Managed Agents self-hosted, em que você guarda os dados; HIPAA segue não elegível em qualquer modalidade. Endpoints de memory store usam outro header (agent-memory-2026-07-22).
- **Por que importa:** A regra do módulo para dados regulados não muda: com PHI, Managed Agents está fora. A exceção self-hosted é detalhe que a prova dificilmente cobra, mas muda decisões reais de ZDR.
- **Fonte:** https://platform.claude.com/docs/en/managed-agents/overview

### [nuance] Limites de resolução de imagem

- **Módulo diz:** Cada tier tem um limite de lado maior e de visual tokens; os modelos mais novos aceitam imagens bem maiores. Confira os valores na página de Vision.
- **Doc diz hoje:** Tier standard: 1.568 px no lado maior e 1.568 visual tokens. Tier de alta resolução (Claude 4.7 em diante, automático): 2.576 px e 4.784 visual tokens. Exemplo da doc: uma imagem 1920×1080 custa 1.560 tokens no standard (reduzida para 1456×819) e 2.691 no de alta resolução. Imagem por URL não é aceita no Bedrock nem no Google Cloud, que só recebem base64.
- **Por que importa:** A mesma imagem pode custar até cerca de três vezes mais num modelo novo. Em questão de cálculo, verifique primeiro se a imagem passa do limite do tier antes de aplicar a fórmula.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/vision

### [nuance] Message Batches API: números e uma correção

- **Módulo diz:** Custo por token menor; latência de até 24 h; com batch "o rate limit não dispara".
- **Doc diz hoje:** O desconto é de 50%. A maioria dos lotes termina em menos de uma hora; o que não terminar em 24 h expira e não é cobrado. Resultados ficam disponíveis por 29 dias. Rate limits continuam existindo: valem para as chamadas HTTP da Batches API e para o número de requisições em fila. Streaming não é suportado em batch. Batch não é elegível a ZDR nem a HIPAA.
- **Por que importa:** A frase do módulo sobre rate limit é simplificação: você deixa de bater nos limites da API síncrona, mas batch tem os seus. Para carga com PHI, batch está fora.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/batch-processing

### [nuance] Prompt caching: modo automático

- **Módulo diz:** Você ativa marcando um breakpoint com cache_control no último bloco que quer em cache; até quatro breakpoints.
- **Doc diz hoje:** Além dos breakpoints explícitos, existe caching automático: um único cache_control no nível superior da requisição, e a API move o breakpoint para o último bloco cacheável a cada turno (ele ocupa um dos quatro slots). TTL padrão de 5 minutos, com opção de 1 hora a 2× o preço base de entrada na escrita. Leitura de cache custa 10% do input base em geral, 5% no Opus 5.5 e Sonnet 5.5 e 2,5% no Fable 5.2. Mudar a configuração de thinking ou o effort invalida o cache.
- **Por que importa:** Para conversa multi-turn, o modo automático é o caminho mais curto. O conceito que a prova cobra (prefixo estável, idêntico, até quatro breakpoints) não mudou.
- **Fonte:** https://platform.claude.com/docs/en/build-with-claude/prompt-caching

### [nuance] Subagents e Skills no Claude Code

- **Módulo diz:** Subagents não herdam Skills do pai; se precisar, liste o Skill explicitamente na configuração do subagent. O contexto de permissões é herdado.
- **Doc diz hoje:** A doc confirma que subagents não herdam os Skills invocados pelo pai nem o histórico, e herdam regras e modo de permissão. Mas esclarece que o campo skills controla o que é pré-carregado, e não o que é acessível: sem ele, o subagent ainda pode descobrir e invocar Skills de projeto, usuário e plugin pela Skill tool. Para impedir, remova Skill das tools do subagent. Subagents também podem criar outros subagents, até três níveis por padrão.
- **Por que importa:** Na prova, a frase do módulo ("listar explicitamente") é a esperada. Na prática, listar garante que o conteúdo esteja no context desde o início, o que é diferente de "sem listar ele não enxerga".
- **Fonte:** https://code.claude.com/docs/en/sub-agents

### Conferido e sem divergência

- Fórmula de imagem ⌈largura/28⌉ × ⌈altura/28⌉ e o exemplo 1000×1000 = 1.296.
- `budget_tokens` depreciado, erro 400 a partir do Claude 4.7; texto do thinking omitido por padrão nos modelos novos; thinking cobrado como output.
- Structured outputs: `output_config.format` com `json_schema`, `strict: true`, cache de gramática por 24 h desde o último uso, system prompt extra cobrado, exceções de refusal e `max_tokens`, incompatível com prefilling.
- Context window: entrada maior que a janela dá erro 400; geração que bate no teto para com `model_context_window_exceeded` (Claude 4.5 em diante).
- Prompt caching: `cache_control` tipo `ephemeral`, até quatro breakpoints.
- Managed Agents: beta, header `managed-agents-2026-04-01`, sessões stateful, fora de ZDR e de BAA HIPAA.
- Message Batches API: 100.000 requisições ou 256 MB, até 24 h, resultados sem ordem garantida, `custom_id`.
- MCP connector: header `mcp-client-2025-11-20`, `mcp_toolset` com `default_config` e `configs`, só servidores remotos.
- Residência de dados: a doc lista `inference_geo` com valores `us` e `global` e workspace geo apenas `us`, o que bate com "a API direta não oferece residência na UE".

### Não verificado na documentação

- As três rotas FedRAMP (Claude for Government via Palantir, Bedrock GovCloud, Vertex Assured Workloads) e a afirmação sobre AWS Marketplace. O módulo manda conferir em trust.anthropic.com.
- O detalhe de logging para privilégio advogado-cliente (conteúdo de conversa não capturado por padrão no tráfego direto da API).
- Transportes do MCP (stdio, Streamable HTTP, SSE antigo depreciado) e o nome `ListToolsRequest`: vêm da especificação do MCP, que não consultei hoje. A página do MCP connector confirma apenas que ele aceita Streamable HTTP e SSE e não conecta stdio.
- Comandos `/compact` e `/clear` do Claude Code: não reconferidos hoje.
- "Tool outputs de produção são 3 a 5 vezes maiores" e o ganho de performance de busca agêntica sobre índice: números ilustrativos do módulo, sem fonte na doc.
- Rota HIPAA via Bedrock ou Vertex e os detalhes do Implementation Guide. Confirmei só que o BAA exclui Console e recursos em beta, e que Batch e Files API não são cobertos.

### Inconsistências internas do módulo

- stdio: um trecho diz que exige gerenciar o cliente MCP via SDK; outro diz que exige Claude Desktop ou Claude Code como cliente.
- O takeaway 5 fala em sessão que aguenta "cinquenta turnos" em teste; o corpo do texto fala em vinte.
- O refactor de memória aparece como "uma hora", como "bem mais demorado sob pressão" e, no takeaway 7, "cerca de uma hora contra vinte minutos no design".
- O glossário diz que subagents não herdam contexto; o texto diz que herdam o contexto de permissões.
- O módulo afirma que seleção de modelo é ensinada em outro módulo, mas dedica uma seção a ela.

---

## Simulado

15 questões de cenário. Escolha uma alternativa e abra o bloco para ver a resposta e o porquê de cada opção.

### Questão 1 · fácil

Um classificador de tickets devolve ora "Billing", ora "billing", ora uma frase inteira. A categoria está sempre certa, mas o router que consome a saída quebra. Qual é a correção indicada?

- A) Reescrever a instrução detalhando melhor cada categoria
- B) Adicionar um output constraint com o conjunto fixo de labels e exemplos few-shot com o formato exato
- C) Ativar extended thinking com effort alto
- D) Trocar para um modelo de tier superior

<details>
<summary>Resposta</summary>

**Correta: B**

- A) Errada. Mais descrição não fixa a forma da saída; é o padrão das seis passadas que só alongam o prompt.
- B) **Correta.** Forma errada com conteúdo certo indica output constraint ausente; o few-shot mostra o casing exato.
- C) Errada. Thinking não melhora tarefa mecânica; só adiciona custo e latência.
- D) Errada. O modelo entendeu a tarefa. O que falta é a especificação da saída.

</details>

### Questão 2 · médio

Um extrator em produção deve devolver JSON. Nos casos testados funciona, mas em entradas inesperadas a resposta vem com uma frase antes do JSON e o parser falha. O prompt já diz "return only JSON". Qual mudança é a mais robusta?

- A) Repetir a instrução em maiúsculas no fim do prompt
- B) Fazer prefill da resposta do assistant com uma chave de abertura
- C) Usar structured outputs com output_config.format do tipo json_schema
- D) Aumentar max_tokens

<details>
<summary>Resposta</summary>

**Correta: C**

- A) Errada. Continua sendo um pedido no prompt, que vale nos casos testados e escorrega nos demais.
- B) Errada. Prefill é incompatível com JSON outputs, e os modelos atuais rejeitam prefill com erro 400.
- C) **Correta.** Com constrained decoding a API só permite tokens que mantêm a saída válida no schema.
- D) Errada. O problema é a forma da saída, não o tamanho.

</details>

### Questão 3 · médio

Com structured outputs ativos, uma em cada 500 respostas ainda falha no parse. O log mostra stop_reason igual a max_tokens nessas respostas. O que está acontecendo e o que fazer?

- A) A resposta foi truncada antes de fechar a estrutura; o código deve checar stop_reason e repetir com max_tokens maior
- B) O cache de gramática de 24 h expirou e o schema deixou de ser aplicado
- C) Structured outputs não funcionam com streaming
- D) O schema tem campos opcionais demais e a API ignorou a restrição

<details>
<summary>Resposta</summary>

**Correta: A**

- A) **Correta.** Truncamento é uma das exceções documentadas: a saída para no meio da estrutura e não bate com o schema.
- B) Errada. Cache expirado só causa latência de recompilação na chamada seguinte; a restrição continua valendo.
- C) Errada. Structured outputs são compatíveis com streaming.
- D) Errada. Excesso de complexidade gera erro 400 na requisição, e não saída inválida silenciosa.

</details>

### Questão 4 · fácil

Um job noturno classifica 5.000 registros chamando a API síncrona em loop e esbarra em rate limit sempre no mesmo ponto. Ninguém espera a resposta em tempo real. Qual é o padrão correto?

- A) Dividir a lista em chunks menores e manter o loop
- B) Ativar streaming em cada chamada
- C) Usar prompt caching para eliminar o rate limit
- D) Enviar tudo pela Message Batches API e casar os resultados pelo custom_id

<details>
<summary>Resposta</summary>

**Correta: D**

- A) Errada. Chunks não mudam o que a API vê: continua uma requisição síncrona por item.
- B) Errada. Streaming muda a entrega da resposta, não o número de chamadas.
- C) Errada. Caching reduz custo de prefixo repetido; não é um modelo de submissão para volume offline.
- D) **Correta.** Carga offline de alto volume é o caso do batch: assíncrono, mais barato, com resultados fora de ordem identificados pelo custom_id.

</details>

### Questão 5 · difícil

Um agent com adaptive thinking e tools passou a receber erro 400 na chamada que devolve o tool result. Para economizar context, o dev encurta o texto de cada thinking block antes de anexar o turno do assistant ao histórico. O que corrigir?

- A) Desligar o thinking apenas entre a tool call e o tool result
- B) Devolver os thinking blocks (inclusive redacted_thinking) completos e inalterados junto com o tool_use, e tratar a pressão de context com compaction ou context editing
- C) Manter só o primeiro e o último thinking block de cada turno
- D) Mover o texto dos thinking blocks para o system prompt

<details>
<summary>Resposta</summary>

**Correta: B**

- A) Errada. Alternar o thinking no meio de um turno não é suportado; a API desativa o thinking daquela requisição em silêncio.
- B) **Correta.** A signature valida o bloco original; qualquer edição quebra a verificação. Context se libera no servidor, sem tocar nos blocos.
- C) Errada. Não é permitido remover parcialmente nem reordenar os blocos do turno.
- D) Errada. Isso altera o prefixo da conversa e não preserva a sequência que o modelo gerou.

</details>

### Questão 6 · médio

Há duas tools: search_docs ("Use this to find information about the product") e get_context_summary ("Use this to retrieve relevant information from the current session"). Claude chama search_docs mesmo quando a resposta já está na conversa. Qual é a correção?

- A) Renomear as tools para nomes mais distintos
- B) Marcar todos os parâmetros como required
- C) Adicionar a cada description uma exclusion condition dizendo quando não usar a tool
- D) Registrar uma terceira tool só para rotear

<details>
<summary>Resposta</summary>

**Correta: C**

- A) Errada. Os nomes já são distintos; com descriptions equivalentes, o nome sozinho não desambigua.
- B) Errada. Campos obrigatórios sem necessidade fazem Claude inventar valores e não ajudam na seleção.
- C) **Correta.** As duas descriptions dizem "encontrar informação"; a fronteira entre elas precisa estar escrita nas duas.
- D) Errada. Mais uma tool aumenta a superfície de decisão e piora o problema.

</details>

### Questão 7 · médio

Num único turno, Claude devolve três blocos tool_use independentes, com stop_reason igual a tool_use. Como o código deve responder?

- A) Executar as três e enviar uma única mensagem user com três blocos tool_result, cada um com o tool_use_id correspondente
- B) Enviar três mensagens user seguidas, uma para cada tool_result
- C) Responder só à primeira e aguardar Claude pedir as outras novamente
- D) Enviar os três resultados como texto livre na próxima mensagem user

<details>
<summary>Resposta</summary>

**Correta: A**

- A) **Correta.** Todos os tool_use de um turno são resolvidos juntos, no turno user imediatamente seguinte, pareados por ID.
- B) Errada. Resultados em mensagens separadas não ficam todos no turno imediatamente seguinte e falham na validação.
- C) Errada. Um tool_use sem tool_result correspondente faz a API rejeitar a próxima requisição.
- D) Errada. Sem bloco tool_result e sem ID, Claude não consegue ligar resultado e pedido.

</details>

### Questão 8 · difícil

Um agent com streaming falha num retry com erro de validação apontando um tool_use malformado. O handler anexa o turno do assistant ao histórico quando o loop de leitura termina. Nos testes locais isso nunca aconteceu. Qual é a causa raiz mais provável?

- A) A description da tool é vaga
- B) A lógica de retry está reenviando o custom_id errado
- C) A context window encheu
- D) O stream foi interrompido antes de message_stop e o turno parcial foi gravado no histórico

<details>
<summary>Resposta</summary>

**Correta: D**

- A) Errada. Description vaga causa seleção errada de tool, e não JSON de input truncado.
- B) Errada. custom_id pertence à Message Batches API e não participa desse fluxo.
- C) Errada. Context cheia produz erro de prompt longo ou um stop_reason próprio, não um tool_use malformado.
- D) **Correta.** Fim do loop de leitura não equivale a mensagem completa; o erro só aparece na requisição seguinte, longe da causa.

</details>

### Questão 9 · fácil

Um pipeline recebe faturas em formato fixo e executa sempre a mesma sequência: extrair campos, validar, gravar. O custo de erro é alto e o time exige observabilidade com as ferramentas de log que já usa. Qual padrão escolher?

- A) Um agent com todas as tools disponíveis registradas
- B) Um workflow com os passos definidos em código
- C) Um agent orquestrando um subagent por etapa
- D) Managed Agents com sessão de longa duração

<details>
<summary>Resposta</summary>

**Correta: B**

- A) Errada. Agent acrescenta não determinismo e custo de context sem trazer capacidade nova aqui.
- B) **Correta.** Passos enumeráveis, entradas delimitadas, custo de erro real e observabilidade padrão são os critérios de workflow.
- C) Errada. Subagents resolvem pressão de context em tarefas longas, e não uma sequência fixa de três passos.
- D) Errada. Managed Agents serve para execução longa e sandbox gerenciada, o que o cenário não pede.

</details>

### Questão 10 · médio

Em desenvolvimento, um agent completava 20 turnos com tool results de cerca de 800 tokens. Em produção, com tool results de cerca de 3.200 tokens, ele começa a escolher tools erradas a partir do turno 8. O que investigar primeiro?

- A) Reescrever as descriptions das tools
- B) Aumentar o effort do thinking
- C) Medir o uso de tokens contra o orçamento de context e aplicar pruning ou compaction dos tool results
- D) Trocar o transporte do servidor MCP

<details>
<summary>Resposta</summary>

**Correta: C**

- A) Errada. Degradação depois de um número fixo de turnos aponta para context, não para schema.
- B) Errada. Mais raciocínio não devolve ao modelo instruções que foram soterradas.
- C) **Correta.** Tool results acumulados e nunca podados empurram para fora as instruções iniciais; o sintoma imita falha de seleção.
- D) Errada. O transporte não afeta o conteúdo que ocupa a context window.

</details>

### Questão 11 · médio

Sessões multi-turn de um assistente enviam em toda requisição o mesmo system prompt de 8 mil tokens e o mesmo conjunto de tool definitions. Qual alavanca reduz mais o custo desses tokens repetidos sem mudar o comportamento?

- A) Prompt caching, marcando o fim do prefixo estável com cache_control
- B) Message Batches API
- C) Compaction do histórico da conversa
- D) Reduzir max_tokens

<details>
<summary>Resposta</summary>

**Correta: A**

- A) **Correta.** Prefixo estável e idêntico entre turnos é o melhor candidato a cache: as leituras pagam uma fração do preço.
- B) Errada. Batch é assíncrono e não serve para uma sessão interativa.
- C) Errada. Compaction resume o histórico; o prefixo fixo continua sendo enviado inteiro.
- D) Errada. max_tokens limita a saída e não mexe no custo da entrada repetida.

</details>

### Questão 12 · difícil

Uma healthtech precisa de um agent que roda por horas processando PHI sob um BAA. O time gostaria de não manter o loop por conta própria. Qual caminho é viável hoje?

- A) Managed Agents, porque foi feito para execução de longa duração
- B) Agent SDK ou loop próprio na Messages API, em uma configuração coberta pelo BAA
- C) Managed Agents com um beta header que habilita ZDR
- D) Console e Workbench com os logs desativados

<details>
<summary>Resposta</summary>

**Correta: B**

- A) Errada. O encaixe operacional é bom, mas as sessões ficam armazenadas no servidor e não são elegíveis a BAA HIPAA.
- B) **Correta.** A restrição regulatória escolhe o caminho antes da conveniência; o loop fica com o time ou com o SDK no próprio processo.
- C) Errada. Não existe esse header; a única exceção de ZDR é a modalidade self-hosted, e HIPAA segue não elegível.
- D) Errada. Console e Workbench não são cobertos pelo BAA.

</details>

### Questão 13 · médio

Um agent de edição de configuração corrigiu um rate limit que estava fora da faixa, validou e gravou no ambiente do cliente. A validação passou, o loop saiu como projetado e, minutos depois, sistemas que dependiam do valor antigo quebraram. O que faltou no design?

- A) Um limite maior de iterações no loop
- B) Uma tool de validação mais rápida
- C) Extended thinking no passo de validação
- D) Um checkpoint HITL antes de a escrita irreversível atingir a produção

<details>
<summary>Resposta</summary>

**Correta: D**

- A) Errada. O loop convergiu em uma iteração; o limite nunca foi o problema.
- B) Errada. A validação funcionou; ela só enxergava o arquivo, não os sistemas dependentes.
- C) Errada. Mais raciocínio não dá ao agent visibilidade do que depende daquele valor.
- D) **Correta.** Faltou o estado entre "mudança proposta" e "escrita confirmada", com revisão humana para ação que não se desfaz.

</details>

### Questão 14 · médio

Um checklist de code review com 3 mil tokens é usado em cerca de 10% das tarefas. Hoje ele está no CLAUDE.md e ocupa context em todas as sessões. Qual padrão reduz esse custo sem perder o checklist?

- A) Colar o checklist em cada mensagem do usuário
- B) Guardar em external storage e injetar sempre no início da sessão
- C) Transformá-lo em um Skill que carrega sob demanda quando o pedido casa com a descrição
- D) Mover o checklist para o system prompt

<details>
<summary>Resposta</summary>

**Correta: C**

- A) Errada. Isso cobra o checklist em todo turno, o que é pior que o cenário atual.
- B) Errada. Injetar sempre mantém o custo fixo por sessão; só muda onde o texto está guardado.
- C) **Correta.** Só nome e descrição ficam no context desde o início; o conteúdo completo entra quando a tarefa pede.
- D) Errada. O system prompt também é enviado em toda requisição.

</details>

### Questão 15 · difícil

Uma imagem de 1400×700 px, abaixo dos limites de redimensionamento do modelo, é enviada numa requisição. Pela fórmula atual da documentação, quantos visual tokens ela custa?

- A) 1.250
- B) Cerca de 1.307
- C) 980.000
- D) 1.568

<details>
<summary>Resposta</summary>

**Correta: A**

- A) **Correta.** ⌈1400/28⌉ × ⌈700/28⌉ = 50 × 25 = 1.250.
- B) Errada. Esse é o resultado da fórmula antiga (largura × altura ÷ 750), que a doc atual não usa.
- C) Errada. Isso é a contagem de pixels; o custo é por bloco de 28×28.
- D) Errada. 1.568 é o teto de visual tokens do tier standard, e não o custo desta imagem.

</details>

**Faixas de resultado:** menos de 9 acertos: revise a Explicação e o que mudou, depois refaça. De 9 a 12: bom caminho, reveja as que errou. 13 ou mais: pronto para este módulo.

---

## Glossário

- **adaptive thinking**: Modo atual de thinking: o modelo decide quando e quanto raciocinar em cada requisição.
- **agent**: Sistema em que o modelo decide, em loop, quais tools chamar para atingir um objetivo.
- **agent loop**: Ciclo chamar modelo → executar tools → devolver resultados, repetido até a condição de saída.
- **Agent SDK**: Biblioteca (Python e TypeScript) que roda no seu processo o mesmo agent loop do Claude Code.
- **BAA**: Business Associate Agreement: contrato exigido pela HIPAA para um fornecedor tratar PHI.
- **base64**: Codificação que transforma os bytes do arquivo em texto para viajar dentro da requisição.
- **batch**: Lote de requisições processado de forma assíncrona.
- **beta header**: Cabeçalho anthropic-beta que libera um recurso ainda não estável.
- **breakpoint**: Ponto marcado com cache_control; tudo antes dele forma o prefixo em cache.
- **budget_tokens**: Controle antigo de orçamento fixo de thinking. Depreciado; dá erro 400 nos modelos novos.
- **cache_control**: Campo que marca até onde o prefixo deve ser guardado em cache.
- **chunking**: Dividir documentos em pedaços recuperáveis para a busca.
- **CLAUDE.md**: Arquivo de instruções do projeto que o Claude Code carrega em toda sessão.
- **compaction**: Trocar turnos antigos por um resumo para liberar context sem recomeçar.
- **constrained decoding**: A API só deixa o modelo gerar tokens que mantêm a saída válida no schema.
- **content_block_delta**: Evento de streaming com um fragmento de texto, de JSON de tool ou de thinking.
- **content_block_stop**: Evento que fecha um bloco; só depois dele o input de uma tool pode ser parseado.
- **context window**: Total de tokens que o modelo consegue considerar numa requisição, entrada e saída somadas.
- **custom_id**: ID que você dá a cada requisição do batch para casar o resultado com a entrada.
- **defer_loading**: Adia o envio da description da tool ao modelo, reduzindo o context inicial.
- **effort**: Parâmetro (low a max) que orienta quanto trabalho o modelo investe na resposta, raciocínio incluído.
- **embedding**: Vetor numérico que representa o significado de um texto, usado em busca por semelhança.
- **eval**: Conjunto de testes que mede a qualidade do modelo ou do prompt na sua tarefa.
- **exclusion condition**: Frase na description dizendo quando NÃO usar a tool.
- **exit condition**: Critério explícito de parada do loop, que não depende do modelo decidir encerrar.
- **extended thinking**: Modo em que o modelo raciocina passo a passo antes de responder; no modo antigo, com orçamento fixo.
- **external storage**: Estado gravado fora do modelo (banco de dados) e lido de volta quando necessário.
- **few-shot**: Dar um ou mais exemplos de entrada e saída para o modelo copiar o padrão.
- **file_id**: Identificador devolvido pela Files API, usado no lugar dos bytes do arquivo.
- **Files API**: Upload único de um arquivo que passa a ser referenciado por file_id nas requisições.
- **HIPAA**: Lei dos EUA que regula dados de saúde identificáveis.
- **HITL**: Human-in-the-loop: pausa para aprovação humana antes de uma ação de consequência.
- **in-context**: Estado guardado na própria conversa; some quando a sessão acaba.
- **input_schema**: JSON Schema dos parâmetros que a tool aceita.
- **JSON schema**: Descrição formal de um JSON válido: campos, tipos e quais são obrigatórios.
- **Managed Agents**: Serviço em beta em que a Anthropic roda o loop e a sandbox; você define o agent e troca eventos.
- **max_tokens**: Limite rígido de tokens que o modelo pode gerar na resposta, thinking incluído.
- **MCP**: Model Context Protocol: padrão para servidores exporem tools prontas a aplicações com modelos.
- **MCP connector**: Recurso da Messages API que conecta servidores MCP remotos sem você escrever um cliente.
- **mcp_toolset**: Objeto no array tools que configura quais tools de um servidor MCP ficam ativas.
- **Message Batches API**: Envio assíncrono de muitas requisições de uma vez, mais barato, com resultado em até 24 h.
- **message_stop**: Evento final do stream; só ele indica que a mensagem está completa.
- **model_context_window_exceeded**: stop_reason de quando a geração bate no teto da context window; trate como resposta truncada.
- **output constraint**: Regra explícita sobre a forma da resposta: formato, campos, tamanho e onde parar.
- **over-tooling**: Registrar tools demais; a qualidade da seleção cai conforme a lista cresce.
- **PHI**: Protected Health Information: dado de saúde que identifica uma pessoa.
- **prefilling**: Começar você mesmo a resposta do assistant para forçar o início do texto. Modelos atuais rejeitam.
- **prompt caching**: Reaproveitar o processamento de um prefixo idêntico do prompt, pagando uma fração nas leituras.
- **pruning**: Cortar da conversa o que não serve mais, como tool results antigos.
- **RAG**: Buscar trechos relevantes numa base e colocá-los no prompt para o modelo responder com eles.
- **rate limit**: Limite de requisições ou tokens por período imposto pela API.
- **redacted_thinking**: Bloco de raciocínio criptografado e ilegível; também precisa voltar intacto.
- **refusal**: stop_reason de quando o modelo se recusa a responder por segurança.
- **sandbox**: Ambiente isolado onde as tools do agent executam.
- **schema**: Definição estruturada do que é aceito: no caso de tools, nome, description e parâmetros.
- **settingSources**: Opção do Agent SDK que define quais configurações de disco (user, project, local) são carregadas.
- **signature**: Cópia criptografada do raciocínio que a API usa para confirmar que o bloco não foi alterado.
- **Skill**: Conjunto reutilizável de instruções que Claude carrega só quando a tarefa casa com a descrição.
- **SKILL.md**: Arquivo de um Skill: frontmatter com name e description, seguido das instruções.
- **stateless**: Sem memória entre sessões; cada execução começa do zero.
- **stdio**: Transporte de MCP local: o servidor roda como subprocesso e fala por entrada e saída padrão.
- **stop_reason**: Campo que diz por que o modelo parou: end_turn, tool_use, max_tokens, refusal e outros.
- **Streamable HTTP**: Transporte de MCP remoto via HTTP.
- **streaming**: Receber a resposta em pedaços, conforme o modelo gera, em vez de esperar tudo pronto.
- **strict tool use**: Com strict: true, os argumentos que Claude passa à tool sempre obedecem ao input_schema.
- **structured outputs**: Recurso da API que obriga a resposta ou os argumentos de tool a seguirem um JSON schema.
- **subagent**: Instância separada com context próprio que recebe uma subtarefa e devolve um resumo.
- **system prompt**: Instrução fixa que define papel, regras e formato para toda a conversa, separada das mensagens do usuário.
- **thinking**: Raciocínio que o modelo escreve antes da resposta final; é cobrado como output.
- **thinking block**: Bloco de conteúdo com o raciocínio do modelo e uma signature; volta à API sem alteração.
- **token**: Unidade em que o modelo mede texto; base do preço e do orçamento de context.
- **token counting**: Endpoint count_tokens: mede o tamanho de uma requisição sem rodar o modelo.
- **tool definitions**: Nome, description e input_schema de cada tool enviados na requisição; ocupam context.
- **tool use**: Claude pede que seu código execute uma função e usa o resultado para continuar.
- **tool_choice**: Parâmetro que controla se Claude pode, deve ou não deve chamar tools.
- **tool_result**: Bloco em que seu código devolve o resultado da tool, com o mesmo ID do pedido.
- **tool_use**: Bloco em que Claude pede uma tool: nome, ID único e argumentos.
- **tool_use_id**: ID que liga cada tool_result à tool_use que o originou.
- **visual token**: Unidade de custo de imagem: um bloco de 28×28 pixels.
- **workflow**: Sequência de passos definida em código; o modelo executa cada passo, mas não decide o caminho.
- **XML tags**: Marcadores como `<ticket>…</ticket>` que separam dados de instruções dentro do prompt.
- **ZDR**: Zero Data Retention: acordo em que prompts e respostas não ficam armazenados após a resposta.

---

## Fontes consultadas

Todas acessadas em 27/11/2026.

- [Models overview](https://platform.claude.com/docs/en/models/overview)
- [Choosing a model](https://platform.claude.com/docs/en/about-claude/models/choosing-a-model)
- [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- [Thinking](https://platform.claude.com/docs/en/build-with-claude/thinking)
- [Extended thinking (budget_tokens)](https://platform.claude.com/docs/en/build-with-claude/extended-thinking)
- [Stop reasons and fallback](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)
- [Parallel tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use)
- [MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector)
- [Context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows)
- [Compaction overview](https://platform.claude.com/docs/en/build-with-claude/compaction)
- [Compaction at a token threshold](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold)
- [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)
- [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [Claude Managed Agents overview](https://platform.claude.com/docs/en/managed-agents/overview)
- [Agent SDK: Claude Code features (settingSources)](https://code.claude.com/docs/en/agent-sdk/claude-code-features)
- [Claude Code: subagents](https://code.claude.com/docs/en/sub-agents)
- [Agent Skills in the API](https://platform.claude.com/docs/en/build-with-claude/skills-guide)
- [Vision](https://platform.claude.com/docs/en/build-with-claude/vision)
- [Files API](https://platform.claude.com/docs/build-with-claude/files)
- [PDF support](https://platform.claude.com/docs/en/build-with-claude/pdf-support)
- [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [Data residency](https://platform.claude.com/docs/en/manage-claude/data-residency)
- [API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)
- [Business Associate Agreements (BAA)](https://privacy.claude.com/en/articles/8114513)

---

*Material de estudo pessoal. Em caso de conflito, a documentação oficial prevalece.*
