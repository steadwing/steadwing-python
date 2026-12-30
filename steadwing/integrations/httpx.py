"""httpx integration for HTTP breadcrumbs (also covers SDKs built on httpx)."""

from __future__ import annotations

import time
from typing import Any

from steadwing.breadcrumbs import add_breadcrumb, is_sdk_call

_patched = False


def _record(request: Any, start: float, response: Any = None, error: Exception | None = None) -> None:
    """Add a breadcrumb for one httpx request. Never raises."""
    try:
        data = {
            "method": request.method,
            # Host and path only, so credentials in the URL are left out.
            "url": f"{request.url.host}{request.url.raw_path.decode('ascii')}",
            "duration_ms": round((time.time() - start) * 1000, 2),
        }
        if response is not None:
            data["status_code"] = response.status_code
        if error is not None:
            data["error"] = repr(error)[:256]
        add_breadcrumb({"type": "http", "timestamp": start, "data": data})
    except Exception:
        pass


def patch_httpx() -> None:
    """Record sync and async httpx requests as breadcrumbs.

    httpx does not use http.client, so patch_http_client() misses it.
    A redirected request is recorded once, with the final status code.
    """
    global _patched

    if _patched:
        return

    try:
        import httpx

        original_send = httpx.Client.send
        original_async_send = httpx.AsyncClient.send

        def send(self: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
            if is_sdk_call():
                return original_send(self, request, *args, **kwargs)
            start = time.time()
            try:
                response = original_send(self, request, *args, **kwargs)
            except Exception as exc:
                _record(request, start, error=exc)
                raise
            _record(request, start, response=response)
            return response

        async def async_send(self: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
            start = time.time()
            try:
                response = await original_async_send(self, request, *args, **kwargs)
            except Exception as exc:
                _record(request, start, error=exc)
                raise
            _record(request, start, response=response)
            return response

        httpx.Client.send = send
        httpx.AsyncClient.send = async_send
        _patched = True
    except Exception:
        pass
