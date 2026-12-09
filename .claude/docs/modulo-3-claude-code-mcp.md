# Módulo 3 · Claude Code, MCP e Integration

Fonte: https://claude.ai/artifact/2eF8qLgb3Er5K6st4VhykK

*Claude Certified Developer – Foundations · guia de estudo*

> Como fazer o que funciona na sua máquina continuar funcionando, com segurança, na máquina dos outros e em produção.

Documentação consultada em 29/11/2026. Itens que não consegui confirmar estão marcados como "não verificado".

> [!WARNING]
> **Aviso: o texto colado veio incompleto em 3 pontos.**
> - Na parte de skills, só a aba "Claude Code" veio com conteúdo. As abas Messages API, Agent SDK e Claude Managed Agents vieram vazias. Preenchi essa parte com a doc oficial.
> - O objetivo 2 e o takeaway 2 falam de revisão de código gerado por IA, mas a seção que ensina isso não está no texto. Cobri só o que o takeaway diz.
> - A resposta modelo da tarefa cumulativa não veio ("Reveal model answer"). A resposta que está aqui é minha.

## Resumo: o que eu preciso saber

1. O Claude Code roda o mesmo agent loop da API, só que no seu terminal e atrás de uma camada de permissão. O permission mode define o padrão da sessão. A deny rule e o hook são as partes que valem sempre, sem depender da boa vontade do modelo.
2. Contexto durável tem quatro mecanismos e cada um resolve um problema: CLAUDE.md (sempre carregado, tem que ser curto), rules files (só para certos paths), hook (determinístico) e subagent (contexto isolado).
3. Para compartilhar um fluxo: skill é o procedimento que carrega sob demanda, plugin é o pacote versionado que o time instala com um comando. Path absoluto e environment variable não documentada quebram na máquina dos outros.
4. Um MCP server expõe tools, resources e prompts. Duas decisões: transport (stdio para local, HTTP para remoto) e scope (local, project, user ou managed). Segredo nunca vai escrito no .mcp.json.
5. Em ambiente regulado: OAuth quando a identidade é do usuário, API key em environment variable quando é service account, audit log por hook, configuração travada por managed settings, e redirect URI registrada para cada ambiente.

## Explicação por tópico

### 1. O loop explore → plan → code e os permission modes

O Claude Code não sai escrevendo. Primeiro lê e entende o código (explore), depois propõe as mudanças (plan), e só então edita e executa (code). O permission mode decide quantas vezes ele para e pede confirmação nesse caminho.

**Analogia:** pense num estagiário com crachá. O crachá (permission mode) diz em quais portas ele entra sozinho. A lista de portas trancadas (deny rule) vale para qualquer crachá.

| Mode | Faz sem perguntar | Ainda pergunta ou bloqueia | Quando usar |
| --- | --- | --- | --- |
| `default` | Leitura | Edição de arquivo, shell command, rede | Projeto novo ou código sensível |
| `acceptEdits` | Leitura, edição, e `mkdir touch rm rmdir mv cp sed` dentro do working directory | Qualquer outro shell command, paths de fora, protected paths | Trabalho local confiável |
| `plan` | Leitura e pesquisa | Edição, até você aprovar o plano | Código desconhecido ou de alto risco |
| `auto` | Tudo, depois que um classifier revisa a ação | O que o classifier barrar (deploy em produção, delete em massa, vazamento de credencial, force-push) | Menos prompts sem tirar a rede de proteção |
| `dontAsk` | Só o que está em allow rule, mais leitura | Todo o resto é negado direto, sem prompt | CI e scripts |
| `bypassPermissions` | Tudo, inclusive protected paths | Deny rule continua valendo; `rm -rf /` e `rm -rf ~` ainda perguntam | Só em container ou VM descartável |

```bash
claude --permission-mode plan        # começa só explorando
# Shift+Tab alterna os modes durante a sessão
```

Detalhe do caso do módulo: no acceptEdits, um `rm` dentro do working directory passa sem prompt. O que teria gerado prompt era a chamada do script `cleanup.sh`, porque é "outro shell command".

### 2. Onde a configuração mora e quem ganha

| Nível | Arquivo | Vale para |
| --- | --- | --- |
| User | `~/.claude/settings.json` | Você, em todos os projetos |
| Project | `.claude/settings.json` (commitado) | Todo mundo que clona o repo |
| Local | `.claude/settings.local.json` | Só você, só neste projeto |
| Managed | managed-settings.json e outras entregas do admin | A organização inteira; não dá para sobrescrever |

Quando a mesma chave aparece em mais de um lugar, a ordem é: managed settings, depois linha de comando, depois local, depois project, depois user. Para regras de permissão a ordem de avaliação é **deny, depois ask, depois allow**. Uma deny rule em qualquer nível derruba uma allow rule de qualquer outro.

```json
{
  "permissions": {
    "defaultMode": "acceptEdits",
    "allow": ["Bash(npm run test *)"],
    "deny": ["Read(./.env)", "Read(./.env.*)", "Edit(/deploy/config/prod/**)"]
  }
}
```

#### Onde um humano ainda precisa olhar

A pergunta é uma só: qual o pior resultado se isso rodar sem ninguém conferir? Barato e reversível passa direto (é o caso do acceptEdits). Difícil de desfazer ou em path sensível ganha um human gate (deny rule, hook, ou default mode / plan mode). Em código que o time marcou como sensível, o agente nunca é o único gate: uma pessoa revisa antes do merge.

O mesmo raciocínio vale para revisão de código feita por IA: confie no que o revisor consegue provar pelo diff (um null check faltando), trate como hipótese o que ele afirma sobre comportamento em runtime ou sobre outro sistema, e coloque o human gate onde o achado vira uma ação difícil de reverter.

### 3. CLAUDE.md e rules files

**Analogia:** o CLAUDE.md é o post-it colado na porta: todo mundo lê ao entrar, então tem que caber pouca coisa. A rules file é o aviso colado só na sala onde ele importa.

- **CLAUDE.md**: carrega em toda sessão. Coloque comandos de teste, convenções do framework, paths proibidos. `/init` gera um ponto de partida que você deve revisar.
- **Problema nº 1 é tamanho**. Cada linha a mais dilui as outras. No caso do módulo, a regra estava na linha 347 de 847 e foi ignorada. A doc recomenda ficar abaixo de 200 linhas.
- **Rules files** ficam em `.claude/rules/`. O que define onde valem é o campo `paths` no frontmatter, não a pasta onde o arquivo está. Sem `paths`, a regra carrega sempre, igual ao CLAUDE.md.

```markdown
---
paths:
  - "src/db/**/*.sql"
---
Todo SQL deste módulo precisa de transaction boundary explícito.
```

### 4. Hooks: a diferença entre convenção e guardrail

**Analogia:** uma instrução no CLAUDE.md é a placa "não entre". Um hook é a catraca. A placa funciona quase sempre. A catraca funciona sempre.

| Evento | Quando roda | Bloqueia? | Uso típico |
| --- | --- | --- | --- |
| `PreToolUse` | Antes do tool call | Sim, com exit code 2 | Controle de acesso |
| `PostToolUse` | Depois que o tool call deu certo | Não, já aconteceu | Formatter, testes, audit log |
| `UserPromptSubmit` | Ao enviar o prompt | Sim | Injetar contexto, validar pedido |
| `Stop` | Quando o modelo termina a resposta | Sim | Notificar, limpar |
| `SessionStart` / `SessionEnd` | Início e fim da sessão | Não | Preparar ambiente, teardown |

```jsonc
// .claude/settings.json
{ "hooks": { "PreToolUse": [ {
    "matcher": "Edit|Write",
    "hooks": [ { "type": "command",
      "command": "\"${CLAUDE_PROJECT_DIR}\"/.claude/hooks/guard-prod.sh" } ]
} ] } }
```

```bash
# guard-prod.sh
path=$(jq -r '.tool_input.file_path // empty')
if [[ "$path" == *"/deploy/config/prod/"* ]]; then
  echo "Bloqueado: config de produção está fora do escopo" >&2
  exit 2          # 2 bloqueia; o stderr volta para o agente
fi
```

### 5. Subagents

**Analogia:** você pede para um colega pesquisar algo em outra sala. Ele não ouviu a sua conversa, faz o trabalho e volta só com o resumo. Sua mesa não fica cheia de papel.

- Um subagent começa do zero: não herda histórico, arquivos lidos nem skills já usadas.
- Os built-in `Explore` e Plan **pulam o CLAUDE.md e o git status** para serem rápidos. Se uma regra do projeto precisa ser respeitada, use o `general-purpose` ou um subagent customizado.
- Subagent customizado fica em `.claude/agents/`. Para ele já começar com uma skill carregada, liste-a no campo `skills` do frontmatter.

```markdown
---
name: db-reviewer
description: Revisa migrations SQL. Use depois de mudanças em src/db.
tools: Read, Grep, Glob
skills:
  - migration-validate
---
Você revisa migrations e aponta riscos de lock e de perda de dados.
```

### 6. Skills: escreva uma vez, rode em vários lugares

Uma skill é uma pasta com um SKILL.md: o frontmatter diz o nome e *quando* usar; o corpo traz os passos. O modelo decide carregar comparando o seu pedido com a descrição. Descrição vaga significa skill que nunca carrega.

| Runtime | Como carrega | Onde os passos rodam | Atenção |
| --- | --- | --- | --- |
| Claude Code | Descoberta em `.claude/skills/`; por descrição ou `/nome` | No seu terminal, com seus arquivos, sob o permission mode ativo | Tem rede e ferramentas locais |
| Messages API | Você lista em `container.skills` (upload antes pela Skills API) | No container da code execution tool | Sem rede e sem instalar pacote em runtime |
| Agent SDK | Do filesystem, conforme `settingSources` | No processo do seu agente | Se você tirar `user`/`project` de settingSources, não acha skill |
| Claude Managed Agents | Array `skills` do agente, ou repo GitHub montado com `.claude/skills/` | No sandbox da sessão | Coberto pela doc, não pelo texto colado |

**Três regras de portabilidade:** (1) a descrição é o critério de match; (2) não presuma filesystem ou comando local dentro da skill; (3) subagent não herda skill.

Custom command hoje é uma skill. Para um fluxo que só roda quando *você* chama, use `disable-model-invocation: true`.

### 7. Plugins e marketplace

**Analogia:** a skill é a receita. O plugin é o kit completo com receita, utensílios e etiqueta de versão, que qualquer pessoa da equipe abre e usa.

```text
payments/
├── .claude-plugin/plugin.json
├── skills/run-tests/SKILL.md     → /payments:run-tests
├── hooks/hooks.json
├── agents/reviewer.md
├── scripts/validate.sh           → ${CLAUDE_PLUGIN_ROOT}/scripts/validate.sh
└── .mcp.json

/plugin marketplace add your-org/claude-plugins
/plugin install payments@your-marketplace
```

- O nome do plugin vira prefixo de tudo (namespace). Renomear o plugin renomeia todos os comandos.
- Instalar com sucesso só prova que os arquivos foram copiados. Executar é outra história: um path como `/Users/alexmorgan/...` só existe na máquina do autor.
- Use `${CLAUDE_PLUGIN_ROOT}` para scripts dentro do plugin e `${CLAUDE_PROJECT_DIR}` para scripts do projeto. Documente toda environment variable exigida. Teste em máquina limpa.
- Admin: a allowlist strictKnownMarketplaces limita de onde se pode adicionar marketplace; extraKnownMarketplaces registra um marketplace para todos sem ninguém rodar o comando.

### 8. MCP servers: transport, scope e permissões

**Analogia:** MCP é a tomada padrão. Em vez de cada aplicação soldar o próprio fio até o GitHub, você constrói o adaptador uma vez (o MCP server) e qualquer MCP client pluga.

- **Tools**: ações que o modelo chama. **Resources**: dado somente leitura que o client busca por endereço e coloca no contexto. **Prompts**: instrução pronta e testada, chamada pelo nome.
- **Transport**: stdio quando o server é um processo na mesma máquina; HTTP quando é remoto ou compartilhado; SSE é o antigo.

| Scope | Onde fica | Quem carrega |
| --- | --- | --- |
| Local scope (padrão) | `~/.claude.json`, dentro do path do projeto | Só você, só neste projeto |
| Project scope | .mcp.json na raiz do repo | Todo mundo que clona |
| User scope | `~/.claude.json` | Você, em todos os projetos |
| Enterprise / managed | Configuração central do admin | A organização |

```jsonc
// .mcp.json (commitado): só o endereço e a REFERÊNCIA ao segredo
{ "mcpServers": { "data-warehouse": {
    "type": "http",
    "url": "https://warehouse.internal/mcp",
    "headers": { "Authorization": "Bearer ${WAREHOUSE_MCP_TOKEN}" }
} } }
```

- **Custo de contexto**: por padrão o Claude Code usa tool search. Ele adia as tool definitions e só carrega as que a tarefa pede.
- **Permissão por tool**: o nome é `mcp__server__tool`. Allow rule em `mcp__github__create_issue` libera só essa. Deny rule em uma tool de escrita bloqueia só ela.
- **Pela API** (MCP connector): no `mcp_toolset` o flag `enabled` decide se o modelo *enxerga* a tool. Permission rule decide se uma tool visível *pode rodar*. Um é controle de escopo e contexto, o outro é governança.
- **GitHub MCP server**: remoto, HTTP, autentica com Personal Access Token enviado como Bearer token. **Linear**: OAuth com login no navegador (padrão descrito no módulo).

### 9. Prompt caching e RAG

**Prompt caching** evita pagar duas vezes pela mesma parte estável do pedido. Você marca um cache breakpoint com `cache_control`; tudo até aquele bloco é guardado. A ordem de processamento é fixa: tools, system prompt, mensagens. Um caractere diferente antes do breakpoint invalida o cache.

```python
client.messages.create(
    model="claude-opus-5-5", max_tokens=1024,
    tools=[..., {"name": "ultima_tool", "input_schema": {...},
                 "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
    system=[{"type": "text", "text": PROMPT_LONGO,
             "cache_control": {"type": "ephemeral"}}],
    messages=[{"role": "user", "content": pergunta}],
)
```

- TTL padrão de 5 minutos; cada leitura renova o relógio. TTL de 1 hora é opcional, para agentes que ficam parados entre passos.
- Até 4 breakpoints. Prompt abaixo do mínimo de tokens não é cacheado, mesmo com breakpoint.

**RAG** resolve o mesmo problema para documentos: guarda o material fora da context window e entrega só o trecho relevante. **Analogia:** RAG clássico é o bibliotecário que fichou todos os livros antes de abrir (chunks, embeddings, índice). Agentic search é o pesquisador que vai buscar na hora. Duas propriedades: escala (o pedido não cresce com a biblioteca) e só é tão bom quanto o que encontra (nome de arquivo descritivo ajuda).

### 10. Integração enterprise

| Tipo de serviço | Autenticação | Onde fica o segredo | Quem trava a config |
| --- | --- | --- | --- |
| Remoto, identidade do usuário (SaaS) | OAuth | Token emitido pelo provedor e guardado pelo client | Admin, por managed settings |
| Remoto, service account (API interna) | API key | Environment variable ou secret store; nunca em arquivo commitado | Admin, por managed settings |
| Local (filesystem, banco local) | Permissão do filesystem, via stdio | Não há credencial; deny rule controla paths | Deny rule em managed settings |

**Três práticas para o segredo:** separação (o arquivo guarda só a referência), um lar para o valor (environment variable se é local e curto; secret store se é compartilhado ou auditado) e rotation (agendada e imediata após suspeita de vazamento). Segredo vazado não volta a ser segredo: só trocando.

**O que o cliente regulado pergunta:** quem o modelo é (identidade auditável), o que foi acessado (PostToolUse hook gravando audit log), onde o dado é processado (data residency) e se alguém pode mudar a config (managed settings).

**Code modernization** junta tudo: plan mode para explorar, hook para proteger paths, CLAUDE.md com os padrões novos. Antes de começar, responda: qual o blast radius, como as mudanças são auditadas, quem aprova cada fase.

**OAuth em staging não garante produção.** A redirect URI é registrada por host. Antes de mudar de ambiente, registre a nova e verifique se o cliente exige um app OAuth separado por ambiente.

### 11. Tarefa cumulativa: os três bugs

| Arquivo | Bug | Efeito em runtime |
| --- | --- | --- |
| `.claude/settings.json` | `defaultMode: bypassPermissions` num arquivo compartilhado, com uma única deny rule de leitura | Todo mundo que clona fica sem prompt nenhum; só a leitura de `.env.production` está barrada |
| SKILL.md | Path absoluto `/Users/priya/...` | Instala para todos e falha na execução em qualquer máquina que não seja a da autora |
| .mcp.json | Credencial escrita inline | A chave entra no histórico do git e vai para todo clone e para o CI |

```jsonc
// .claude/settings.json
{ "permissions": {
    "defaultMode": "default",
    "deny": ["Read(./.env)", "Read(./.env.*)"]
} }
```

```markdown
# .claude/skills/migration-validate/SKILL.md
---
name: migration-validate
description: Valida migration scripts antes de rodarem em produção. Use quando pedirem para checar, validar ou rodar uma migration.
---
1. Run: ${CLAUDE_PROJECT_DIR}/scripts/validate-migration.sh
2. Report validation results.
```

```jsonc
// .mcp.json
{ "mcpServers": { "data-warehouse": {
    "type": "http", "url": "https://warehouse.internal/mcp",
    "headers": { "Authorization": "Bearer ${WAREHOUSE_MCP_TOKEN}" }
} } }
// e faça rotation da chave antiga: ela continua no histórico
```

### Pegadinhas de prova

- **[mode]** bypassPermissions desliga também a proteção de protected paths. O que sobra é deny rule e hook.
- **[mode]** dontAsk não é "menos atrito": ele nega tudo que não foi pré-aprovado. É para CI.
- **[mode]** acceptEdits aprova `rm` dentro do working directory. Quem pergunta por isso é o default mode.
- **[regras]** Deny rule vence allow rule, em qualquer nível e em qualquer mode.
- **[hook]** Só `PreToolUse` impede a ação. `PostToolUse` roda depois. O código que bloqueia é 2, não 1.
- **[rules]** O escopo de uma rules file vem do `paths` no frontmatter, não da subpasta.
- **[subagent]** `Explore` e Plan não leem o CLAUDE.md. Subagent não herda skill.
- **[plugin]** "Instalou" não quer dizer "roda". Guardrail que não está no pacote não viaja com ele.
- **[MCP]** Transport e scope são decisões separadas. Server de time: HTTP + project scope (ou managed).
- **[segredo]** Sobrescrever o arquivo num commit novo não apaga a chave do histórico. A resposta certa sempre inclui rotation.
- **[cache]** Não existe "ligar cache global" na visão do módulo: é por breakpoint. Mudou uma letra antes do breakpoint, perdeu o cache.
- **[OAuth]** Erro de redirect URI em produção não é bug de código: é passo de configuração por host.

## O que mudou

Onde o módulo e a documentação de hoje (29/11/2026) dizem coisas diferentes. Guarde as duas versões: a prova pode ter sido escrita com a do módulo.

### 1. Auto mode deixou de ser "research preview" opcional

- **O módulo diz:** Auto mode é research preview; a disponibilidade depende de plano, modelo e admin.
- **A doc diz hoje:** Disponível em todos os planos, sem o rótulo de research preview. A partir do Claude Code v2.1.283, sessões interativas no terminal e no VS Code já começam em auto mode. Ainda exige modelo compatível (na API da Anthropic: Opus 4.6+, Sonnet 4.6+, Haiku 5.5 ou Fable) e o admin pode desligar com `permissions.disableAutoMode`. A frase "reduz prompts mas não garante segurança" continua na doc.
- **Por que importa:** O "padrão" que você encontra ao abrir o Claude Code pode não ser mais o default mode.
- **Na prova:** Se a questão tratar auto mode como preview que exige verificação, responda pela visão do módulo.
- **Fonte:** [code.claude.com/docs/en/permission-modes](https://code.claude.com/docs/en/permission-modes)

### 2. Default mode agora se chama Manual; plan mode roda comandos de leitura

- **O módulo diz:** Default mode pergunta antes de quase tudo. Plan mode bloqueia toda edição e todo shell command.
- **A doc diz hoje:** `default` aparece na interface como "Manual" (e `manual` é aceito como alias). Em plan mode, comandos somente leitura rodam; se auto mode está disponível, o classifier pode aprovar outros comandos durante o planejamento. Edição continua bloqueada até aprovar o plano.
- **Por que importa:** Plan mode não é "zero shell". É "zero edição".
- **Na prova:** "Plan mode = só explora e propõe, não edita" está certo nas duas versões.
- **Fonte:** [permission-modes](https://code.claude.com/docs/en/permission-modes)

### 3. bypassPermissions: mais coisas ainda perguntam, e o arquivo do projeto não liga mais esse mode

- **O módulo diz:** Nada é barrado, só `rm -rf /` e `rm -rf ~`. Na tarefa cumulativa, `.claude/settings.json` com `defaultMode: bypassPermissions` é o bug.
- **A doc diz hoje:** Mesmo em bypassPermissions: deny rule bloqueia, ask rule explícita pergunta, tools de connector que a organização marcou como `ask` perguntam, e tools MCP marcadas `requiresUserInteraction` perguntam. Allow rule não tem efeito nesse mode. O Claude Code recusa o mode se rodar como root. E `auto` ou `bypassPermissions` em `.claude/settings.json` ou `settings.local.json` são ignorados: só valem em user settings, managed settings ou pela flag `--permission-mode`.
- **Por que importa:** Na versão atual, o arquivo 1 da tarefa cumulativa nem chegaria a ativar o bypass. Continua sendo configuração errada.
- **Na prova:** A resposta esperada é a do módulo: bypass em arquivo compartilhado tira os prompts de todo mundo; troque o mode e amplie as deny rules.
- **Fonte:** [permission-modes](https://code.claude.com/docs/en/permission-modes) · [settings](https://code.claude.com/docs/en/settings)

### 4. Hooks: /hooks é só leitura e existem muito mais eventos

- **O módulo diz:** Hooks são definidos em settings e "configurados com o comando /hooks". Lista 7 eventos. Um PostToolUse hook "registra todo tool call".
- **A doc diz hoje:** O menu `/hooks` só mostra o que está configurado; para mudar, edite o settings file. Há dezenas de eventos (por exemplo `PostToolUseFailure`, `PermissionRequest`, `SubagentStop`, `PreCompact`). `PostToolUse` dispara depois de um tool call *bem-sucedido*; falhas vão para `PostToolUseFailure`. Além de `command`, um hook pode ser `http`, `mcp_tool`, `prompt` ou `agent`. Um hook que responde "allow" não passa por cima de uma deny rule.
- **Por que importa:** Um audit log completo precisa cobrir também as falhas.
- **Na prova:** PreToolUse + exit code 2 bloqueia; PostToolUse serve para formatter e audit log. Isso não mudou.
- **Não verificado:** O módulo diz que a notificação de ociosidade dispara após 60 segundos. A referência de hooks não informa o tempo.
- **Fonte:** [hooks](https://code.claude.com/docs/en/hooks) · [permissions](https://code.claude.com/docs/en/permissions)

### 5. CLAUDE.md: mais de um arquivo, e não entra no system prompt

- **O módulo diz:** O Claude Code procura um CLAUDE.md na raiz e o conteúdo é anexado ao seu prompt. Audite quando passar de "algumas centenas de linhas".
- **A doc diz hoje:** Carrega uma hierarquia: política gerenciada, `~/.claude/CLAUDE.md`, o do projeto (`./CLAUDE.md` ou `./.claude/CLAUDE.md`), `CLAUDE.local.md` e os das pastas-pai. Os de subpastas carregam sob demanda. O conteúdo chega como mensagem de usuário logo depois do system prompt, por isso é contexto e não configuração garantida. Alvo: menos de 200 linhas por arquivo.
- **Por que importa:** Reforça a tese do módulo: instrução é probabilística; garantia vem de hook e deny rule.
- **Fonte:** [memory](https://code.claude.com/docs/en/memory)

### 6. Subagents e skills: o campo skills pré-carrega, mas não é a única porta

- **O módulo diz:** Subagent customizado não vê suas skills; você precisa listar cada uma no frontmatter.
- **A doc diz hoje:** O campo `skills` injeta o conteúdo completo das skills listadas quando o subagent inicia. Ele controla só o pré-carregamento: o subagent ainda pode descobrir e invocar outras skills pela tool Skill, a menos que você a retire. Subagent customizado carrega CLAUDE.md por padrão. E subagents podem criar outros subagents, até três níveis.
- **Por que importa:** Se a skill *tem* que estar presente desde o início, liste. Se o subagent *não pode* usar skill, remova a tool.
- **Na prova:** "Subagent não herda skill; liste explicitamente" é a resposta do módulo.
- **Fonte:** [sub-agents](https://code.claude.com/docs/en/sub-agents)

### 7. Skills na API e no Agent SDK: sem beta header, e o SDK já carrega por padrão

- **O módulo diz:** Na Messages API, skills exigem beta headers e um container de code execution; no Agent SDK, você precisa cuidar de settingSources. Uma skill é "um arquivo Markdown em .claude/skills".
- **A doc diz hoje:** A Skills API saiu de beta: não precisa de header `anthropic-beta` (o antigo `skills-2025-10-02` ainda é aceito). Continua obrigatória a code execution tool (`code_execution_20250825`) e a lista em `container.skills`, com limite de 20 skills por request. No Agent SDK, com as opções padrão de `query()` as fontes `user` e `project` já são carregadas; só some se você definir settingSources sem elas. Uma skill é uma *pasta* `.claude/skills/<nome>/` com SKILL.md dentro, e `.claude/commands/` foi unificado com skills.
- **Por que importa:** Código novo não precisa do header; código antigo com o header segue funcionando.
- **Na prova:** O takeaway 3 cita "beta headers na API e settingSources no SDK". Reconheça essa formulação.
- **Fonte:** [skills-guide](https://platform.claude.com/docs/en/build-with-claude/skills-guide) · [agent-sdk/skills](https://code.claude.com/docs/en/agent-sdk/skills) · [skills](https://code.claude.com/docs/en/skills)

### 8. Plugins: deny rule não viaja no pacote; valores obrigatórios têm mecanismo próprio

- **O módulo diz:** Uma deny rule ou hook local só vai junto se for listada no bundle. Documente environment variables e valide na instalação.
- **A doc diz hoje:** O `settings.json` de um plugin só aplica as chaves `agent` e `subagentStatusLine`; outras são descartadas. Ou seja, um plugin consegue levar um hook, mas não uma deny rule. Para valores que o usuário precisa informar existe `userConfig` no manifesto: o Claude Code pergunta ao habilitar o plugin e guarda valores `sensitive` em armazenamento seguro. Um plugin também pode levar LSP servers, output styles e executáveis em `bin/`. `claude plugin validate` confere o pacote.
- **Por que importa:** Proteção que precisa valer para todos: hook dentro do plugin ou deny rule em managed settings.
- **Não verificado:** "O marketplace oficial fica disponível automaticamente": a referência de settings cita máquinas onde é preciso adicioná-lo, então pode não valer em todo ambiente.
- **Fonte:** [plugins-reference](https://code.claude.com/docs/en/plugins-reference) · [marketplace-reference](https://code.claude.com/docs/en/plugins/marketplace-reference) · [plugins/org](https://code.claude.com/docs/en/plugins/org)

### 9. MCP: custo de contexto e stdio em project scope

- **O módulo diz:** Em um trecho: "cada server conectado adiciona tool definitions à context window; quanto mais servers, maior cada request". Em outro: "um stdio server não pode ser project-scoped para compartilhar". SSE é "legado".
- **A doc diz hoje:** Tool search vem ligado: só nomes de tools e instruções do server carregam no início, então mais servers pesam pouco. `ENABLE_TOOL_SEARCH=auto` é o modo de limite de 10% que o módulo descreve. Um stdio server pode sim estar no .mcp.json; cada clone sobe o próprio processo local (o próprio módulo diz isso na seção de scope). SSE está marcado como deprecated. User scope fica em `~/.claude.json`, não em "settings pessoais". Servers do .mcp.json pedem sua aprovação em sessão interativa.
- **Por que importa:** O módulo se contradiz aqui. O que não é compartilhável com stdio é o *serviço* (cada um roda o seu), não a configuração.
- **Na prova:** "Server compartilhado pelo time → HTTP + project scope" e "conecte só os servers necessários" são as respostas seguras.
- **Fonte:** [mcp](https://code.claude.com/docs/en/mcp)

### 10. Prompt caching: existe cache automático e o mínimo de tokens varia por modelo

- **O módulo diz:** Não há configuração global; você marca breakpoint. Mínimo de 1.024 tokens "na maioria dos modelos atuais".
- **A doc diz hoje:** Há cache automático: um `cache_control` no nível de cima do request coloca o breakpoint no último bloco cacheável e o move conforme a conversa cresce. Mínimos: 512 tokens (Fable/Mythos 5.x, Opus 5 e 5.5, Sonnet 5.5, Haiku 5.5), 1.024 (Sonnet 5, Opus 4.8, Sonnet 4.6), 2.048 (Opus 4.7) e 4.096 (Opus 4.6, Haiku 4.5). Preço: escrita de 5 min custa 1,25× o input, de 1 h custa 2×, leitura 0,1× (menos ainda nos modelos mais novos). Continuam valendo: 4 breakpoints, ordem tools → system → messages, TTL de 5 min renovado a cada leitura.
- **Por que importa:** "Meu prompt de 800 tokens não cacheia" depende do modelo.
- **Na prova:** Saiba os dois: "1.024 na maioria" (módulo) e "depende do modelo" (doc).
- **Fonte:** [prompt-caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)

### 11. MCP connector e OAuth: o que o módulo mandou verificar

- **O módulo diz:** "Verifique a sintaxe das regras e o beta header do connector." No OAuth, o client redireciona para o login na primeira conexão.
- **A doc diz hoje:** Header atual do connector: `mcp-client-2025-11-20` (existe um mais novo, `mcp-client-2026-09-15`; o `mcp-client-2025-04-04` está deprecated). O connector só suporta tools (não resources nem prompts), só servers HTTP públicos (nada de stdio), e é você quem obtém e renova o token OAuth passado em `authorization_token`. No Claude Code, um server remoto que responde 401 ou 403 é marcado como "precisa autenticar" e você conclui o login com `/mcp`. Existe `--callback-port` para servers que exigem redirect URI pré-registrada.
- **Por que importa:** "Resource via connector" é uma alternativa errada clássica.
- **Fonte:** [mcp-connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector) · [mcp](https://code.claude.com/docs/en/mcp)

### 12. Pontos que não consegui confirmar

- **Não verificado:** Que o Claude.ai Projects usa retrieval quando a base passa da context window; os detalhes de como "fixar" processamento em uma região para data residency; que "a maioria dos clientes enterprise exige app OAuth separado por ambiente"; o fluxo exato do Linear MCP. São afirmações do módulo que não chequei em doc oficial nesta consulta.

## Simulado

15 questões. Escolha uma alternativa e abra "Resposta" para ver por que a certa está certa e por que cada errada está errada.

### Questão 1 (fácil)

Você recebeu um sistema legado de faturamento que nunca viu. Quer que o Claude Code entenda o código e proponha uma refatoração, com a garantia de que nenhum arquivo será alterado antes de você ler a proposta. Qual permission mode usar?

- A) acceptEdits
- B) plan mode
- C) bypassPermissions
- D) dontAsk

<details>
<summary>Resposta</summary>

**Correta: B) plan mode**

- A) Aprova edições sozinho dentro do working directory. É o contrário do que você quer.
- B) **Certo.** Mantém o Claude pesquisando e propondo; edição só acontece depois que você aprova o plano.
- C) Remove os prompts, inclusive os de protected paths. Só serve em ambiente descartável.
- D) Nega tudo que não foi pré-aprovado e não mostra plano para você revisar. É para CI.

</details>

### Questão 2 (fácil)

O time escreveu no CLAUDE.md: "rode o formatter depois de cada arquivo editado". Funciona na maioria das vezes, mas alguns arquivos escapam. Qual mudança garante que rode sempre?

- A) Repetir a instrução três vezes no CLAUDE.md, em maiúsculas
- B) Mover a instrução para uma rules file com paths
- C) Criar um PostToolUse hook que executa o formatter
- D) Criar uma skill chamada format

<details>
<summary>Resposta</summary>

**Correta: C) Criar um PostToolUse hook que executa o formatter**

- A) Continua sendo instrução: o modelo pode não seguir, e ainda incha o arquivo.
- B) Muda onde a instrução carrega, não a transforma em garantia.
- C) **Certo.** O hook dispara depois de cada edição, independente do que o modelo decidir.
- D) Skill carrega sob demanda quando a descrição combina; não roda sozinha após cada edição.

</details>

### Questão 3 (fácil)

Um job de CI roda o Claude Code sem ninguém olhando. Ele só pode usar as tools que o time pré-aprovou, e nunca pode ficar parado esperando confirmação. Qual permission mode atende?

- A) dontAsk
- B) default mode
- C) acceptEdits
- D) plan mode

<details>
<summary>Resposta</summary>

**Correta: A) dontAsk**

- A) **Certo.** Roda o que está em allow rule e nega o resto na hora, sem fila de confirmação.
- B) Pergunta antes de edições e comandos; num CI ninguém responde.
- C) Ainda pergunta por shell commands fora da lista simples; o job travaria.
- D) Não edita nada até alguém aprovar um plano; não serve para um job que precisa produzir saída.

</details>

### Questão 4 (médio)

Você está em acceptEdits num projeto confiável. Qual destas ações ainda vai gerar um prompt de confirmação?

- A) Editar src/app.ts
- B) Rodar mkdir src/utils
- C) Rodar rm src/old.ts
- D) Rodar ./scripts/cleanup.sh

<details>
<summary>Resposta</summary>

**Correta: D) Rodar ./scripts/cleanup.sh**

- A) Edição dentro do working directory é aprovada automaticamente.
- B) mkdir está na lista de comandos de filesystem aprovados nesse mode.
- C) rm dentro do working directory também é aprovado. Foi esse o detalhe do incidente do módulo.
- D) **Certo.** Executar um script é "outro shell command" e continua pedindo confirmação.

</details>

### Questão 5 (médio)

A área de segurança exige que ninguém na empresa, em nenhum projeto e em nenhum permission mode, consiga fazer o Claude Code editar arquivos .env. Onde colocar o controle?

- A) Uma instrução no CLAUDE.md de cada repositório
- B) Uma deny rule em managed settings
- C) Uma deny rule no .claude/settings.local.json de cada dev
- D) Pedir que todos usem plan mode

<details>
<summary>Resposta</summary>

**Correta: B) Uma deny rule em managed settings**

- A) Instrução é contexto, não garantia; e depende de cada repo ter o arquivo.
- B) **Certo.** Não pode ser sobrescrita por usuário nem por projeto, e deny rule vale até em bypassPermissions.
- C) É arquivo pessoal: cada dev pode apagar a regra.
- D) É um hábito, não um controle; basta trocar de mode.

</details>

### Questão 6 (médio)

Um CLAUDE.md cresceu para 850 linhas, com log de decisões antigas e notas arquivadas. O agente editou /legacy/tokens/ mesmo com a proibição escrita na linha 347. Qual correção ataca a causa?

- A) Mover a proibição para a primeira linha e deixar o resto como está
- B) Trocar para auto mode
- C) Enxugar o arquivo, mover o histórico para um documento separado, e proteger /legacy/tokens/ com um PreToolUse hook ou deny rule
- D) Delegar toda edição a um subagent

<details>
<summary>Resposta</summary>

**Correta: C) Enxugar o arquivo, mover o histórico para um documento separado, e proteger /legacy/tokens/ com um PreToolUse hook ou deny rule**

- A) Ajuda pouco: as outras 849 linhas continuam diluindo, e segue sendo só instrução.
- B) Mode não muda o que o modelo sabe; o classifier não conhece a regra do seu projeto.
- C) **Certo.** Resolve a diluição e transforma a regra que não pode falhar em guardrail determinístico.
- D) Não resolve: o subagent carrega o mesmo CLAUDE.md (ou nenhum, se for o Explore).

</details>

### Questão 7 (fácil)

Você delegou uma investigação ao subagent Explore. O resultado ignorou uma convenção que está no CLAUDE.md do projeto. Qual a explicação mais provável?

- A) O Explore não carrega o CLAUDE.md, para ser rápido e barato
- B) O CLAUDE.md só vale em plan mode
- C) Subagents nunca conseguem ler arquivos do projeto
- D) Faltou uma allow rule para o subagent

<details>
<summary>Resposta</summary>

**Correta: A) O Explore não carrega o CLAUDE.md, para ser rápido e barato**

- A) **Certo.** Explore e Plan pulam o CLAUDE.md e o git status. Use general-purpose ou um subagent customizado quando a regra precisa valer.
- B) CLAUDE.md carrega na sessão principal em qualquer mode.
- C) Conseguem ler; o Explore é justamente um agente de leitura.
- D) Allow rule trata de permissão para executar, não de qual contexto é carregado.

</details>

### Questão 8 (médio)

Você quer um hook que impeça qualquer edição em /deploy/config/prod/ e explique o motivo ao agente. Qual configuração faz isso?

- A) PostToolUse, saindo com exit code 2
- B) PreToolUse, saindo com exit code 1
- C) Stop, saindo com exit code 2
- D) PreToolUse, saindo com exit code 2 e escrevendo o motivo no stderr

<details>
<summary>Resposta</summary>

**Correta: D) PreToolUse, saindo com exit code 2 e escrevendo o motivo no stderr**

- A) PostToolUse roda depois: a edição já aconteceu.
- B) Código 1 é erro que não bloqueia; a ação segue.
- C) Stop roda quando o modelo termina a resposta, não antes de cada tool call.
- D) **Certo.** Roda antes da ação, o código 2 bloqueia, e o stderr vira o feedback para o agente.

</details>

### Questão 9 (médio)

Um plugin instala sem erro para todo o time, mas a skill de deploy falha na execução em todas as máquinas, menos na do autor. O SKILL.md chama /Users/alexmorgan/projects/deploy-utils/validate.sh. Qual a correção?

- A) Pedir que cada pessoa crie essa mesma pasta na própria máquina
- B) Colocar o script dentro do plugin e referenciar com ${CLAUDE_PLUGIN_ROOT}
- C) Trocar o path por ~/projects/deploy-utils/validate.sh
- D) Transformar a skill em custom command

<details>
<summary>Resposta</summary>

**Correta: B) Colocar o script dentro do plugin e referenciar com `${CLAUDE_PLUGIN_ROOT}`**

- A) Empurra o problema para o time e quebra de novo no próximo que instalar.
- B) **Certo.** O script viaja com o pacote e o path resolve em qualquer máquina.
- C) Ainda presume que a pasta existe no home de cada um.
- D) Mudar o tipo de entrada não muda o path quebrado.

</details>

### Questão 10 (médio)

O time inteiro precisa usar o mesmo MCP server do data warehouse, que roda numa máquina interna. A configuração deve chegar a quem clonar o repo, sem expor credencial. Qual combinação?

- A) stdio + local scope, com a chave numa environment variable
- B) HTTP + project scope, com a chave escrita no .mcp.json
- C) HTTP + project scope, com o .mcp.json referenciando uma environment variable
- D) SSE + user scope, com a chave escrita no arquivo

<details>
<summary>Resposta</summary>

**Correta: C) HTTP + project scope, com o .mcp.json referenciando uma environment variable**

- A) stdio é para processo na mesma máquina, e local scope não é compartilhado.
- B) Transport e scope certos, mas a chave entra no histórico do git.
- C) **Certo.** Server remoto pede HTTP; .mcp.json commitado compartilha; o segredo fica fora do arquivo.
- D) SSE é o transport antigo, user scope é pessoal, e a chave fica exposta.

</details>

### Questão 11 (difícil)

Uma API key foi commitada inline no .mcp.json. Dois dias depois, o dev trocou por uma referência a environment variable e fez um novo commit. Três colegas e o CI já tinham clonado. O que ainda falta?

- A) Fazer rotation da chave, porque ela continua no histórico e nos clones
- B) Nada: o arquivo atual já está correto
- C) Apagar o .mcp.json e adicioná-lo ao .gitignore
- D) Tornar o repositório privado

<details>
<summary>Resposta</summary>

**Correta: A) Fazer rotation da chave, porque ela continua no histórico e nos clones**

- A) **Certo.** Sobrescrever só limpa a versão atual. Uma chave exposta tem que ser tratada como comprometida e trocada.
- B) O histórico e as cópias locais ainda guardam o valor antigo.
- C) Não remove a chave dos commits anteriores, e o time perde a configuração compartilhada.
- D) Não muda quem já tem cópia, nem o que está no histórico.

</details>

### Questão 12 (difícil)

Um agente chama a Messages API com 9.000 tokens de tool definitions e system prompt, com cache breakpoint depois do system prompt. Entre um passo e outro passam cerca de 20 minutos. O relatório mostra só escritas de cache, nenhuma leitura. Qual ajuste resolve?

- A) Mover o breakpoint para a última mensagem do usuário
- B) Definir ttl de 1h no breakpoint
- C) Adicionar um quinto e um sexto breakpoint
- D) Enviar as tools depois das mensagens

<details>
<summary>Resposta</summary>

**Correta: B) Definir ttl de 1h no breakpoint**

- A) A última mensagem muda a cada request; o prefixo nunca seria igual.
- B) **Certo.** O TTL padrão de 5 minutos expira antes do passo seguinte. A escrita de 1h custa mais, mas passa a ser lida.
- C) O limite é de 4 breakpoints, e a quantidade não é o problema.
- D) A ordem de processamento é fixa: tools, system, mensagens.

</details>

### Questão 13 (difícil)

Você usa o MCP connector da Messages API com um server que expõe 40 tools. Seu assistente é somente leitura: o modelo deve enxergar apenas search_issues e get_issue. Como configurar?

- A) Uma deny rule no .claude/settings.json para as outras 38 tools
- B) Pedir no system prompt que o modelo ignore as outras tools
- C) Registrar o server em local scope
- D) No mcp_toolset, desabilitar por padrão e habilitar só essas duas tools

<details>
<summary>Resposta</summary>

**Correta: D) No `mcp_toolset`, desabilitar por padrão e habilitar só essas duas tools**

- A) settings.json é do Claude Code, não da API; e regra de permissão decide se a tool roda, não se o modelo a enxerga.
- B) As 38 definições continuam no contexto e o modelo ainda pode chamá-las.
- C) Scope é conceito do Claude Code e define quem carrega o server, não quais tools aparecem.
- D) **Certo.** O flag enabled decide o que o modelo vê: menos contexto e alcance menor.

</details>

### Questão 14 (difícil)

Uma integração MCP com OAuth passou em todos os testes de staging. Em produção, todo login volta para a tela de sign-in com erro de redirect URI mismatch. O código é idêntico. Qual a causa e a ação?

- A) O token expirou; faça rotation
- B) OAuth não funciona em produção; troque por uma API key no .mcp.json
- C) A redirect URI do host de produção não foi registrada no app OAuth; registre-a e verifique se a política pede um app separado por ambiente
- D) O transport está errado; troque HTTP por stdio

<details>
<summary>Resposta</summary>

**Correta: C) A redirect URI do host de produção não foi registrada no app OAuth; registre-a e verifique se a política pede um app separado por ambiente**

- A) O login nem chega a emitir token; o erro acontece na checagem da URI.
- B) Troca um passo de configuração por uma credencial exposta em arquivo commitado.
- C) **Certo.** O registro é por host. Staging funcionar não autoriza o host de produção.
- D) Um serviço remoto com login de usuário não roda por stdio.

</details>

### Questão 15 (difícil)

Uma skill funciona bem no Claude Code: um dos passos chama a CLI terraform instalada na máquina. A mesma skill, enviada para uso na Messages API, falha nesse passo. Por quê?

- A) A descrição da skill é longa demais para a API
- B) Na API a skill roda num container de code execution, sem essa CLI, sem rede e sem instalar pacotes em runtime
- C) A Messages API não suporta skills customizadas
- D) Faltou disable-model-invocation: true

<details>
<summary>Resposta</summary>

**Correta: B) Na API a skill roda num container de code execution, sem essa CLI, sem rede e sem instalar pacotes em runtime**

- A) Tamanho da descrição afeta se a skill carrega, não se um comando local existe.
- B) **Certo.** A skill presumiu o ambiente local. Para portar, limite os passos ao que o runtime garante ou documente a dependência.
- C) Suporta: você faz upload e lista em container.skills.
- D) Esse campo só controla quem pode acionar a skill.

</details>

## Glossário

Todos os termos do guia, em ordem alfabética.

- **acceptEdits**: Mode que aprova sozinho edições de arquivo e comandos simples de filesystem dentro do working directory.
- **agent loop**: O ciclo em que o modelo chama uma tool, recebe o resultado e continua até terminar a tarefa.
- **Agent SDK**: Biblioteca para construir agentes em código usando o mesmo motor do Claude Code.
- **agentic search**: Busca em que o próprio modelo decide o que procurar e vai buscar na hora, sem índice pronto.
- **allow rule**: Regra que libera uma tool ou comando específico sem pedir confirmação.
- **allowlist**: Lista do que é permitido; o que não está nela é barrado.
- **API key**: Uma chave secreta que identifica quem está chamando um serviço.
- **ask rule**: Regra que força um prompt de confirmação sempre que a tool ou comando for usado.
- **audit log**: Um registro do que foi feito, por quem e quando, para revisão de conformidade.
- **auto mode**: Mode que roda quase tudo sem perguntar, mas com um classifier revisando cada ação antes.
- **Bearer token**: Uma credencial enviada no header Authorization; quem a possui é aceito como autenticado.
- **beta header**: Um header do request que habilita um recurso da API ainda em beta.
- **blast radius**: O tamanho do estrago se algo der errado: quantos sistemas são afetados.
- **bypassPermissions**: Mode que pula os prompts de permissão, inclusive em protected paths. Só para ambiente isolado e descartável.
- **cache breakpoint**: O ponto marcado no request até onde o conteúdo é guardado em cache.
- **cache_control**: O campo da API que marca um cache breakpoint.
- **chunk**: Um pedaço em que o documento é dividido antes de ser indexado.
- **CI**: Continuous integration: o pipeline automático que builda e testa o código sem ninguém olhando.
- **classifier**: Um modelo separado que examina cada ação no auto mode e barra as que parecem perigosas ou fora do que você pediu.
- **Claude Code**: O agente de programação da Anthropic que roda no terminal (e em IDEs), lendo, editando e executando coisas no seu projeto.
- **Claude Managed Agents**: Agentes hospedados pela Anthropic, com configuração versionada e sandbox por sessão.
- **CLAUDE.md**: Arquivo de instruções do projeto que o Claude Code carrega em toda sessão.
- **`${CLAUDE_PLUGIN_ROOT}`**: Variável que aponta para a pasta onde o plugin foi instalado, em qualquer máquina.
- **`${CLAUDE_PROJECT_DIR}`**: Variável que aponta para a raiz do projeto, em qualquer máquina.
- **code execution tool**: Tool da API que dá ao Claude um ambiente isolado para rodar código. Skills na API rodam dentro dele.
- **code modernization**: Migrar código legado para padrões novos em grande escala.
- **container**: Um ambiente isolado e descartável onde código roda sem tocar na sua máquina.
- **context window**: O limite de texto que o modelo consegue considerar de uma vez. Tudo que é carregado disputa esse espaço.
- **custom command**: Um atalho /nome para um procedimento. Hoje é implementado como skill.
- **data residency**: A exigência de que os dados sejam processados e guardados numa região geográfica específica.
- **default mode (Manual)**: O mode mais cauteloso: só leitura passa direto; edição e comando pedem confirmação. Hoje aparece como Manual.
- **deny rule**: Regra que proíbe uma tool, comando ou path. Vence qualquer allow rule e vale em todo mode.
- **disable-model-invocation**: Campo do frontmatter que impede o modelo de acionar a skill sozinho; só roda quando você chama.
- **dontAsk**: Mode que nunca pergunta: o que não foi pré-aprovado é negado na hora. Feito para CI e scripts.
- **embedding**: Uma lista de números que representa o significado de um texto, usada para achar textos parecidos.
- **ENABLE_TOOL_SEARCH**: Environment variable que controla o tool search: ligado, desligado ou por limite de porcentagem.
- **environment variable**: Um valor que fica no ambiente de execução, fora dos arquivos do projeto. O lugar certo para referenciar segredos.
- **exit code 2**: O código de saída com que um hook sinaliza bloqueio. Qualquer outro código diferente de zero é só um erro que não bloqueia.
- **Explore**: Subagent embutido, só leitura, para pesquisar o código rápido. Não carrega o CLAUDE.md.
- **extraKnownMarketplaces**: Chave de settings que registra um marketplace automaticamente, sem o usuário rodar o comando de adicionar.
- **filesystem**: O sistema de arquivos e pastas da máquina.
- **formatter**: Uma ferramenta que padroniza o estilo do código, como o Prettier.
- **frontmatter**: O bloco YAML entre linhas --- no topo de um arquivo Markdown, com metadados como nome, descrição e paths.
- **general-purpose**: Subagent embutido com todas as tools, que carrega o CLAUDE.md e o git status.
- **guardrail**: Uma proteção que é aplicada sempre, e não depende de o modelo lembrar.
- **hook**: Um script seu que o Claude Code executa num ponto fixo do ciclo, independente do que o modelo decidir.
- **HTTP**: Transport de rede recomendado para qualquer MCP server remoto ou compartilhado.
- **human gate**: Um ponto em que uma pessoa precisa aprovar antes de a ação seguir.
- **/init**: Comando que analisa o código e gera um CLAUDE.md inicial para você revisar.
- **local scope**: MCP server visível só para você e só no projeto atual.
- **managed settings**: Configuração distribuída pelo administrador para a organização inteira. Usuário e projeto não conseguem sobrescrever.
- **marketplace**: Um catálogo de plugins (em geral um repositório git) de onde o Claude Code instala.
- **MCP**: Model Context Protocol: um padrão aberto para ligar modelos a tools e dados externos.
- **MCP client**: O lado que se conecta ao MCP server e usa o que ele oferece. O Claude Code tem um embutido.
- **MCP connector**: Recurso da Messages API que conecta a um MCP server remoto direto no request, sem você rodar um client.
- **MCP server**: Um processo que expõe tools, resources e prompts para qualquer MCP client usar.
- **mcp__server__tool**: O formato do nome de uma tool MCP em regras de permissão: prefixo mcp, nome do server, nome da tool.
- **mcp_toolset**: Objeto do MCP connector que define quais tools de um server o modelo enxerga.
- **.mcp.json**: Arquivo na raiz do repositório com os MCP servers do projeto. Como é commitado, nunca pode conter segredo.
- **Messages API**: A API principal da Anthropic para enviar mensagens ao Claude e receber respostas.
- **namespace**: O prefixo com o nome do plugin na frente de cada comando, para dois plugins não colidirem.
- **OAuth**: Fluxo de login pelo navegador em que o serviço emite um token para o usuário, sem ninguém copiar segredo à mão.
- **permission mode**: Configuração que define com que frequência o Claude Code para e pede confirmação antes de agir.
- **Personal Access Token**: Uma credencial que você gera no GitHub para agir em seu nome, com permissões limitadas.
- **plan mode**: Mode em que o Claude só pesquisa e propõe um plano; nenhuma edição acontece até você aprovar.
- **plugin**: Um pacote versionado que junta skills, hooks, subagents e MCP servers para instalar de uma vez.
- **PostToolUse**: Evento de hook que roda depois que um tool call deu certo. Bom para formatter, testes e audit log.
- **PostToolUseFailure**: Evento de hook que roda quando um tool call falha.
- **PreToolUse**: Evento de hook que roda antes de um tool call. É o único ponto em que dá para impedir a ação.
- **project scope**: MCP server definido no .mcp.json do repositório; todos que clonam recebem.
- **prompt**: O texto de instrução enviado ao modelo. No Claude Code, também é a pergunta de confirmação que aparece antes de uma ação.
- **prompt caching**: Guardar o processamento da parte estável de um request para os próximos reutilizarem pagando bem menos.
- **protected paths**: Pastas e arquivos sensíveis (como .git, .claude e .mcp.json) cuja escrita não é aprovada automaticamente.
- **RAG**: Retrieval-augmented generation: buscar só os trechos relevantes de uma base e entregar ao modelo na hora do pedido.
- **redirect URI**: O endereço para onde o provedor OAuth devolve o usuário depois do login. Precisa estar registrado, host por host.
- **resource**: No MCP, um dado somente leitura que o client busca por endereço e coloca direto no contexto.
- **rotation**: Trocar uma credencial por uma nova, por agenda ou logo após suspeita de vazamento.
- **rules file**: Arquivo em .claude/rules/ com instruções que podem valer só para certos paths.
- **runtime**: O ambiente onde algo realmente executa (terminal, API, SDK).
- **sandbox**: Um ambiente cercado, com acesso limitado a arquivos e rede.
- **scope**: O alcance de uma configuração: quem a carrega e em quais projetos.
- **secret store**: Um serviço que guarda credenciais, entrega a quem tem autorização e registra quem leu.
- **service account**: Uma conta que representa um sistema, não uma pessoa.
- **SessionStart / SessionEnd**: Eventos de hook no início e no fim de uma sessão.
- **settings.json**: Arquivo JSON de configuração do Claude Code. Existe por usuário, por projeto (commitado) e local (só seu).
- **settingSources**: Opção do Agent SDK que define de quais fontes do filesystem (user, project) ele carrega configurações e skills.
- **shell command**: Um comando executado no terminal, como npm test ou rm.
- **skill**: Um procedimento reutilizável em Markdown que o modelo carrega só quando a tarefa pede.
- **SKILL.md**: O arquivo principal de uma skill: frontmatter com nome e descrição, e o corpo com os passos.
- **SSE**: Server-Sent Events: transport remoto antigo do MCP, substituído pelo HTTP.
- **stdio**: Transport em que o server roda como processo local e conversa pela entrada e saída padrão.
- **stderr**: A saída de erro de um programa. No hook que bloqueia, o que você escreve ali vira o motivo mostrado ao agente.
- **strictKnownMarketplaces**: Chave de managed settings: a lista de onde os usuários têm permissão de adicionar marketplaces.
- **subagent**: Um assistente auxiliar que recebe uma tarefa, trabalha num contexto separado e devolve só o resultado.
- **system prompt**: As instruções fixas que definem o comportamento do modelo antes de qualquer mensagem do usuário.
- **token**: Para o modelo, um pedaço de texto (parte de uma palavra) usado para medir tamanho e custo. Em autenticação, uma credencial.
- **tool call**: O pedido do modelo para executar uma tool com certos parâmetros.
- **tool definitions**: Nome, descrição e schema de parâmetros de cada tool. Ocupam espaço na context window quando carregados.
- **tool search**: Mecanismo que adia o carregamento das definições de tools e busca só as necessárias para a tarefa.
- **transport**: O canal de comunicação entre o MCP client e o MCP server.
- **TTL**: Time to live: quanto tempo o cache fica válido antes de expirar.
- **user scope**: MCP server seu, disponível em todos os seus projetos, sem ir para o repositório.
- **userConfig**: Campo do manifesto do plugin que faz o Claude Code pedir ao usuário os valores necessários ao habilitar o plugin.
- **UserPromptSubmit**: Evento de hook que roda quando você envia um prompt, antes de o modelo processar.
- **working directory**: A pasta onde você iniciou o Claude Code; o limite padrão do que ele pode ler e editar.

## Fontes consultadas

Consulta em 29/11/2026.

- [Claude Code · Permission modes](https://code.claude.com/docs/en/permission-modes)
- [Claude Code · Configure permissions](https://code.claude.com/docs/en/permissions)
- [Claude Code · Settings files and precedence](https://code.claude.com/docs/en/settings)
- [Claude Code · CLAUDE.md, rules and memory](https://code.claude.com/docs/en/memory)
- [Claude Code · Hooks reference](https://code.claude.com/docs/en/hooks)
- [Claude Code · Subagents](https://code.claude.com/docs/en/sub-agents)
- [Claude Code · Skills](https://code.claude.com/docs/en/skills)
- [Agent SDK · Skills](https://code.claude.com/docs/en/agent-sdk/skills)
- [Claude Code · Plugin manifest reference](https://code.claude.com/docs/en/plugins-reference)
- [Claude Code · Marketplace reference](https://code.claude.com/docs/en/plugins/marketplace-reference)
- [Claude Code · Manage plugins for your organization](https://code.claude.com/docs/en/plugins/org)
- [Claude Code · MCP](https://code.claude.com/docs/en/mcp)
- [Claude Platform · Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [Claude Platform · MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector)
- [Claude Platform · Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- [Claude Platform · Using Skills with the API](https://platform.claude.com/docs/en/build-with-claude/skills-guide)
- [Claude Platform · Managed Agents skills](https://platform.claude.com/docs/en/managed-agents/skills)
