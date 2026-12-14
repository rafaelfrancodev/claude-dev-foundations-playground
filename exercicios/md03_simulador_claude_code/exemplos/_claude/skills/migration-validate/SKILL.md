---
name: migration-validate
description: Valida migration scripts antes de rodarem em produção. Use quando pedirem para checar, validar ou rodar uma migration.
---
1. Rode: `${CLAUDE_PROJECT_DIR}/scripts/validate-migration.sh <arquivo>`
2. Reporte cada erro com o número da linha.
3. Se passar, diga quais tabelas a migration altera.
