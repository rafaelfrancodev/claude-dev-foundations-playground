"""(5) MCP: falar com o server de mcp_server.py como um client faria, e ler o .mcp.json.

Rode:  uv run python -m exercicios.md03_simulador_claude_code.c5_mcp
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

SERVER = [sys.executable, str(Path(__file__).parent / "mcp_server.py")]
MCP_JSON = Path(__file__).parent / "exemplos" / ".mcp.json"


def conversar(requisicoes: list[dict], env: dict | None = None) -> list[dict]:
    """Sobe o server (stdio), manda o handshake + as requisições, devolve as respostas."""
    handshake = [
        {"jsonrpc": "2.0", "id": 0, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "simulador", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ]
    mensagens = handshake + [{"jsonrpc": "2.0", "id": i, **r} for i, r in enumerate(requisicoes, 1)]
    entrada = "\n".join(json.dumps(m) for m in mensagens) + "\n"
    saida = subprocess.run(SERVER, input=entrada, capture_output=True, text=True, env=env,
                           timeout=30, encoding="utf-8").stdout
    respostas = [json.loads(linha) for linha in saida.splitlines()]
    return respostas[1:]  # tira a resposta do initialize


_VAR = re.compile(r"\$\{(\w+)\}")


def expandir(valor, env: dict):
    """Expande ${VAR} como o Claude Code faz ao carregar o .mcp.json. Variável faltando = erro."""
    if isinstance(valor, str):
        def troca(m):
            if m.group(1) not in env:
                raise KeyError(f"variável de ambiente não definida: {m.group(1)}")
            return env[m.group(1)]
        return _VAR.sub(troca, valor)
    if isinstance(valor, list):
        return [expandir(v, env) for v in valor]
    if isinstance(valor, dict):
        return {k: expandir(v, env) for k, v in valor.items()}
    return valor


def carregar_mcp_json(caminho: Path = MCP_JSON, env: dict | None = None) -> dict:
    bruto = json.loads(caminho.read_text(encoding="utf-8"))
    return expandir(bruto, dict(os.environ) if env is None else env)["mcpServers"]


if __name__ == "__main__":
    pedidos = [
        {"method": "tools/list"},
        {"method": "tools/call", "params": {"name": "consultar_pedido", "arguments": {"pedido_id": "A100"}}},
        {"method": "tools/call", "params": {"name": "consultar_pedido", "arguments": {"pedido_id": "Z9"}}},
        {"method": "resources/read", "params": {"uri": "loja://politicas"}},
        {"method": "prompts/get", "params": {"name": "resumir_pedido", "arguments": {"pedido_id": "A300"}}},
    ]
    for pedido, resp in zip(pedidos, conversar(pedidos)):
        print(f"{pedido['method']:<15} -> {json.dumps(resp['result'], ensure_ascii=False)[:110]}")

    env = {"CLAUDE_PROJECT_DIR": "/repo", "LOJA_API_TOKEN": "tok-123", "WAREHOUSE_MCP_TOKEN": "wh-456"}
    print("\n.mcp.json expandido:", json.dumps(carregar_mcp_json(env=env)["pedidos"], ensure_ascii=False))
