# MD03 · Simulador do Claude Code: o Módulo 3 inteiro em um mini-projeto

**Módulo da prova:** 3 · Claude Code, MCP e Integration ([doc](../../.claude/docs/modulo-3-claude-code-mcp.md))

## A tarefa

Simular, sem chamar a API, as peças do Claude Code que a prova cobra: precedência de settings,
permissões e modes, hooks, contexto durável, MCP, portabilidade e escolha de transport e scope.
Os hooks e o MCP server são scripts de verdade, executados pelos testes.

## O conceito

O Claude Code roda o mesmo agent loop da API, só que no seu terminal e atrás de uma **camada de
permissão**. A ideia que atravessa o módulo é separar o que é **contexto** do que é **garantia**:

- **Contexto (probabilístico):** CLAUDE.md, rules files, skills e subagents. O modelo *tende* a
  seguir.
- **Garantia (determinística):** deny rule e hook `PreToolUse`. Valem em qualquer permission mode,
  sem depender da boa vontade do modelo.
- **Compartilhar e integrar:** skill é o procedimento sob demanda, plugin é o pacote versionado e
  MCP é a tomada padrão para sistemas externos. Isso só funciona na máquina dos outros sem path
  absoluto e sem segredo no arquivo.

## Os arquivos

| Arquivo | O que faz (2 linhas) |
| --- | --- |
| [c1_settings.py](c1_settings.py) | `resolver(chave)` percorre managed → CLI → local → project → user, e o primeiro nível que define a chave ganha.<br>`juntar_permissoes` **soma** allow/ask/deny de todos os níveis, e por isso uma deny de qualquer nível derruba uma allow de outro. |
| [c2_permissoes.py](c2_permissoes.py) | `avaliar(acao, regras, mode)` aplica deny → ask → (bypass) → (plan bloqueia edição) → allow → leitura → padrão do mode.<br>A demo monta uma tabela com 6 ações × 6 modes: as linhas com deny rule dão `deny` em todas as colunas. |
| [hooks/guard_prod.py](hooks/guard_prod.py) / [hooks/audit_log.py](hooks/audit_log.py) | São hooks reais: leem o evento JSON do stdin. O `PreToolUse` sai com **exit 2** e stderr quando o path é `deploy/config/prod/`.<br>O `PostToolUse` só acrescenta uma linha no arquivo de `$AUDIT_LOG`. |
| [c3_hooks.py](c3_hooks.py) | `executar_tool` roda o hook Pre (subprocess), depois a ação e depois o hook Post, como o Claude Code.<br>Só exit 2 no Pre impede a ação; exit 1 não bloqueia, e exit 2 no Post chega tarde. `SETTINGS_HOOKS` mostra o settings.json. |
| [c4_contexto_duravel.py](c4_contexto_duravel.py) + [exemplos/](exemplos/) | Exemplos mínimos de CLAUDE.md, rules file (com `paths`), SKILL.md e subagent (com `skills`), e um validador para cada um.<br>`escolher_mecanismo` decide qual usar; para "nunca pode acontecer" responde hook ou deny rule. |
| [mcp_server.py](mcp_server.py) | MCP server por stdio, com o JSON-RPC escrito à mão: uma tool (`consultar_pedido`), um resource (`loja://politicas`) e um prompt (`resumir_pedido`).<br>Erro da tool vira `isError` no resultado, e o token vem de variável de ambiente. |
| [c5_mcp.py](c5_mcp.py) + [exemplos/.mcp.json](exemplos/.mcp.json) | `conversar()` faz o papel de client: sobe o server, faz o handshake `initialize` e chama as 3 primitivas.<br>`carregar_mcp_json` expande `${VAR}` como o Claude Code e falha cedo se a variável não existe. |
| [c6_validador.py](c6_validador.py) | `validar(texto)` reprova path absoluto (Mac, Linux e Windows), segredo hardcoded e script sem `${CLAUDE_PLUGIN_ROOT}`/`${CLAUDE_PROJECT_DIR}`.<br>`RUINS` traz os bugs da tarefa cumulativa do módulo. `validar_pasta(exemplos/)` passa limpo. |
| [c7_transport_scope.py](c7_transport_scope.py) | `escolher_transport` olha onde o server roda (stdio = local, HTTP = remoto ou compartilhado). `escolher_scope` olha quem carrega a config (managed, project, user ou local).<br>São duas decisões independentes: os 6 cenários da demo cobrem as combinações. |

O trecho que resume o c2 (a ordem é o conceito):

```python
if any(casa(r, acao) for r in regras["deny"]):  return "deny"   # 1. vale em TODO mode
if any(casa(r, acao) for r in regras["ask"]):   return "ask"    # 2.
if mode == "bypassPermissions":                 return "allow"  # 3. (menos rm -rf / e ~)
if mode == "plan" and acao.tool in EDICAO:      return "deny"   # 4. até aprovar o plano
if any(casa(r, acao) for r in regras["allow"]): return "allow"  # 5.
...                                                              # 6-7. leitura, padrão do mode
```

## A pegadinha de prova de cada conceito

1. **Settings:** existem duas regras diferentes. Para uma chave simples, ganha o nível mais alto
   (managed não se sobrescreve). Para permissões, os níveis **somam**, e a deny vence a allow em
   qualquer nível.
2. **Permissões e modes:**
   - A deny rule vale em todo mode, inclusive `bypassPermissions`.
   - `dontAsk` não é "menos atrito": nega tudo que não foi pré-aprovado (é para CI).
   - `acceptEdits` aprova `rm` dentro do working directory; o que pergunta é "outro shell
     command" (o `./cleanup.sh`).
   - `plan` não edita até o plano ser aprovado.
   - `bypassPermissions` desliga até os protected paths: só sobram deny rule e hook.
3. **Hooks:** só o `PreToolUse` impede a ação, e o código que bloqueia é **2**, não 1. O
   `PostToolUse` roda depois de um sucesso e serve para formatter e audit log. Instrução no
   CLAUDE.md é a placa; o hook é a catraca.
4. **Contexto durável:**
   - O escopo de uma rules file vem do `paths` no frontmatter, não da subpasta.
   - O CLAUDE.md precisa ser curto (menos de 200 linhas).
   - A description da skill é o critério de match.
   - Subagent não herda skill: liste no campo `skills`.
   - Os subagents `Explore` e Plan não leem o CLAUDE.md.
5. **MCP:** tool é **ação**, resource é **dado** somente leitura buscado por URI, e prompt é
   instrução pronta. Segredo nunca vai escrito no `.mcp.json`, só `${VAR}`. Se vazou, um commit
   novo não apaga do histórico: a resposta certa inclui rotation da chave.
6. **Portabilidade:** "instalou" não quer dizer "roda". Path absoluto só existe na máquina do
   autor. Use `${CLAUDE_PLUGIN_ROOT}` para o que está dentro do plugin e `${CLAUDE_PROJECT_DIR}`
   para o que é do projeto, e teste em máquina limpa.
7. **Transport e scope:** são decisões separadas. Server do time é HTTP + project scope (ou
   managed). Stdio também pode ir no `.mcp.json`: o que não se compartilha é o *serviço*, porque
   cada clone sobe o próprio processo.

## Os testes

[test_solucao.py](test_solucao.py) tem 51 testes, sem API. Os hooks e o MCP server rodam como
subprocess de verdade. Os principais provam que:

- a deny rule dá `deny` em cada um dos 6 modes, para 4 ações diferentes;
- `rm -rf build` dá um resultado diferente em cada mode;
- o `PreToolUse` com exit 2 deixa o arquivo sem ser criado e o audit log vazio;
- o `PostToolUse` com exit 2 não desfaz nada, e exit 1 no Pre não bloqueia;
- os 4 exemplos de contexto durável são válidos;
- o server responde às 3 primitivas, com `isError` para pedido inexistente;
- o `.mcp.json` falha cedo sem a variável;
- os bugs da tarefa cumulativa são reprovados e as formas portáveis passam.

```bash
uv run pytest exercicios/md03_simulador_claude_code -q
uv run python -m exercicios.md03_simulador_claude_code.c2_permissoes   # tabela ação × mode
uv run python -m exercicios.md03_simulador_claude_code.c3_hooks        # hooks de verdade
uv run python -m exercicios.md03_simulador_claude_code.c5_mcp          # client ↔ server MCP
```

## Notas (módulo × doc atual)

- **Exemplos com outro nome:** os exemplos de contexto durável ficam em `exemplos/` com nomes
  trocados (`CLAUDE_exemplo.md`, `_claude/`). Num projeto real são `CLAUDE.md` e `.claude/`. O
  nome foi trocado para o Claude Code deste repositório não carregá-los como instrução de verdade.
- **Bypass no arquivo do projeto:** a doc atual ignora `auto`/`bypassPermissions` em
  `.claude/settings.json` e `settings.local.json`, e o c1 já faz isso. Na prova, a resposta do
  módulo continua sendo "bypass em arquivo compartilhado é o bug".
- **Bypass e ask rule:** na doc atual, uma ask rule explícita pergunta mesmo em bypass, e allow
  rule não tem efeito nesse mode. O c2 segue a doc: o ask vem antes do bypass.
- **Plan mode:** na doc atual, plan roda comandos somente leitura. O simulador pergunta antes de
  qualquer Bash fora das regras, porque não classifica o que é "somente leitura".
- **Classifier do auto mode:** no simulador é uma regex. O de verdade é um modelo.
- **MCP sem o SDK:** o server foi escrito à mão para mostrar o protocolo. Com o SDK `mcp` (FastMCP)
  sai em poucas linhas. Não confirmei se `${CLAUDE_PROJECT_DIR}` é expandido no `.mcp.json` de
  projeto (nos hooks é documentado). Se não for, use um path relativo à raiz, já que o Claude Code
  sobe o server a partir dela.
