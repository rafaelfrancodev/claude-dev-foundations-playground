# claude-dev-foundations-playground

Playground de código para estudar a certificação **Claude Certified Developer – Foundations (CCDV-F)**
com Python e o SDK oficial `anthropic`.

## Setup

```bash
uv sync
cp .env.example .env   # se ainda não existir; coloque sua ANTHROPIC_API_KEY
uv run pytest          # testes offline
```

Sem chave? `ant auth login` também funciona: o SDK usa esse login quando `ANTHROPIC_API_KEY` está vazia.

## Uso com Claude Code

```
/playground tool use com loop manual
```

A skill cria `exercicios/exNNN_<tema>/` com explicação (`README.md`), implementação
(`solucao.py`) e testes (`test_solucao.py`), e roda os testes.

Material de estudo: [`.claude/docs/`](.claude/docs/README.md).
