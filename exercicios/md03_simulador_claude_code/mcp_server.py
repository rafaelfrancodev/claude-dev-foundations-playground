"""MCP server mínimo, por stdio, escrito à mão (sem SDK) para ver o protocolo.

Expõe as três primitivas:
- tool      `consultar_pedido`  -> AÇÃO que o modelo chama
- resource  `loja://politicas`  -> DADO somente leitura que o client busca por URI
- prompt    `resumir_pedido`    -> instrução pronta, chamada pelo nome

Transporte stdio: uma mensagem JSON-RPC 2.0 por linha no stdin; respostas no stdout.
(stdout é do protocolo: log vai para stderr.) Com o SDK oficial (`mcp`), o mesmo server
sai em ~15 linhas com FastMCP e decorators @tool/@resource/@prompt.

O token vem de environment variable (no .mcp.json: "${LOJA_API_TOKEN}"), nunca escrito no código.
"""

from __future__ import annotations

import json
import os
import sys

PEDIDOS = {"A100": "enviado", "A200": "processando", "A300": "entregue"}
POLITICAS = "Trocas em até 7 dias. Cancelamento só antes do envio."

TOOLS = [{
    "name": "consultar_pedido",
    "description": "Consulta o status de UM pedido pelo ID. Use quando perguntarem do pedido. "
                   "Retorna o status em texto.",
    "inputSchema": {"type": "object", "properties": {"pedido_id": {"type": "string"}},
                    "required": ["pedido_id"]},
}]
RESOURCES = [{"uri": "loja://politicas", "name": "Políticas da loja", "mimeType": "text/plain"}]
PROMPTS = [{"name": "resumir_pedido", "description": "Resumo de um pedido para o atendente",
            "arguments": [{"name": "pedido_id", "required": True}]}]


def tratar(req: dict) -> dict | None:
    metodo, params = req.get("method"), req.get("params") or {}
    if metodo == "initialize":
        return {"protocolVersion": "2025-06-18", "serverInfo": {"name": "pedidos", "version": "0.1"},
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}}}
    if metodo == "tools/list":
        return {"tools": TOOLS}
    if metodo == "tools/call":
        pid = params["arguments"]["pedido_id"]
        if pid not in PEDIDOS:  # erro DA TOOL: resposta normal com isError (o modelo lê e se ajusta)
            return {"content": [{"type": "text", "text": f"pedido {pid} não existe"}], "isError": True}
        return {"content": [{"type": "text", "text": f"{pid}: {PEDIDOS[pid]}"}]}
    if metodo == "resources/list":
        return {"resources": RESOURCES}
    if metodo == "resources/read":
        return {"contents": [{"uri": params["uri"], "mimeType": "text/plain", "text": POLITICAS}]}
    if metodo == "prompts/list":
        return {"prompts": PROMPTS}
    if metodo == "prompts/get":
        pid = params["arguments"]["pedido_id"]
        return {"messages": [{"role": "user", "content": {"type": "text", "text":
                f"Resuma o pedido {pid} em uma linha para o atendente, com status e próximo passo."}}]}
    raise KeyError(metodo)


def main() -> None:
    print(f"[pedidos] token configurado: {bool(os.environ.get('LOJA_API_TOKEN'))}", file=sys.stderr)
    for linha in sys.stdin:
        if not linha.strip():
            continue
        req = json.loads(linha)
        if "id" not in req:  # notificação (ex.: notifications/initialized): sem resposta
            continue
        try:
            resposta = {"jsonrpc": "2.0", "id": req["id"], "result": tratar(req)}
        except KeyError as e:
            resposta = {"jsonrpc": "2.0", "id": req["id"],
                        "error": {"code": -32601, "message": f"método desconhecido: {e}"}}
        print(json.dumps(resposta, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
