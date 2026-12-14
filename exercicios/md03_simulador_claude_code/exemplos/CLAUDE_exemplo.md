# Loja X: API de pedidos

## Comandos
- Testes: `uv run pytest -q`
- Lint: `uv run ruff check .`

## Convenções
- Python 3.11, type hints em funções públicas.
- Toda migration passa pela skill `migration-validate` antes do merge.

## Nunca
- Editar `deploy/config/prod/` (há hook que bloqueia).
- Ler `.env` (há deny rule).
