"""(2) Avaliador de permissão: deny -> ask -> allow, e os 6 permission modes.

O mode define o PADRÃO da sessão (quantas vezes para e pergunta). A deny rule fica
ACIMA do mode: vale em todos, inclusive bypassPermissions.

Rode:  uv run python -m exercicios.md03_simulador_claude_code.c2_permissoes
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatch

MODES = ("default", "acceptEdits", "plan", "auto", "dontAsk", "bypassPermissions")

LEITURA = {"Read", "Grep", "Glob"}
EDICAO = {"Edit", "Write"}
COMANDOS_DE_ARQUIVO = {"mkdir", "touch", "rm", "rmdir", "mv", "cp", "sed"}  # acceptEdits aprova
SEMPRE_PERGUNTA_NO_BYPASS = ("rm -rf /", "rm -rf ~")
# O "classifier" do auto mode, de mentira: barra o que é difícil de desfazer.
ARRISCADO_NO_AUTO = re.compile(r"deploy|--force|push -f|rm -rf|drop table|\.env", re.I)


@dataclass(frozen=True)
class Acao:
    tool: str   # Read, Edit, Write, Bash...
    alvo: str   # path ou comando

    def __str__(self):
        return f"{self.tool}({self.alvo})"


def _norm(s: str) -> str:
    return s.removeprefix("./").lstrip("/")


def casa(regra: str, acao: Acao) -> bool:
    """'Bash' casa qualquer Bash; 'Bash(npm run test *)' e 'Edit(/deploy/**)' usam glob."""
    m = re.fullmatch(r"(\w+)(?:\((.*)\))?", regra)
    tool, padrao = m.group(1), m.group(2)
    if tool != acao.tool:
        return False
    if padrao is None:
        return True
    if acao.tool == "Bash":
        return fnmatch(acao.alvo, padrao)
    return fnmatch(_norm(acao.alvo), _norm(padrao))


def _fora_do_working_dir(acao: Acao) -> bool:
    partes = acao.alvo.split()[1:] if acao.tool == "Bash" else [acao.alvo]
    return any(p.startswith(("/", "~", "..")) or re.match(r"[A-Za-z]:", p) for p in partes)


def avaliar(acao: Acao, regras: dict[str, list[str]], mode: str) -> tuple[str, str]:
    """Devolve (decisão, motivo). Decisão: allow | ask | deny."""
    if mode not in MODES:
        raise ValueError(f"mode desconhecido: {mode}")
    # 1-2. Regras explícitas primeiro, nesta ordem, valendo em QUALQUER mode.
    if any(casa(r, acao) for r in regras.get("deny", [])):
        return "deny", "deny rule (vale em todo mode)"
    if any(casa(r, acao) for r in regras.get("ask", [])):
        return "ask", "ask rule"
    # 3. bypass: tudo passa, menos os casos catastróficos.
    if mode == "bypassPermissions":
        if acao.tool == "Bash" and acao.alvo.strip() in SEMPRE_PERGUNTA_NO_BYPASS:
            return "ask", "bypass ainda pergunta rm -rf / e ~"
        return "allow", "bypassPermissions"
    # 4. plan: nada de edição até o plano ser aprovado (nem com allow rule).
    if mode == "plan" and acao.tool in EDICAO:
        return "deny", "plan mode: edição só depois de aprovar o plano"
    # 5. allow rule.
    if any(casa(r, acao) for r in regras.get("allow", [])):
        return "allow", "allow rule"
    # 6. Leitura passa em todo mode.
    if acao.tool in LEITURA:
        return "allow", "leitura"
    # 7. O resto depende do mode.
    if mode == "dontAsk":
        return "deny", "dontAsk: o que não foi pré-aprovado é negado, sem prompt"
    if mode == "auto":
        if ARRISCADO_NO_AUTO.search(acao.alvo):
            return "deny", "auto: o classifier barrou"
        return "allow", "auto: o classifier aprovou"
    if mode == "acceptEdits" and not _fora_do_working_dir(acao):
        if acao.tool in EDICAO:
            return "allow", "acceptEdits: edição no working directory"
        if acao.tool == "Bash" and acao.alvo.split()[0] in COMANDOS_DE_ARQUIVO:
            return "allow", "acceptEdits: comando de arquivo no working directory"
    return "ask", f"{mode}: pede confirmação"


REGRAS_EXEMPLO = {
    "allow": ["Bash(npm run test *)"],
    "ask": [],
    "deny": ["Read(./.env)", "Read(./.env.*)", "Edit(/deploy/config/prod/**)", "Bash(git push *)"],
}


if __name__ == "__main__":
    acoes = [Acao("Read", "./.env"), Acao("Bash", "git push origin main"), Acao("Bash", "rm -rf build"),
             Acao("Bash", "./cleanup.sh"), Acao("Edit", "src/app.py"), Acao("Bash", "npm run test unit")]
    print(f"{'ação':<28}" + "".join(f"{m[:11]:>12}" for m in MODES))
    for a in acoes:
        print(f"{str(a):<28}" + "".join(f"{avaliar(a, REGRAS_EXEMPLO, m)[0]:>12}" for m in MODES))
