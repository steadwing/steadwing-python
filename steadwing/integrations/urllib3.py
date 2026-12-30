"""urllib3 integration for HTTP breadcrumbs (also covers `requests`)."""

from __future__ import annotations

from steadwing.breadcrumbs import _patched_request

_patched = False


def patch_urllib3() -> None:
    """Record urllib3 2.x requests as breadcrumbs.

    urllib3 2.x defines its own HTTPConnection.request() and never calls the
    http.client one, so patch_http_client() misses it. In 1.x it does call the
    http.client one, so patching it again would record every request twice.

    The status code needs no patch here: getresponse() still goes through
    http.client in both versions.
    """
    global _patched

    if _patched:
        return

    try:
        import urllib3
        from urllib3.connection import HTTPConnection

        if int(urllib3.__version__.split(".")[0]) < 2:
            return

        HTTPConnection.request = _patched_request(HTTPConnection.request)
        _patched = True
    except Exception:
        pass
