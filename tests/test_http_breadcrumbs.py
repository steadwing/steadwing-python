"""Each HTTP library should leave exactly one breadcrumb per request."""

import asyncio
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest
import requests

from steadwing.breadcrumbs import (
    clear_breadcrumbs,
    get_breadcrumbs,
    mark_sdk_call,
    patch_http_client,
    unmark_sdk_call,
)
from steadwing.integrations.httpx import patch_httpx
from steadwing.integrations.urllib3 import patch_urllib3

CLOSED_PORT_URL = "http://127.0.0.1:9/down"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(404 if self.path == "/missing" else 200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def server_url():
    patch_http_client()
    patch_urllib3()
    patch_httpx()
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(autouse=True)
def _empty_breadcrumbs():
    clear_breadcrumbs()


async def _async_httpx_get(url):
    async with httpx.AsyncClient() as client:
        await client.get(url)


GETTERS = {
    "urllib": lambda url: urllib.request.urlopen(url).read(),
    "requests": requests.get,
    "httpx": httpx.get,
    "httpx-async": lambda url: asyncio.run(_async_httpx_get(url)),
}


def _http_breadcrumbs():
    return [b["data"] for b in get_breadcrumbs() if b["type"] == "http"]


@pytest.mark.parametrize("get", GETTERS.values(), ids=GETTERS.keys())
def test_request_is_recorded_once(server_url, get):
    get(f"{server_url}/hello?page=2")

    [data] = _http_breadcrumbs()
    assert data["method"] == "GET"
    assert data["url"] == "127.0.0.1/hello?page=2"
    assert data["status_code"] == 200


@pytest.mark.parametrize("get", [requests.get, httpx.get], ids=["requests", "httpx"])
def test_error_status_is_recorded(server_url, get):
    get(f"{server_url}/missing")

    [data] = _http_breadcrumbs()
    assert data["status_code"] == 404


@pytest.mark.parametrize("get", [requests.get, httpx.get], ids=["requests", "httpx"])
def test_failed_connection_is_recorded_and_still_raises(server_url, get):
    with pytest.raises((requests.ConnectionError, httpx.ConnectError)):
        get(CLOSED_PORT_URL)

    [data] = _http_breadcrumbs()
    assert "error" in data


def test_sdk_calls_are_not_recorded(server_url):
    mark_sdk_call()
    try:
        httpx.get(f"{server_url}/api/ingest")
    finally:
        unmark_sdk_call()

    assert _http_breadcrumbs() == []
