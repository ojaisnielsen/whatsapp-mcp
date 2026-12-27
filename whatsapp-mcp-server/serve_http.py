"""Authenticated Streamable HTTP entry point for the Docker deployment.

main.py can already speak HTTP, but it has no authentication and FastMCP rejects
any Host header other than localhost (421), so other containers can't use it.
This wraps the same server, unchanged, with a required bearer token, an explicit
Host allow-list, an unauthenticated GET /healthz and a connection_status tool.
"""

import hmac
import os
import sys
from typing import Any

import requests
import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

from main import mcp
from whatsapp import WHATSAPP_API_BASE_URL, _bridge_headers

MIN_TOKEN_LENGTH = 32


def bridge_status() -> dict[str, Any]:
    """Bridge connection state, without the QR code (a pairing secret)."""
    try:
        response = requests.get(f"{WHATSAPP_API_BASE_URL}/connection", headers=_bridge_headers(), timeout=5)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        return {"state": "bridge_unreachable", "connected": False, "paired": None, "message": str(exc)}
    return {key: data.get(key) for key in ("state", "connected", "paired", "message", "updatedAt", "lastError")}


@mcp.tool()
def connection_status() -> dict[str, Any]:
    """Check whether the server is currently linked and connected to WhatsApp.

    The other read tools query a local copy of the messages, so they keep
    returning old data without any error while WhatsApp is disconnected. Call
    this first whenever missing recent messages would matter; if `connected` is
    false, say so rather than concluding that there are no new messages.
    """
    return bridge_status()


@mcp.custom_route("/healthz", methods=["GET"])
def healthz(_request: Request) -> JSONResponse:
    # Being unpaired is not a container fault, so only an unreachable bridge fails.
    reachable = bridge_status()["state"] != "bridge_unreachable"
    return JSONResponse({"ok": reachable}, status_code=200 if reachable else 503)


class BearerAuth:
    """Require `Authorization: Bearer <token>` on everything except /healthz."""

    def __init__(self, app, token: str):
        self.app = app
        self.expected = f"Bearer {token}".encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] != "/healthz":
            supplied = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(supplied, self.expected):
                response = PlainTextResponse("Unauthorized", 401, headers={"WWW-Authenticate": "Bearer"})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_app(token: str, allowed_hosts: list[str]):
    if len(token) < MIN_TOKEN_LENGTH:
        raise ValueError(f"MCP_HTTP_TOKEN must be at least {MIN_TOKEN_LENGTH} characters (openssl rand -hex 32)")
    # Stateless: clients don't have to re-initialize after a container restart.
    mcp.settings.stateless_http = True
    mcp.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=allowed_hosts, allowed_origins=[]
    )
    return BearerAuth(mcp.streamable_http_app(), token)


def main() -> None:
    port = int(os.getenv("MCP_HTTP_PORT", "3000"))
    hosts = os.getenv("MCP_HTTP_ALLOWED_HOSTS", "whatsapp-mcp,localhost,127.0.0.1")
    allowed = [f"{host.strip()}:{port}" for host in hosts.split(",") if host.strip()]
    try:
        app = create_app(os.getenv("MCP_HTTP_TOKEN", "").strip(), allowed)
    except ValueError as exc:
        sys.exit(str(exc))
    uvicorn.run(app, host=os.getenv("MCP_HTTP_HOST", "127.0.0.1"), port=port, access_log=False)


if __name__ == "__main__":
    main()
