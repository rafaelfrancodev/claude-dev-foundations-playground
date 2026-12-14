"""A "loja" de mentira que as tools consultam. É o SEU código: Claude só pede, quem executa é aqui."""

from __future__ import annotations

import json

PEDIDOS = {
    "A100": {"status": "enviado", "transportadora": "Rápido Log", "previsao": "2026-12-18"},
    "A200": {"status": "processando", "transportadora": None, "previsao": "2026-12-22"},
    "A300": {"status": "entregue", "transportadora": "Rápido Log", "previsao": "2026-12-10"},
}

# Tools que mudam o mundo: pedem HITL (aprovação humana) antes de rodar.
DESTRUTIVAS = {"cancelar_pedido"}


def buscar_pedido(pedido_id: str) -> dict:
    if pedido_id not in PEDIDOS:
        raise KeyError(f"pedido {pedido_id} não existe")
    p = PEDIDOS[pedido_id]
    return {"pedido_id": pedido_id, "status": p["status"], "previsao": p["previsao"]}


def rastrear_entrega(pedido_id: str) -> dict:
    p = buscar_pedido(pedido_id)
    if PEDIDOS[pedido_id]["transportadora"] is None:
        raise ValueError(f"pedido {pedido_id} ainda não foi despachado")
    return {**p, "transportadora": PEDIDOS[pedido_id]["transportadora"], "ultima_posicao": "CD São Paulo"}


def cancelar_pedido(pedido_id: str) -> dict:
    p = buscar_pedido(pedido_id)
    if p["status"] == "entregue":
        raise ValueError("pedido já entregue não pode ser cancelado")
    PEDIDOS[pedido_id]["status"] = "cancelado"
    return {"pedido_id": pedido_id, "status": "cancelado"}


_FUNCOES = {f.__name__: f for f in (buscar_pedido, rastrear_entrega, cancelar_pedido)}


def executar(nome: str, entrada: dict) -> str:
    """Roda a tool pedida e devolve texto (JSON). Erros SOBEM: quem chama decide o is_error."""
    if nome not in _FUNCOES:
        raise ValueError(f"tool desconhecida: {nome}")
    return json.dumps(_FUNCOES[nome](**entrada), ensure_ascii=False)
