# MD04 · Resumidor de documentos em produção: o Módulo 4 inteiro em um mini-projeto

**Módulo da prova:** 4 · Produção, Evals e Segurança ([doc](../../.claude/docs/modulo-4-producao-evals-seguranca.md))

## A tarefa

Levar um resumidor de documentos para produção passando pelos 7 conceitos do Módulo 4, um
arquivo por conceito. Tudo roda offline: o cliente falso levanta as **exceções reais do SDK** e
imita o retry interno dele.

## O conceito

Produção é decidir o que acontece **quando dá errado**, antes de acontecer:

- **"Pronto" medido:** o design document fixa sucesso, falhas, orçamento e fronteira de
  confiança. O sucesso vira eval, e o formato da saída escolhe o grader.
- **Falhas classificadas:** cada falha é retriable, terminal ou refusal (que chega com HTTP 200).
  Retry só no que é retriable, com backoff, e com **um único dono**.
- **Visibilidade:** testes por nível mostram *que* quebrou; o trace mostra *onde*. Métricas por
  chamada mostram *quanto* custa cada passo.
- **Segurança na ação:** conteúdo buscado é dado, nunca instrução. A defesa que segura está no
  que o agente consegue **fazer** (least privilege e hook), não no texto do prompt.

## Os arquivos

| Arquivo | O que faz (2 linhas) |
| --- | --- |
| [c1_design_doc.py](c1_design_doc.py) | `DesignDoc` (dataclass) tem as 4 decisões. `RESUMIDOR` é o exemplo completo, e `markdown()` gera a página.<br>`problemas()` reprova critério vago, falha sem plano, orçamento sem número e fronteira vazia. `casos_de_eval()` liga cada critério ao grader. |
| [c2_classificar_erro.py](c2_classificar_erro.py) | `classificar()` recebe a exceção do SDK **ou** a mensagem: 400/401/403/404 são terminal; 429/5xx/529 e conexão são retriable; HTTP 200 com refusal é refusal.<br>Status desconhecido conta como terminal ("na dúvida, terminal"). `retry_after()` lê o header. |
| [c3_retry.py](c3_retry.py) | `chamar_com_retry` usa o retry-after quando vem e, senão, `2^n` com teto mais jitter. Falha rápido em terminal, não repete refusal e para no limite.<br>`resumir` zera o retry do SDK (`with_options(max_retries=0)`) para ter **um dono**. A demo mostra 15 requests contra 5. |
| [c4_graders.py](c4_graders.py) | Três graders, escolhidos pelo formato: `exact_match` (label), `code_check` (JSON) e `judge` (rubric com cada nota definida e `<raciocinio>` antes de `<nota>`).<br>`calibrar` mede a concordância do judge com rótulos humanos; abaixo de 80%, a nota não vale. |
| [c5_niveis_teste.py](c5_niveis_teste.py) | O pipeline busca, monta o prompt, chama o modelo e faz o parse. O bug: o retrieval devolve `list[dict]` e o prompt espera `str`.<br>`emenda_ok()` é o integration test que aponta o bug. `Trace` mostra que o erro estoura em `parsear` mas nasceu em `montar_prompt`. |
| [c6_metricas.py](c6_metricas.py) | `Metricas.chamar` envolve toda chamada e registra tokens, latency e erro. `por_passo()` agrega chamadas, taxa de erro, p50 e custo.<br>`custo_prefixo`/`economia_caching` usam escrita 1.25x e leitura 0.1x; `com_batch` aplica 50%. |
| [c7_injection.py](c7_injection.py) | A página traz uma instrução escondida (num comentário HTML) que tenta fechar a tag. `como_dado` envolve a página em `<documento_nao_confiavel fonte=...>` e neutraliza o fechamento.<br>Uma única tool, sem parâmetro de caminho. `hook_pre_tool_use` nega e **registra** `send_email`/`write_file`, mesmo com o modelo obedecendo à injection. |
| [fake.py](fake.py) | `Servidor` conta cada request que chega (é o que o rate limit conta). `FakeClient` repete 408/409/429/5xx como o SDK, com 2 retries por padrão.<br>`erro_http(status, retry_after)` monta `anthropic.APIStatusError` de verdade, com resposta `httpx2`. |

O trecho central do c3:

```python
try:
    resposta = fazer_chamada()
except Exception as erro:
    if classificar(erro) is not Classe.RETRIABLE:
        raise                                                   # terminal: falha rápido
    dormir(retry_after(erro) or espera(tentativa))             # header manda; backoff é plano B
    continue
if classificar(resposta) is Classe.REFUSAL:                     # HTTP 200, mas não é saída
    raise Recusado(...)
```

## A pegadinha de prova de cada conceito

1. **Design doc:** "resumir bem" não é critério, porque não dá para corrigir. O critério bom já
   diz qual grader vai medir. O reliability floor vem **antes** de otimizar custo. Um defeito
   "por camada" pode ser algo que **falta**, como não existir eval.
2. **Classificar erro:**
   - **529 não é 429.** O 529 é sobrecarga da Anthropic; o 429 é o seu rate limit. Os dois são
     retriable.
   - **Refusal é HTTP 200.** Um classificador por status code nunca vê; olhe o `stop_reason`.
   - **Na dúvida, terminal.**
3. **Retry:** retry imediato (`sleep(0)`) piora o 429, porque cada tentativa conta contra o mesmo
   limite. O retry-after manda. O SDK **já** faz retry (2 por padrão), então loop próprio por
   cima multiplica as tentativas (5 × 3 = 15). Escolha um dono.
4. **Graders:**
   - **Validação não é eval.** O code check aprova a data errada bem formatada (o caso das duas
     datas).
   - **Judge:** sem raciocínio antes da nota, ele dá a nota do meio para tudo. Sem calibration,
     é chute com cara de número.
   - **Loop do eval:** leia caso a caso, porque a média esconde trocas, e mude uma coisa por vez.
5. **Níveis de teste:** unit e functional verdes com end-to-end vermelho apontam para o
   **integration test que falta**. O teste diz *que* falhou; o trace diz *onde*. E o passo que
   estoura nem sempre é onde nasceu o bug.
6. **Métricas e custo:**
   - **Instrumente desde o início:** costuma haver um passo só com quase todo o gasto.
   - **Caching:** a escrita custa 1.25x, então com uma chamada só ele **custa mais**. Exige
     prefixo idêntico (um timestamp no início zera os hits).
   - **Batch:** reduz custo, não latency. **Streaming:** muda só a latency percebida.
7. **Injection:** confiar no usuário não resolve, porque o vetor é o **conteúdo** (página, e-mail,
   resultado de tool). Delimitador é fronteira mole. Instrução no prompt não é controle de
   segurança; least privilege limita o estrago, e o hook bloqueia e registra.

## Os testes

[test_solucao.py](test_solucao.py) tem 41 testes offline. O bloco (5) é a própria demonstração
dos níveis: dois **unit** e um **functional** passam, o **integration** acusa a emenda, e o
**e2e** falha com um trace que aponta `parsear` (onde estourou) e `montar_prompt` (onde nasceu).
Outros provam que:

- os 4 terminais e os 6 retriables são classificados certo;
- o retry-after de 7 s vence o backoff;
- o 400 faz 1 request só, sem espera;
- o retry próprio dá 15 requests com o SDK ligado e 5 com ele zerado;
- o judge com 40% de concordância é reprovado;
- o caching dá economia negativa com 1 chamada;
- com o modelo obedecendo à injection, `send_email` e `write_file` são negados e auditados, e
  só `salvar_resumo` roda.

```bash
uv run pytest exercicios/md04_resumidor_producao -q
uv run python -m exercicios.md04_resumidor_producao.c3_retry          # 15 vs 5 requests
uv run python -m exercicios.md04_resumidor_producao.c5_niveis_teste   # trace do bug
uv run pytest -m live exercicios/md04_resumidor_producao              # 1 chamada real
```

## Notas (módulo × doc atual)

- **Retry do SDK:** a doc diz que o SDK repete 408, 409, 429, 5xx e erros de conexão, com 2
  retries por padrão, e que **não** repete erro dentro de um stream. Nem todo 429 traz
  retry-after: o 429 de teto de gasto nunca traz. Por isso o limite de tentativas é obrigatório.
- **Refusal:** a doc atual oferece fallback para **outro modelo** (no servidor, é o `FALLBACK`
  do playground). "Não repetir igual" continua valendo.
- **Leitura de cache:** a doc lista 0.05x no Opus/Sonnet 5.5 e 0.025x no Fable. O c6 usa o 0.1x
  do módulo, que é o número da prova.
- **Hook:** no c7 o hook é uma função Python com o mesmo contrato JSON (`hookSpecificOutput`).
  O hook como script de verdade, com exit 2, está no
  [md03](../md03_simulador_claude_code/hooks/guard_prod.py).
