# 002 · Tokens e custo: contar com `count_tokens` e estimar nos 4 tiers

**Módulo da prova:** 1 · Foundations ([doc](../../../.claude/docs/modulo-1-foundations.md))

## A tarefa

Contar os tokens de um prompt com `count_tokens`, estimar quanto ele custa em dólar no
Haiku, Sonnet, Opus e Fable, e mostrar na prática que token não é palavra nem caractere.

## O conceito

**Token** é o pedaço de texto que o modelo lê e escreve: às vezes uma palavra inteira,
às vezes um pedaço dela, um sinal de pontuação ou um espaço com letra. Quem corta o texto
é o **tokenizer**, e cada geração de modelo pode ter o seu.

Token é ao mesmo tempo a unidade de **preço** e de **limite** (context window, `max_tokens`).
Por isso, a única forma confiável de saber o tamanho de um prompt é perguntar à API:

- `POST /v1/messages/count_tokens` → `client.messages.count_tokens(model=..., messages=...)`
- É **gratuito**, tem rate limit próprio e devolve uma **estimativa** (`input_tokens`).
- A contagem é **por modelo**: passe o mesmo `model` que você vai usar na inferência.
  O tokenizer do Claude 4.7 em diante gera cerca de 30% mais tokens para o mesmo texto que o antigo.

Por que palavra e caractere não servem:

| Texto | O que acontece |
| --- | --- |
| Inglês comum | ~4 caracteres por token; uma palavra costuma ser 1 token |
| Português acentuado | palavras quebram em mais pedaços (`ã`, `í`, `ç`) |
| Código | símbolos (`**`, `->`, `{`) viram tokens próprios |
| Números, datas | dígitos se partem em vários tokens |

**A conta do custo:** `tokens ÷ 1.000.000 × preço`, com um preço para a entrada e
outro (5× maior) para a saída. Thinking é cobrado como saída.

| Modelo | Entrada / saída por MTok |
| --- | --- |
| `claude-haiku-5-5` | $0.10 / $0.50 (acima de 100k tokens de entrada: $0.50 / $2.50) |
| `claude-sonnet-5-5` | $2 / $10 |
| `claude-opus-5-5` | $4 / $20 |
| `claude-fable-5-2` | $8 / $40 |

## A implementação

| Função | O que faz |
| --- | --- |
| `contar_tokens(client, texto, modelo)` | chama `count_tokens` para um modelo |
| `custo_em_dolar(modelo, entrada, saida)` | aplica a fórmula, com a faixa do Haiku |
| `medir(texto, tokens)` | põe caracteres, palavras e tokens lado a lado |
| `estimar_nos_4_tiers(client, texto, saida, chamadas)` | conta **em cada modelo** e calcula o custo |

O trecho-chave é o laço de `estimar_nos_4_tiers`: ele chama `count_tokens` uma vez por
modelo em vez de contar uma vez e reaproveitar. É exatamente o erro que a prova cobra.

```python
for modelo in PRECOS:
    entrada = contar_tokens(client, texto, modelo)   # tokenizer do modelo de destino
    custo = custo_em_dolar(modelo, entrada, tokens_saida) * chamadas
```

A saída é um número que você escolhe (`tokens_saida`): `count_tokens` só mede a entrada,
o tamanho da resposta você estima ou limita com `max_tokens`.

## Os testes

| Teste | O que prova |
| --- | --- |
| `test_contar_tokens_envia_o_modelo_e_o_texto` | a requisição leva `model` e `messages` |
| `test_custo_um_milhao_de_cada` | a fórmula bate com a tabela de preços |
| `test_saida_custa_5x_a_entrada` | saída é 5× mais cara em todos os tiers |
| `test_haiku_muda_de_faixa_acima_de_100k_tokens_de_entrada` | 100.000 fica na faixa barata; 100.001 muda a chamada inteira |
| `test_estimar_conta_em_cada_modelo_em_vez_de_reaproveitar` | uma contagem por modelo, custos em ordem Haiku < Sonnet < Opus < Fable |
| `test_medir_mostra_tres_unidades_diferentes` | caracteres ≠ palavras ≠ tokens |
| `test_live_token_nao_e_palavra_nem_caractere` | (API real) a proporção caracteres/token varia entre textos |

```bash
uv run pytest exercicios/anteriores/ex002_tokens_e_custo           # offline
uv run pytest -m live exercicios/anteriores/ex002_tokens_e_custo   # count_tokens real (gratuito)
uv run python -m exercicios.anteriores.ex002_tokens_e_custo.solucao
```

## Pegadinhas de prova

- Estimar custo por palavras ou por "4 caracteres = 1 token" está **errado**: conte com `count_tokens`.
- Migrou de modelo e a fatura subiu ~30% com o mesmo preço por token? O **tokenizer** mudou. Recontar contra o modelo novo.
- `count_tokens` é grátis e devolve **estimativa**; não gera resposta.
- Tudo conta tokens: system prompt, histórico, tool definitions, tool results e a resposta.
- Na prova é improvável cobrar preço exato; saiba a **ordem** dos tiers e o papel de cada um.
