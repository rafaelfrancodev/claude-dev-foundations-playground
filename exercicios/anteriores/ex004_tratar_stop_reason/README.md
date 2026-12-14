# 004 · Tratar `stop_reason`: completa, cortada, recusada ou nem coube

**Módulo da prova:** 1 · Foundations ([doc](../../../.claude/docs/modulo-1-foundations.md)),
com a tabela de falhas do módulo 4 ([doc](../../../.claude/docs/modulo-4-producao-evals-seguranca.md))

## A tarefa

Ler a resposta e separar `end_turn`, `max_tokens`, `model_context_window_exceeded` e
`refusal`. Tratar também o erro 400 que a API devolve quando a entrada é maior que a janela.

## O conceito

`stop_reason` diz **por que o modelo parou**. Leia esse campo antes de ler o `content`:
uma resposta HTTP 200 nem sempre é uma resposta que se pode usar.

| Desfecho | Como chega | O que aconteceu | O que fazer |
| --- | --- | --- | --- |
| `end_turn` | 200 | Terminou naturalmente | Usar a resposta |
| `max_tokens` | 200 | Bateu no **seu** limite de saída | Aumentar `max_tokens` ou pedir continuação |
| `model_context_window_exceeded` | 200 | A entrada coube, mas a **janela** encheu durante a geração | Aparar ou resumir o histórico ([ex003](../ex003_orcamento_context_window/README.md)) |
| `refusal` | 200 | O modelo recusou por política | Registrar e não usar como saída. Ler `stop_details.category`. Tentar outro modelo (fallback) |
| "prompt is too long" | **400** `invalid_request_error` | A entrada já passou da janela, e nada foi gerado | Aparar ou resumir a entrada. Repetir igual dá o mesmo 400 |

Três ideias que a prova cobra:

1. **`max_tokens` ≠ janela.** As duas respostas vêm cortadas, mas por motivos diferentes.
   Por isso as ações também são diferentes.
2. **Recusa é HTTP 200.** Um monitor que olha só o status code nunca vê a recusa. Só a
   checagem do `stop_reason` pega.
3. **400 é terminal.** Erros 4xx (400, 401, 403, 404) pedem falha rápida, sem retry. Só
   429, 529 e 5xx pedem backoff. O 400 de janela é um caso que sua aplicação consegue
   consertar (aparando), mas reenviar a mesma requisição nunca resolve.

Sobre recusa e fallback: este playground manda `**FALLBACK`, o fallback no servidor. Com ele,
se o modelo recusar, a API refaz a mesma requisição em outro modelo, dentro da mesma chamada.
Se ainda assim voltar `refusal`, o tratamento é o desta tabela. O módulo diz "fail fast, sem
retry"; a doc atual aceita repetir **em outro modelo**. Repetir no mesmo modelo continua sem
adiantar.

## A implementação

`solucao.py`:

| Nome | O que faz |
| --- | --- |
| `Desfecho` | Enum com os 5 casos, mais `OUTRO` (`tool_use`, `pause_turn` e `stop_sequence` ficam para outros exercícios) |
| `ACAO` | O que fazer em cada desfecho |
| `Resultado` | `desfecho`, `texto`, `stop_reason`, `categoria_recusa`, `detalhe`, mais `.acao` e `.utilizavel` |
| `classificar_resposta(msg)` | Decide pela resposta 200, olhando o `stop_reason` antes do conteúdo |
| `eh_entrada_grande_demais(erro)` | Reconhece o 400 "prompt is too long" |
| `perguntar(client, mensagens, max_tokens=)` | Faz a chamada e sempre devolve um `Resultado`. Outros 400 sobem como exceção |

O trecho-chave é a separação entre "chegou resposta" (200) e "a requisição foi rejeitada"
(400):

```python
try:
    msg = client.beta.messages.create(model=MODEL, max_tokens=max_tokens,
                                      messages=mensagens, **FALLBACK)
except anthropic.BadRequestError as erro:
    if eh_entrada_grande_demais(erro):        # 400 de janela: a aplicação apara
        return Resultado(Desfecho.ENTRADA_GRANDE_DEMAIS, detalhe=str(erro))
    raise                                      # outro 400 é bug: falha rápido
return classificar_resposta(msg)               # 200: decide pelo stop_reason
```

Na recusa, o texto parcial que veio antes dela **não** é devolvido. Assim ninguém usa por
engano um pedaço de resposta que o modelo abandonou.

## Os testes

| Teste | O que prova |
| --- | --- |
| `test_cada_stop_reason_vira_um_desfecho` | Os 4 `stop_reason` do tema, mais um "outro", e só `end_turn` é utilizável |
| `test_max_tokens_e_janela_sao_casos_diferentes_com_acoes_diferentes` | Ações distintas, e o texto parcial é preservado nos dois |
| `test_le_so_os_blocos_de_texto` | Ignora o bloco `thinking` |
| `test_recusa_nao_devolve_texto_e_traz_a_categoria` | A recusa não vira saída e expõe `stop_details.category` |
| `test_recusa_sem_stop_details` | Não quebra se o campo vier vazio |
| `test_reconhece_o_400_de_prompt_grande_demais` | Distingue o 400 de janela de outro 400 |
| `test_perguntar_transforma_o_400_de_janela_em_resultado` | Sem `stop_reason` (nada foi gerado) e sem retry |
| `test_outro_400_sobe_como_excecao` | Um 400 que não é de janela não é engolido |
| `test_perguntar_monta_a_requisicao` | Modelo, `max_tokens`, mensagens e fallback são enviados |
| `test_live_end_turn` / `test_live_max_tokens` (`live`) | Os dois desfechos fáceis de provocar na API real |

`refusal`, `model_context_window_exceeded` e o 400 ficam só nos testes offline. Provocar
esses casos na API real exigiria um prompt proibido ou 1M de tokens.

```bash
uv run pytest exercicios/anteriores/ex004_tratar_stop_reason -q         # offline
uv run pytest -m live exercicios/anteriores/ex004_tratar_stop_reason    # 2 chamadas curtas
uv run python -m exercicios.anteriores.ex004_tratar_stop_reason.solucao # demo
```

## Pegadinhas de prova

- **Recusa é HTTP 200** com `stop_reason: "refusal"`. Só checar o status code não pega; checar
  o `stop_reason` pega.
- `max_tokens` é o limite que **você** definiu. `model_context_window_exceeded` significa que
  a janela acabou. Alternativa que troca um pelo outro está errada.
- Entrada maior que a janela dá **400 antes de gerar**: não existe `stop_reason` nem resposta
  parcial. Se a entrada coube e a geração encheu a janela, a resposta é válida, porém cortada.
- 4xx é **terminal** (falhe rápido). Retry com backoff só para 429, 529 e 5xx.
- Saída estruturada (`output_config.format`, `strict: true`) **não** protege contra
  `refusal` nem `max_tokens`: o JSON pode vir incompleto. Confira o `stop_reason` sempre.
