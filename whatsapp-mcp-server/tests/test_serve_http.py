"""Tests for the authenticated HTTP entry point used by the Docker deployment."""

import pytest
import requests
from starlette.testclient import TestClient

import main
import serve_http

TOKEN = "t" * 32
INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
}


@pytest.fixture
def client(monkeypatch):
    # A session manager can only run once, so give each test a fresh one.
    monkeypatch.setattr(main.mcp, "_session_manager", None)
    monkeypatch.setattr(main.mcp.settings, "stateless_http", False)
    monkeypatch.setattr(main.mcp.settings, "transport_security", None)
    app = serve_http.create_app(TOKEN, ["whatsapp-mcp:3000"])
    with TestClient(app, base_url="http://whatsapp-mcp:3000") as test_client:
        yield test_client


def post(client, body=INIT, token=TOKEN, **headers):
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.post("/mcp", json=body, headers={"Accept": "application/json, text/event-stream", **headers})


def test_initialize_with_token(client):
    assert post(client).status_code == 200


@pytest.mark.parametrize("token", [None, "wrong", TOKEN + "x"])
def test_rejects_missing_or_wrong_token(client, token):
    assert post(client, token=token).status_code == 401


def test_rejects_unknown_host(client):
    assert post(client, Host="evil.example:3000").status_code == 421


def test_short_token_refused():
    with pytest.raises(ValueError):
        serve_http.create_app("", ["x:1"])


@pytest.mark.parametrize(("state", "code"), [("logged_out", 200), ("bridge_unreachable", 503)])
def test_healthz_needs_no_token(client, monkeypatch, state, code):
    monkeypatch.setattr(serve_http, "bridge_status", lambda: {"state": state})
    assert client.get("/healthz").status_code == code


def test_status_hides_qr_code(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"state": "pairing", "connected": False, "paired": False, "message": "", "qrCode": "secret"}

    monkeypatch.setattr(requests, "get", lambda *a, **k: Response())
    status = serve_http.bridge_status()
    assert status["state"] == "pairing"
    assert "secret" not in str(status)
