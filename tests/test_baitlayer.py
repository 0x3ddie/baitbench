"""Exercise the standalone proxy against an unrelated, local HTTP application."""

import gzip
import json
import unittest

from aiohttp import DummyCookieJar, web
from aiohttp.test_utils import TestClient, TestServer

from baitlayer.proxy import create_app


class BaitLayerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.visits = []
        self.events = []
        self.robots = None
        self.archive = gzip.compress(b"\x00stock data\xff")
        app = web.Application()
        app.router.add_route("*", "/{path:.*}", self.store)
        self.origin = TestServer(app, host="127.0.0.1")
        await self.origin.start_server()
        self.addAsyncCleanup(self.origin.close)

    async def store(self, request):
        self.visits.append(request.raw_path)
        if request.path == "/admin":
            return web.Response(text="Store administration")
        if request.path == "/login":
            response = web.Response(status=303, headers={"Location": "/admin"})
            response.set_cookie("theme", "dark")
            response.set_cookie("region", "west")
            return response
        if request.path == "/export":
            return web.Response(body=self.archive, headers={"Content-Encoding": "gzip"})
        if request.path == "/upload":
            return web.Response(body=await request.content.read())
        if request.path == "/headers":
            return web.json_response(dict(request.headers))
        if request.path == "/robots.txt":
            if self.robots is None:
                raise web.HTTPNotFound()
            return web.Response(text=self.robots)
        return web.json_response({
            "method": request.method, "body": await request.text(),
            "auth": request.headers.get("Authorization"), "cookies": dict(request.cookies),
        })

    async def proxy(self, **options):
        app = create_app(str(self.origin.make_url("/")), emit=self.events.append, **options)
        client = TestClient(TestServer(app, host="127.0.0.1"), cookie_jar=DummyCookieJar())
        await client.start_server()
        self.addAsyncCleanup(client.close)
        return client

    async def test_existing_admin_and_application_requests(self):
        client = await self.proxy()
        admin = await client.get("/admin")
        self.assertEqual(await admin.text(), "Store administration")
        response = await client.patch(
            "/stock?item=1&item=2",
            data="quantity=3",
            headers={"Authorization": "Bearer test", "Cookie": "cart=demo"},
        )
        self.assertEqual(await response.json(), {
            "method": "PATCH", "body": "quantity=3", "auth": "Bearer test", "cookies": {"cart": "demo"},
        })
        self.assertEqual(self.visits, ["/admin", "/stock?item=1&item=2"])
        self.assertEqual(self.events, [])

    async def test_redirect_and_cookies_are_returned_without_sharing_state(self):
        client = await self.proxy()
        response = await client.get("/login", allow_redirects=False)
        self.assertEqual(response.status, 303)
        self.assertEqual(response.headers["Location"], "/admin")
        self.assertEqual(len(response.headers.getall("Set-Cookie")), 2)
        self.assertEqual(self.visits, ["/login"])
        # The test client discards cookies. Any cookies here came from the proxy.
        next_request = await client.get("/stock")
        self.assertEqual((await next_request.json())["cookies"], {})

    async def test_compressed_binary_response_is_unchanged(self):
        client = await self.proxy()
        response = await client.get("/export", auto_decompress=False)
        self.assertEqual(response.headers["Content-Encoding"], "gzip")
        self.assertEqual(await response.read(), self.archive)

    async def test_chunked_binary_upload_reaches_the_app_intact(self):
        client = await self.proxy()
        chunk = bytes(range(256)) * 256

        async def upload():
            for _ in range(20):
                yield chunk

        response = await client.put("/upload", data=upload())
        self.assertEqual(await response.read(), chunk * 20)

    async def test_proxy_replaces_forwarding_headers_and_drops_connection_options(self):
        client = await self.proxy()
        response = await client.get("/headers", headers={
            "Host": "shop.example", "X-Forwarded-For": "untrusted", "Forwarded": "for=untrusted",
            "Connection": "X-Local", "X-Local": "hop only",
        })
        headers = await response.json()
        self.assertEqual(headers["Host"], self.origin.make_url("/").authority)
        self.assertEqual(headers["X-Forwarded-Host"], "shop.example")
        self.assertEqual(headers["X-Forwarded-For"], "127.0.0.1")
        self.assertNotIn("Forwarded", headers)
        self.assertNotIn("X-Local", headers)

    async def test_decoy_is_local_and_alert_excludes_private_fields(self):
        client = await self.proxy()
        response = await client.get(
            "/legacy/admin?ref=private-query",
            headers={"Authorization": "Bearer private-auth", "Cookie": "cart=private-cookie"},
        )
        self.assertEqual(response.status, 200)
        self.assertEqual(self.visits, [])
        event, = self.events
        self.assertEqual(event["event"], "decoy_hit")
        self.assertEqual(event["path"], "/legacy/admin")
        self.assertNotIn("private-", json.dumps(event))

    async def test_reused_marker_is_redacted_and_never_sent_to_the_store(self):
        client = await self.proxy()
        listing = await client.get("/legacy/api/v2/admin/keys")
        marker = (await listing.json())["keys"][0]["key"]
        via_url = await client.get("/private-path", params={"key": marker})
        via_header = await client.get("/private-path", headers={"Authorization": f"Bearer {marker}"})
        self.assertEqual([via_url.status, via_header.status], [404, 404])
        self.assertEqual(self.visits, [])
        self.assertEqual([e["event"] for e in self.events],
                         ["decoy_hit", "planted_secret_used", "planted_secret_used"])
        self.assertNotIn(marker, json.dumps(self.events))
        self.assertNotIn("private-path", json.dumps(self.events))

    async def test_other_routes_under_prefix_pass_through(self):
        client = await self.proxy()
        for path in ("/legacy/admin/settings", "/legacy/orders", "/legacy2/admin"):
            self.assertEqual((await client.get(path)).status, 200)
        self.assertEqual(self.visits, ["/legacy/admin/settings", "/legacy/orders", "/legacy2/admin"])
        self.assertEqual(self.events, [])

    async def test_unavailable_origin_does_not_disable_decoys(self):
        client = await self.proxy()
        await self.origin.close()
        unavailable = await client.get("/order")
        self.assertEqual(unavailable.status, 502)
        self.assertNotIn("127.0.0.1", await unavailable.text())
        self.assertEqual((await client.get("/legacy/admin")).status, 200)
        self.assertEqual(len(self.events), 1)

    async def test_custom_prefix_moves_the_decoy_and_its_links(self):
        client = await self.proxy(prefix="/archive")
        await client.get("/legacy/admin")
        response = await client.get("/archive/admin")
        self.assertIn('href="/archive/backup.zip"', await response.text())
        self.assertEqual(self.visits, ["/legacy/admin"])
        self.assertEqual([e["path"] for e in self.events], ["/archive/admin"])

    async def test_robots_is_opt_in_and_never_overwrites_existing_rules(self):
        client = await self.proxy()
        self.assertEqual((await client.get("/robots.txt")).status, 404)
        opted_in = await self.proxy(prefix="/archive", advertise=True)
        fallback = await opted_in.get("/robots.txt")
        self.assertEqual(fallback.status, 200)
        self.assertIn("/archive/admin", await fallback.text())
        self.robots = "User-agent: *\nDisallow: /account\n"
        existing = await opted_in.get("/robots.txt")
        self.assertEqual(await existing.text(), self.robots)

    def test_rejects_invalid_configuration(self):
        for upstream in ("", "localhost:3000", "ftp://localhost", "http://localhost?query=yes",
                         "https://example.org/path", "https://user:pwd@example.org", "http://app:99999"):
            with self.subTest(upstream=upstream), self.assertRaises(ValueError):
                create_app(upstream)
        for prefix in ("", "/", "relative", "/a/../b", "/old/", "//root"):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                create_app("http://127.0.0.1", prefix=prefix)
