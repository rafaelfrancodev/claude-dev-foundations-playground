# claude-dev-foundations-playground

Playground de estudo para a certificação **Claude Certified Developer – Foundations (CCDV-F)**.
Cada exercício transforma um conceito da prova em código Python rodável, com explicação e testes.

## Como usar

- `/playground <tarefa>`: cria um exercício novo (skill em `.claude/skills/playground/`).
- Material de estudo: `.claude/docs/` (índice em `.claude/docs/README.md`).

## Estrutura

```
.claude/docs/        guias dos 5 módulos + revisão rápida (convertidos dos artefatos)
.claude/skills/      skill /playground
playground/          helper compartilhado: get_client(), MODEL, FALLBACK, texto_da_resposta()
exercicios/exNNN_*/  README.md (explicação) + solucao.py + test_solucao.py
.env                 ANTHROPIC_API_KEY (fora do git; modelo em .env.example)
```

## Comandos

```bash
uv sync                                   # instala dependências
uv run pytest                             # testes offline (sem gastar tokens)
uv run pytest -m live                     # testes que chamam a API real
uv run python -m exercicios.anteriores.ex001_primeira_chamada.solucao
```

## Convenções

- Idioma: PT-BR em explicações, docstrings e nomes; termos técnicos em inglês.
- SDK oficial `anthropic` (Python). Nada de `requests` direto na API.
- Modelo padrão `claude-opus-5-5`, configurável por `CLAUDE_MODEL` no `.env`.
- Testes offline com cliente falso; testes que gastam tokens levam `@pytest.mark.live`.
- Nunca commitar `.env` nem colocar chave no código.
- Os docs em `.claude/docs/` refletem o material de estudo; se a documentação oficial
  divergir, a oficial vale e a divergência merece nota no README do exercício.
