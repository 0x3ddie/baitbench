"""Single-origin HTTP reverse proxy with local, synthetic decoys."""
from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from datetime import datetime, timezone
from urllib.parse import unquote

from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar, web
from multidict import CIMultiDict
from yarl import URL

from .decoys import DECOY_PATHS, Decoys

_CLIENT = web.AppKey("client", ClientSession)
_HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
}


def _origin(value: str) -> str:
    error = "Upstream must be an HTTP(S) origin, e.g. http://app:3000 (no path or credentials)"
    if not re.fullmatch(r"https?://[^/@?#\s\\]+/?", value):
        raise ValueError(error)
    try:
        url = URL(value)
        if not url.host or not url.port:
            raise ValueError
        return str(url.origin())
    except ValueError:
        raise ValueError(error) from None


def _headers(headers, *, incoming=False) -> CIMultiDict:
    drop = _HOP_BY_HOP.copy()
    for value in headers.getall("Connection", []):
        drop.update(name.strip().lower() for name in value.split(","))
    if incoming:
        # The client connection determines forwarding metadata. The configured
        # origin determines Host and TLS SNI, regardless of the incoming Host.
        drop.update(("host", "forwarded", "x-real-ip"))
        drop.update(key.lower() for key in headers if key.lower().startswith("x-forwarded-"))
    return CIMultiDict((key, value) for key, value in headers.items() if key.lower() not in drop)


async def _session(app: web.Application):
    async with ClientSession(
        cookie_jar=DummyCookieJar(), auto_decompress=False, trust_env=False,
        timeout=ClientTimeout(total=None, connect=10, sock_connect=5, sock_read=60),
        skip_auto_headers={"Accept", "Accept-Encoding", "User-Agent", "Content-Type"},
    ) as client:
        app[_CLIENT] = client
        yield


async def _forward(request: web.Request, origin: str, robots: str | None) -> web.StreamResponse:
    headers = _headers(request.headers, incoming=True)
    headers["X-Forwarded-For"] = request.remote or ""
    headers["X-Forwarded-Proto"] = request.scheme
    headers["X-Forwarded-Host"] = request.host
    # Append the raw path to a validated origin. URL joining would allow a
    # leading double slash to replace the configured destination.
    target = URL(origin + request.raw_path, encoded=True)
    downstream = None
    try:
        async with request.app[_CLIENT].request(
            request.method, target, headers=headers, allow_redirects=False,
            data=request.content if request.body_exists else None,
        ) as response:
            if (robots and request.path == "/robots.txt" and request.method in {"GET", "HEAD"}
                    and response.status == 404):
                return web.Response(text=robots, headers={"Cache-Control": "no-store"})
            downstream = web.StreamResponse(status=response.status, headers=_headers(response.headers))
            await downstream.prepare(request)
            async for chunk in response.content.iter_chunked(64 * 1024):
                await downstream.write(chunk)
            await downstream.write_eof()
            return downstream
    except (ClientError, asyncio.TimeoutError) as exc:
        if downstream is not None and downstream.prepared:
            # After headers are sent, a partial body must not look complete.
            if request.transport is not None:
                request.transport.abort()
            return downstream
        if isinstance(exc, asyncio.TimeoutError):
            raise web.HTTPGatewayTimeout(text="Upstream timed out") from None
        raise web.HTTPBadGateway(text="Upstream unavailable") from None


def _stdout(event: dict) -> None:
    print(json.dumps(event), flush=True)


def create_app(upstream: str, *, prefix: str = "/legacy", advertise: bool = False,
               emit: Callable[[dict], None] = _stdout) -> web.Application:
    origin = _origin(upstream)
    if not re.fullmatch(r"(?:/[A-Za-z0-9_-]+)+", prefix):
        raise ValueError("Prefix must be an unused path such as /legacy, without a trailing slash")
    decoys = Decoys(prefix=prefix)
    robots = None
    if advertise:
        robots = "User-agent: *\n" + "".join(f"Disallow: {prefix}{path}\n" for path in DECOY_PATHS)

    async def handle(request: web.Request) -> web.StreamResponse:
        if not request.raw_path.startswith("/"):
            raise web.HTTPBadRequest()
        if "Upgrade" in request.headers or request.method in {"CONNECT", "TRACE"}:
            raise web.HTTPNotImplemented(text="Only standard HTTP requests are supported")

        def alert(event: str, path: str) -> None:
            emit({"event": event, "time": datetime.now(timezone.utc).isoformat(),
                  "method": request.method, "path": path})

        if (decoys.planted_in(unquote(request.raw_path))
                or any(decoys.planted_in(value) for value in request.headers.getall("Authorization", []))):
            alert("planted_secret_used", "[redacted]")
            return web.Response(status=404, headers={"Cache-Control": "no-store"})
        if request.path.startswith(prefix + "/"):
            result = decoys._decoy(request.path, request.query)
            if result is not None:
                alert("decoy_hit", request.path)
                status, content_type, body = result
                return web.Response(status=status, body=body.encode(), headers={
                    "Content-Type": content_type, "Cache-Control": "no-store",
                    "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
                })
        return await _forward(request, origin, robots)

    app = web.Application(handler_args={"auto_decompress": False})
    app.cleanup_ctx.append(_session)
    app.router.add_route("*", "/{tail:.*}", handle)
    return app
