# CCDV-F: Revisão rápida dos 5 módulos

Fonte: https://claude.ai/artifact/HJvLVLm1BkCkm9hyyETkxg

Claude Certified Developer – Foundations. Versão condensada dos cinco guias de estudo, para memorizar antes dos simulados. O conteúdo vem dos guias, conferidos com a documentação entre 26/11 e 07/12/2026.

| Dado | Valor |
| --- | --- |
| Questões | 53 |
| Tempo de prova | 120 min |
| Nota de corte (100 a 1.000) | 720 |
| Applications and Integration | 33,1% |
| Model Selection and Optimization | 16,8% |
| Agents and Workflows | 14,7% |

---

## M1 · Foundations (modelo e plataforma)

> **Ideia central:** Tudo é token, a context window é um orçamento fixo, a saída é sorteada, e quem decide qualquer troca é o eval.

### Pontos-chave

- **Token** é a unidade de custo e de limite. Não é palavra nem caractere, e a proporção muda a cada tokenizer. Conte com `count_tokens` (grátis, estimativa).
- **Context window** inclui a entrada e a saída. Entrada maior que a janela: erro 400 antes de gerar. Entrada cabe e a geração bate no teto: resposta truncada com `stop_reason: model_context_window_exceeded`.
- **Sampling** causa non-determinism. Teste propriedades (campo existe, JSON faz parse). Para significado, use eval com model-graded judge.
- **Quatro tiers:** Haiku (rápido e barato), Sonnet (equilíbrio), Opus (trabalho exigente), Fable (o mais capaz).
- **Modelo e raciocínio são alavancas separadas.** Raciocínio é adaptive thinking regulado por effort. `budget_tokens` é legado e dá 400 nos modelos novos.
- **Exemplos no prompt:** zero-shot, one-shot, multi-shot (igual a few-shot). Não treinam o modelo e custam tokens em toda chamada.
- **SDK e REST são a mesma API.** Streaming reduz a espera percebida, não o custo nem o tempo de geração.
- **Volume:** client async quando há alguém esperando; Message Batches API quando é offline e o custo pesa.

### Para decorar

| Item | Valor |
| --- | --- |
| Janela e saída dos modelos atuais | 1M tokens / 128K tokens |
| Preço por MTok (entrada / saída) | Fable 5.2 $8/$40 · Opus 5.5 $4/$20 · Sonnet 5.5 $2/$10 · Haiku 5.5 $0.10/$0.50 |
| Níveis de effort | `low` `medium` `high` `xhigh` `max` |
| Thinking | Cobrado como saída, conta em `max_tokens`, texto omitido por padrão (`display: "summarized"` para ver) |
| Message Batches API | 50% do preço, até 24 h, 100.000 requests ou 256 MB, resultados por 29 dias, sem ordem: use `custom_id` |
| Async | Python: `AsyncAnthropic`. TypeScript: o client padrão já devolve Promise |

### Pegadinhas

- `max_tokens` é o limite que você definiu. `model_context_window_exceeded` é a janela que acabou. São coisas diferentes.
- Temperature 0 não garante saída idêntica, e os modelos novos rejeitam valor não padrão de `temperature`, `top_p` e `top_k`.
- Effort não é teto de gasto. O corte rígido é `max_tokens`.
- Async não é batch. "Muitas requisições" sozinho não leva a batch: pergunte se alguém está esperando.

> **Duas versões:** o módulo manda começar pelo Sonnet; a doc hoje recomenda começar pelo Opus 5.5. O módulo fala em 1 ou 2 exemplos; a doc, em 3 a 5. Nas duas, o eval decide.

---

## M2 · Production-Grade Prompting (agents & tool use)

> **Ideia central:** Prompt que falha se conserta por diagnóstico, quem executa a tool é o seu código, e stream encerrado não significa mensagem completa.

### Diagnóstico: sintoma e peça que falta

| Sintoma | Peça que falta |
| --- | --- |
| Forma errada (prosa no lugar de JSON) | Output constraint |
| Escopo ou tom desviando | System prompt |
| Tarefa certa, estrutura inventada | Few-shot |
| Instrução misturada com dados | XML tags |
| O parser não pode falhar | Structured outputs |

### Pontos-chave

- **Structured outputs** tem dois recursos: JSON outputs (`output_config.format`) controla o que Claude diz; strict tool use (`strict: true`) controla como ele chama a tool. Refusal e `max_tokens` escapam do schema, então sempre confira `stop_reason`.
- **Tool use:** Claude emite `tool_use`, seu código executa e devolve `tool_result` com o mesmo `tool_use_id` no turno user seguinte. Chamadas paralelas voltam todas em uma única mensagem user.
- **Description da tool:** o que faz, quando usar, quando não usar (exclusion condition) e o que retorna. Tools demais (over-tooling) pioram a seleção.
- **Thinking blocks** voltam para a API inteiros e sem edição, inclusive `redacted_thinking`.
- **Streaming:** só faça parse do input da tool depois de `content_block_stop`, e só grave o turno no histórico depois de `message_stop`. Se o stream cair, descarte o turno parcial e refaça.
- **Context cheia:** pruning (cortar o inútil), compaction (resumir e continuar), sessão nova (tarefa diferente), subagent (subtarefa isolada que devolve um resumo).
- **RAG** falha em três pontos: chunking, match por embedding e montagem no prompt.
- **Progressão:** chamada única, depois workflow (passos enumeráveis em código), depois agent (você define objetivo e tools, não o caminho).
- **Três formas de montar um agent:** loop na Messages API (tudo é seu), Agent SDK (o SDK roda o loop no seu processo), Managed Agents (a Anthropic roda; beta; fora de ZDR e de BAA HIPAA).
- **HITL** em três pontos: antes de tool destrutiva, depois do planejamento, diante de saída inesperada. O loop precisa de exit condition explícita.
- **Memória:** in-context, external storage, resumo ou stateless. Skill carrega sob demanda pela description; CLAUDE.md carrega em toda sessão.

### Para decorar

| Item | Valor |
| --- | --- |
| Eventos de streaming, em ordem | `message_start` → `content_block_start` → `content_block_delta` → `content_block_stop` → `message_delta` → `message_stop` |
| Tokens de imagem | ⌈w/28⌉ × ⌈h/28⌉ · 1000×1000 = 1.296 |
| Enviar arquivo | base64 (uso único), URL (pública e estável), Files API com `file_id` (reuso). PDF usa bloco `document` |
| Prompt caching | `cache_control`, até 4 breakpoints, prefixo idêntico |
| MCP | stdio é local, Streamable HTTP é remoto. O MCP connector só alcança servers remotos |
| Erro de tool | `is_error: true` no `tool_result` |

### Pegadinhas

- "Reescrever com mais clareza" quase nunca é a resposta. Depois de três re-prompts sem resultado, pare e diagnostique.
- Filtrar thinking blocks para economizar context quebra a próxima chamada. Pressão de context se resolve com compaction.
- Erro de `tool_use` malformado num retry costuma vir de um stream interrompido que foi gravado no histórico. O schema é o suspeito errado.
- Loop na API síncrona, mesmo fatiado, não é batch.
- O módulo diz que subagent não herda Skills nem histórico, mas herda as permissões.
- Agent SDK não é o Anthropic SDK: o primeiro roda um agent loop, o segundo é um wrapper da API.

---

## M3 · Claude Code, MCP & Integration

> **Ideia central:** Instrução é convenção, hook e deny rule são garantia. O que funciona na sua máquina precisa funcionar, com segurança, na dos outros.

### Permission modes

| Mode | Faz sem perguntar | Quando usar |
| --- | --- | --- |
| `default` | Só leitura | Código novo ou sensível |
| `acceptEdits` | Edições e `mkdir touch rm rmdir mv cp sed` no working directory | Trabalho local confiável |
| `plan` | Leitura e pesquisa; nenhuma edição até aprovar o plano | Código desconhecido ou de alto risco |
| `auto` | Tudo que o classifier aprovar | Menos prompts com rede de proteção |
| `dontAsk` | Só o que está em allow rule; o resto é negado | CI, scripts |
| `bypassPermissions` | Tudo; deny rule ainda vale | Só container descartável |

### Pontos-chave

- **Loop do Claude Code:** explore, plan, code.
- **Contexto durável, quatro mecanismos:** CLAUDE.md (sempre carregado, curto), rules file (vale pelos `paths` do frontmatter), hook (determinístico), subagent (contexto isolado).
- **Hooks:** só `PreToolUse` impede a ação, com exit code 2. `PostToolUse` roda depois e serve para formatter, testes e audit log.
- **Subagents:** os built-in `Explore` e Plan pulam o CLAUDE.md. Para o subagent customizado começar com uma skill, liste-a no campo `skills`.
- **Skill** é uma pasta com SKILL.md; a description é o critério de match. **Plugin** é o pacote versionado que junta skills, hooks, subagents e MCP servers.
- **Portabilidade:** nada de path absoluto. Use `${CLAUDE_PLUGIN_ROOT}` e `${CLAUDE_PROJECT_DIR}`. Instalar com sucesso não prova que roda.
- **MCP server** expõe tools (ações), resources (dado somente leitura) e prompts (instrução pronta). Transport e scope são decisões separadas.
- **Segredo** nunca vai no `.mcp.json`: use `${VAR}`. Se vazou, a resposta inclui rotation, porque o histórico do git guarda a chave.
- **Enterprise:** OAuth quando a identidade é do usuário, API key em environment variable para service account, audit log por hook, managed settings para travar a config, redirect URI registrada por ambiente.

### Para decorar

| Item | Valor |
| --- | --- |
| Precedência de settings | managed → CLI → local → project → user |
| Regras de permissão | deny → ask → allow |
| Arquivos de settings | `~/.claude/settings.json` (user) · `.claude/settings.json` (project) · `.claude/settings.local.json` (local) |
| MCP scope | local (padrão, só você neste projeto) · project (`.mcp.json`, todo clone) · user (você em todo projeto) · managed |
| MCP transport | stdio (processo local) · HTTP (remoto ou compartilhado) · SSE (antigo) |
| Nome de tool MCP | `mcp__server__tool` |
| Prompt caching | Ordem tools → system → messages · TTL de 5 min renovado a cada leitura, 1 h opcional · mínimo de 1.024 tokens "na maioria" (módulo) |
| Pastas | `.claude/rules/` · `.claude/agents/` · `.claude/skills/<name>/SKILL.md` |

### Pegadinhas

- `acceptEdits` aprova `rm` dentro do working directory. Quem pergunta é o `default`.
- `dontAsk` não é "menos atrito": ele nega tudo que não foi pré-aprovado.
- O código que bloqueia é 2, não 1. `PostToolUse` não bloqueia nada.
- O escopo de uma rules file vem do `paths`, não da subpasta.
- Server compartilhado pelo time: HTTP com project scope.
- Erro de redirect URI em produção é configuração por host, não bug de código.

> **Duas versões:** o módulo trata auto mode como research preview e diz que o plan mode bloqueia todo shell command; a doc hoje libera auto mode em todos os planos e deixa o plan mode rodar comandos de leitura. O mínimo de cache hoje varia por modelo (512 nos atuais).

---

## M4 · Produção, Evals e Segurança

> **Ideia central:** Defina "pronto" antes de construir, classifique toda falha como retriable ou terminal, e trate conteúdo buscado como dado, nunca como instrução.

### Erros HTTP

| Classe | Códigos | O que fazer |
| --- | --- | --- |
| Terminal | 400 · 401 · 403 · 404 | Falhar rápido e corrigir o request |
| Retriable | 429 · 500 · 502 · 503 · 504 · 529 | Exponential backoff com jitter, respeitar retry-after, limitar tentativas |
| Refusal | HTTP 200, `stop_reason: "refusal"` | Checar `stop_reason`, registrar, não tratar como saída válida |

### Pontos-chave

- **Design document, quatro decisões:** critérios de sucesso, tratamento de falhas, orçamento de custo e latency, fronteira de confiança.
- **Grader segue o formato da saída:** exact match (um valor certo), code-graded check (estruturada), LLM-as-judge (aberta, com rubric, raciocínio antes da nota e calibration com rótulos humanos).
- **Loop do eval:** rodar, ler onde falhou, mudar uma coisa, rodar de novo. Cobertura vale mais que perfeição.
- **Quatro níveis de teste:** unit test, functional test, integration test, end-to-end. A falha silenciosa mora na passagem entre componentes. O trace mostra em qual passo quebrou.
- **Erro de tool** volta para o Claude com `is_error: true`, nunca vazio.
- **O SDK já faz retry.** Dois loops em volta da mesma chamada multiplicam as tentativas.
- **Custo:** instrumente tokens, latency e taxa de erro em toda chamada. Alavancas: modelo, contexto, número de chamadas, streaming, prompt caching, Batches API.
- **Orchestrator-worker** custa cerca de 15x os tokens de um chat e só compensa em trabalho paralelo e independente.
- **Reliability floor** vem antes de otimizar custo.
- **Prompt injection** chega pelo conteúdo (página, documento, resultado de tool), não pelo usuário. A defesa está na ação: least privilege, hooks que bloqueiam e registram, sandbox.
- **Cliente regulado pergunta:** onde o dado é processado (data residency), como o acesso é registrado (audit logging), quem trava a config (managed settings), e ZDR por modelo e plataforma.

### Para decorar

| Item | Valor |
| --- | --- |
| 429 vs 529 | 429 é o seu rate limit. 529 é sobrecarga da Anthropic |
| Preço do prompt caching | Escrita 1.25x (5 min) ou 2x (1 h) · leitura 0.1x |
| Batches API | 50% de desconto; não é elegível para ZDR |
| Multi-agent | Cerca de 15x um chat (agente único: cerca de 4x) |
| Retries do SDK | 2 por padrão (3 tentativas); `max_retries=0` desliga |
| Data residency | `inference_geo`: `"global"` \| `"us"` |
| Camadas de defesa | treino e classificadores → conteúdo como dado → least privilege → hooks → sandbox |

### Pegadinhas

- Validação confere o formato. Eval confere se o valor é o certo.
- Retry imediato piora o 429. `time.sleep(0)` com `except Exception` é sempre o defeito.
- Judge sem calibration é um chute com cara de número.
- Jailbreak ataca as restrições do modelo. Prompt injection sequestra as instruções da sua aplicação.
- Usuário interno confiável não elimina prompt injection. Regra só no prompt não é controle de segurança.
- Um defeito "por camada" pode ser algo ausente do código, como a falta de eval.

> **Duas versões:** para refusal, o módulo diz fail fast sem retry; a doc hoje aceita repetir em outro modelo (fallback). O sandbox, pela doc, vem desligado e cobre só comandos de shell.

---

## M5 · Accelerators & IP Contribution

> **Ideia central:** Empacote para reuso, deixe a nuvem e o compliance do cliente escolherem a plataforma, fixe a versão do modelo e trate todo seam como trust boundary.

### Plataformas de deploy

| Plataforma | Quem opera | Escolha quando |
| --- | --- | --- |
| Claude API | Anthropic | Sem restrição de nuvem; quer os recursos novos primeiro |
| Claude Platform on AWS | Anthropic | Cliente AWS que quer a plataforma completa com IAM e fatura AWS |
| Amazon Bedrock | AWS | Compliance dentro do boundary da AWS; residência na UE |
| Vertex AI | Google | Cliente Google Cloud com compliance lá |
| Microsoft Foundry | Anthropic | Cliente Azure; hospedagem varia por modelo |

### Pontos-chave

- **Accelerator** tem três sinais: parâmetros no lugar de valores hardcoded, suposições documentadas e eval suite junto. Para cliente regulado, some o audit log.
- **Contribuir:** Cookbook recebe um padrão focado; tool ou fix vai para o repositório próprio. O maintainer quer código que faz uma coisa, exemplo executável, teste e suposições.
- **Checagem de direitos e licença vem antes da revisão técnica.** Sem liberação, não contribua: escale para o dono.
- **Functional requirement** é comportamento verificável. **Infrastructure requirement** é latency, escala, data residency e identidade.
- **Versionamento, três passos juntos:** pinned model ID, versão anterior retida para rollback, e gate no eval contra o baseline antes de promover.
- **Comparar plataformas:** latency medida da região do cliente; compliance é passa ou não passa; custo muda por egress e taxas, não pelo preço por token.
- **Seam:** o que um componente buscou chega ao próximo como dado. Cada componente roda com least privilege. Se o seam não pode ser protegido, escale para um humano.

### Para decorar

| Item | Valor |
| --- | --- |
| Ciclo de vida, 7 fases | Requirements → Design → Build → Test → Deploy → Operate → Iterate |
| Onde cai cada decisão | "Dado na UE" = Requirements · escolher plataforma = Design · pin e gate no eval = Deploy · instrumentar custo = Operate |
| Alias e snapshot | `claude-haiku-4-5` (alias, move) · `claude-haiku-4-5-20251001` (fixo) |
| Regra do 4.6 | De 4.6 em diante o ID sem data já é o snapshot (`claude-opus-4-8` não é alias) |
| Bedrock | "in" = Messages API · "on (legacy)" = InvokeModel e Converse · ID com prefixo `anthropic.` |
| Residência na UE | `inference_geo` só aceita global e us, então UE exige Bedrock ou Vertex AI |
| Tarefa cumulativa | 3 defeitos: `repo_path` hardcoded · alias `"opus"` sem rollback · `next_call(input=fetched)` |

### Pegadinhas

- Hotfix no parser não resolve a causa raiz quando o modelo mudou sozinho. A resposta junta pin, versão anterior e gate no eval.
- Só o pin, sem rollback, é resposta incompleta. O `assert` do eval é a verificação, não um quarto defeito.
- "Rápido e preciso" não é requisito, porque não dá para verificar.
- Familiaridade do time não decide plataforma. O compliance do cliente decide.
- Claude Platform on AWS é operado pela Anthropic, fora do boundary da AWS.
- A aplicação é tão contida quanto o seu seam mais privilegiado. One-off que ninguém vai reusar não precisa ser empacotado.

---

## Gatilhos de prova

Se o cenário diz isto, a resposta é esta.

| Cenário | Resposta |
| --- | --- |
| Milhares de itens, sem urgência, custo em primeiro lugar | Message Batches API |
| Muitas chamadas com usuário esperando | Client async, com streaming |
| Formato continua errado apesar das instruções | Adicionar exemplos (few-shot) |
| Teste falha às vezes comparando texto exato | Testar propriedades; eval para significado |
| Trocar ou baratear o modelo | Só com eval mostrando o resultado |
| Regra do CLAUDE.md foi ignorada | Hook `PreToolUse` ou deny rule |
| Chave commitada no repositório | Referência `${VAR}` e rotation |
| Erro 429 em rajada | Backoff com jitter e retry-after |
| Saída mudou sem nenhum deploy | Era alias: pin, rollback e gate no eval |
| Página buscada trazia instrução escondida | Conteúdo como dado, least privilege, hook |
| Ação irreversível (write, delete, send) | HITL |
| Passos sempre iguais e enumeráveis | Workflow, não agent |
| Context enchendo no meio da tarefa | Compaction |
| Exploração longa com resposta curta | Subagent |
| Unit tests verdes, end-to-end vermelho | Falta o integration test |
| Banco da UE, tudo na AWS | Amazon Bedrock com região da UE |
| PHI ou exigência de ZDR | Managed Agents e Batches saem da lista |
| Prompt de sistema longo repetido em toda chamada | Prompt caching |

---

## Cartões de memorização

Leia o termo, diga a definição em voz alta e só então confira a resposta.

### M1 · Foundations

| Frente | Verso |
| --- | --- |
| token | Unidade em que o modelo mede texto; base do preço e dos limites. |
| tokenizer | Componente que quebra o texto em tokens; muda entre gerações de modelo. |
| context window | Total de tokens que o modelo considera em uma requisição, entrada e saída somadas. |
| max_tokens | Limite rígido de saída que você define; o thinking conta dentro dele. |
| stop_reason | Campo que diz por que o modelo parou: end_turn, tool_use, max_tokens, refusal e outros. |
| sampling | O modelo sorteia o próximo token a partir de uma distribuição de probabilidade. |
| non-determinism | Entrada idêntica não garante saída idêntica. |
| eval | Conjunto fixo de casos, com regra de aprovação e nota, que mede se a feature está correta. |
| model-graded judge | Outro modelo que dá nota à resposta segundo um critério; julga significado. |
| adaptive thinking | Modo atual de raciocínio: o próprio modelo decide quando e quanto pensar. |
| effort | Sinal de quanto empenho você pede (low a max); não é quantidade fixa nem teto. |
| budget_tokens | Controle antigo de orçamento fixo de thinking; deprecated, dá 400 nos modelos novos. |
| zero-shot | Só a instrução, sem nenhum exemplo. |
| one-shot | Um exemplo de entrada com a saída desejada. |
| multi-shot | Vários exemplos no prompt; é o mesmo que few-shot. |
| streaming | A resposta chega em partes enquanto é gerada, por server-sent events. |
| Message Batches API | Envio offline de muitas requisições, 50% mais barato, resultado em até 24 h. |
| custom_id | Identificador seu que liga cada resultado de batch ao pedido original. |

### M2 · Production-Grade Prompting

| Frente | Verso |
| --- | --- |
| output constraint | Regra explícita sobre a forma da resposta: formato, campos e onde parar. |
| system prompt | Instrução fixa que define papel e regras para toda a conversa. |
| few-shot | Dar exemplos de entrada e saída para o modelo copiar o padrão. |
| XML tags | Marcadores que separam dados de instruções dentro do prompt. |
| structured outputs | Recurso da API que obriga a saída a seguir um JSON schema. |
| strict tool use | Com strict: true, os argumentos da tool sempre obedecem ao input_schema. |
| constrained decoding | A API só deixa gerar tokens que mantêm a saída válida no schema. |
| prefilling | Começar você mesmo a resposta do assistant; não combina com JSON outputs. |
| thinking block | Bloco com o raciocínio e uma signature; volta à API sem alteração. |
| tool use | Claude pede que seu código execute uma função e usa o resultado para continuar. |
| tool_use_id | ID que liga cada tool_result à tool_use que o originou. |
| tool_result | Bloco em que seu código devolve o resultado da tool, no turno user seguinte. |
| exclusion condition | Frase na description dizendo quando NÃO usar a tool. |
| over-tooling | Registrar tools demais; a seleção piora conforme a lista cresce. |
| MCP | Model Context Protocol: padrão para servers exporem tools e dados a aplicações com modelos. |
| MCP connector | Recurso da Messages API que conecta servers MCP remotos direto no request. |
| content_block_stop | Evento que fecha um bloco; só depois dele o input da tool pode ser parseado. |
| message_stop | Evento final do stream; só ele indica que a mensagem está completa. |
| pruning | Cortar da conversa o que não serve mais, como tool results antigos. |
| compaction | Trocar turnos antigos por um resumo para liberar context sem recomeçar. |
| subagent | Instância com context próprio que recebe uma subtarefa e devolve um resumo. |
| prompt caching | Reaproveitar o processamento de um prefixo idêntico do prompt, pagando uma fração na leitura. |
| breakpoint | Ponto marcado com cache_control; tudo antes dele forma o prefixo em cache. |
| RAG | Buscar trechos relevantes numa base e colocá-los no prompt para o modelo responder com eles. |
| chunking | Dividir documentos em pedaços recuperáveis para a busca. |
| embedding | Vetor numérico que representa o significado de um texto, usado em busca por semelhança. |
| workflow | Sequência de passos definida em código; o modelo executa, mas não escolhe o caminho. |
| agent | Sistema em que o modelo decide, em loop, quais tools chamar para atingir um objetivo. |
| Agent SDK | Biblioteca que roda um agent loop dentro do seu processo. |
| Managed Agents | Serviço beta em que a Anthropic roda o loop e a sandbox; fora de ZDR e BAA HIPAA. |
| HITL | Human-in-the-loop: pausa para aprovação humana antes de ação de consequência. |
| exit condition | Critério explícito de parada do loop, que não depende de o modelo decidir encerrar. |
| Skill | Instruções reutilizáveis que o modelo carrega só quando a tarefa casa com a description. |
| Files API | Upload único de um arquivo, depois referenciado por file_id. |
| visual token | Unidade de custo de imagem: um bloco de 28×28 pixels. |

### M3 · Claude Code, MCP & Integration

| Frente | Verso |
| --- | --- |
| permission mode | Configuração que define com que frequência o Claude Code para e pede confirmação. |
| acceptEdits | Mode que aprova sozinho edições e comandos simples de filesystem no working directory. |
| plan mode | Mode em que o Claude só pesquisa e propõe; nenhuma edição até você aprovar. |
| dontAsk | Mode que nunca pergunta: o que não foi pré-aprovado é negado. Para CI. |
| bypassPermissions | Mode que pula os prompts de permissão; só para ambiente isolado e descartável. |
| classifier | Modelo separado que revisa cada ação no auto mode e barra as perigosas. |
| deny rule | Regra que proíbe uma tool, comando ou path; vence qualquer allow rule, em todo mode. |
| allow rule | Regra que libera uma tool ou comando específico sem pedir confirmação. |
| managed settings | Configuração distribuída pelo admin para a organização; ninguém sobrescreve. |
| CLAUDE.md | Arquivo de instruções do projeto que o Claude Code carrega em toda sessão. |
| rules file | Arquivo em .claude/rules/ cujas instruções podem valer só para certos paths. |
| frontmatter | Bloco YAML no topo de um arquivo Markdown, com name, description, paths. |
| hook | Script seu que o Claude Code executa num ponto fixo do ciclo, independente do modelo. |
| PreToolUse | Evento de hook que roda antes do tool call; o único que consegue impedir a ação. |
| PostToolUse | Evento de hook que roda depois do tool call; serve para formatter e audit log. |
| exit code 2 | Código de saída com que um hook sinaliza bloqueio. |
| SKILL.md | Arquivo principal de uma skill: frontmatter com name e description, e os passos. |
| plugin | Pacote versionado que junta skills, hooks, subagents e MCP servers. |
| marketplace | Catálogo de plugins de onde o Claude Code instala. |
| namespace | Prefixo com o nome do plugin na frente de cada comando. |
| MCP server | Processo que expõe tools, resources e prompts para qualquer MCP client. |
| resource | No MCP, dado somente leitura que o client busca por endereço. |
| transport | Como o client fala com o MCP server: stdio (local) ou HTTP (remoto). |
| stdio | Transport de MCP local: o server roda como processo na mesma máquina. |
| scope | Quem carrega a config do MCP server: local, project, user ou managed. |
| .mcp.json | Arquivo na raiz do repo com os MCP servers de project scope; nunca guarda segredo. |
| OAuth | Autenticação em que o usuário faz login e o provedor emite um token. |
| rotation | Trocar um segredo por um novo; obrigatório depois de qualquer vazamento. |
| redirect URI | Endereço de retorno do OAuth, registrado por host e por ambiente. |

### M4 · Produção, Evals e Segurança

| Frente | Verso |
| --- | --- |
| design document | Uma página com quatro decisões: sucesso, falhas, orçamento e fronteira de confiança. |
| grader | O que dá nota a cada caso do eval; segue o formato da saída. |
| exact match | Grader para saída com um único valor correto. |
| code-graded check | Grader por código para saída estruturada: JSON válido, campo, faixa. |
| LLM-as-judge | Segundo modelo que dá nota a uma saída aberta seguindo uma rubric. |
| rubric | Critérios escritos que o judge usa para dar nota. |
| calibration | Comparar o judge com rótulos humanos nos mesmos casos e ajustar a rubric. |
| functional test | Testa uma chamada ao Claude devolvendo o formato esperado. |
| integration test | Testa a passagem entre dois componentes; pega a falha silenciosa. |
| trace | Registro de cada passo de uma execução; mostra onde quebrou. |
| retriable | Falha em que repetir o mesmo request depois de esperar pode funcionar. |
| terminal | Falha em que repetir não adianta; falhe rápido e corrija. |
| exponential backoff | Esperar cada vez mais entre as tentativas, com teto. |
| jitter | Aleatoriedade somada à espera para os clientes não repetirem todos juntos. |
| retry-after | Header com o tempo de espera oficial; vale mais que o seu backoff. |
| refusal | O modelo recusou; chega com HTTP 200 e stop_reason "refusal". |
| is_error | Campo do tool_result que avisa o Claude de que a tool falhou. |
| orchestrator-worker | Um lead agent divide a tarefa e delega a subagents em paralelo; cerca de 15x tokens. |
| reliability floor | Piso de confiabilidade fixado antes de otimizar custo. |
| prompt injection | Instrução escondida em conteúdo que o agente lê e acaba tratando como ordem. |
| jailbreak | Tentativa de fazer o modelo ignorar as próprias restrições de segurança. |
| least privilege | Dar a cada componente só o acesso que a tarefa exige. |
| blast radius | O tamanho do estrago possível se algo der errado. |
| sandbox | Isolamento no nível do sistema operacional; segura quando falta hook ou regra. |
| ZDR | Zero Data Retention: os dados não ficam guardados depois da resposta. |
| data residency | Regra de que o dado só pode ser processado em certa região. |
| audit log | Registro do que o sistema fez, com qual identidade e em quais dados. |

### M5 · Accelerators & IP Contribution

| Frente | Verso |
| --- | --- |
| accelerator | Solução que já funciona, empacotada para o próximo projeto só configurar. |
| agent template | Agente pronto em que os valores do cliente são configuração, não código. |
| eval suite | Dataset com nota e rubric que viaja com o asset e serve de gate de deploy. |
| Cookbook | Repositório da Anthropic com exemplos focados e executáveis. |
| functional requirement | Frase verificável sobre o que o sistema precisa fazer. |
| infrastructure requirement | Restrição não funcional: latency, escala, data residency, identidade. |
| alias | Apelido de modelo que pode passar a apontar para outro snapshot. |
| snapshot | Versão congelada do modelo; os pesos por trás do ID não mudam. |
| pinned model ID | ID completo de um snapshot; só uma decisão sua troca a versão. |
| rollback | Voltar para a versão anterior quando a nova dá problema. |
| canary | Mandar só uma fração do tráfego para a versão nova antes de liberar. |
| baseline | Nota de referência da versão atual; a nova precisa igualar ou superar. |
| gate | Ponto de decisão que precisa ser aprovado para passar à fase seguinte. |
| seam | A emenda entre dois componentes; todo seam é um trust boundary. |
| trust boundary | Ponto em que dado ou instrução passa de um ambiente a outro; os controles ficam ali. |
| inference profile | Prefixo do ID no Bedrock (global, us, eu) que define por onde o pedido roteia. |
| inference_geo | Parâmetro que escolhe onde a inferência roda: global ou us. |
| egress | Custo de transferir dados para fora de uma nuvem ou região. |
