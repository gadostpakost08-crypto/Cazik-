"""Без реального токена. Интеграционные тесты используют временную локальную PostgreSQL."""

import asyncio
import hashlib
import hmac
import json
import os
import secrets
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

import psycopg
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from app import Config, Telegram, http_app, notifications, poll, verify
from psycopg import sql
from rewards import PRIZES, SCHEMA, Club, Problem, draw, one, valid_rates

A = {"id": 511222, "first_name": "Владелец"}
U = {"id": 6901010101, "first_name": "Сергей", "username": "user12"}
B = {"id": 123888, "first_name": "Второй"}
S = [16, 13, 10, 8, 5, 17, 15, 10, 6]
LOCAL = os.getenv("TEST_PG_URL")
TOKEN = "12345:" + "test_only" * 4
BOT_ID = 12345


def key():
    return str(uuid4())


def signed(user, age=0):
    fields = {
        "auth_date": str(int(time.time()) - age),
        "user": json.dumps(user, ensure_ascii=False),
        "signature": "local_Example",
        "query_id": "a=3+5%&",
    }
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    line = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    fields["hash"] = hmac.new(secret, line.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class Unit(unittest.TestCase):
    def test_signature(self):
        self.assertEqual(verify(signed(U), TOKEN), U)
        for bad in [
            signed(U) + "&user=1",
            signed(U).replace("user12", "boss"),
            signed(U, 50000),
            signed(U, -200),
            signed({"id": True}),
            signed({"id": 0}),
            None,
            "",
            signed({"id": 500, "is_bot": True}),
        ]:
            with self.assertRaises(Problem):
                verify(bad, TOKEN)
        with self.assertRaises(Problem):
            verify(signed(A), TOKEN + "x")

    def test_distribution_exact(self):
        from collections import Counter

        with patch("rewards.secrets.randbelow", side_effect=range(100)) as rnd:
            counts = Counter(draw(S) for _ in range(100))
            self.assertEqual(counts, dict(enumerate(S)))
            self.assertEqual(counts[PRIZES.index("Скидка 40%")], 17)
            self.assertEqual(counts[PRIZES.index("Скидка 50%")], 15)
            rnd.assert_called_with(100)

    def test_limits(self):
        for rates in [
            S[:-1],
            S[:-1] + [0],
            S[:-2] + [9, 7],
            S[:-2] + [11, 5],
            [13, *S[1:-1], 9],
            [19, *S[1:-1], 3],
            [16.0, *S[1:]],
            None,
        ]:
            with self.assertRaises(Problem):
                valid_rates(rates)
        for n in [5, 6, 7]:
            r = [S[0] + S[-1] - n, *S[1:-1], n]
            self.assertEqual(valid_rates(r), r)

    def test_config_and_domain(self):
        env = {
            "BOT_TOKEN": TOKEN,
            "DATABASE_URL": "postgresql://localhost/db",
            "ADMIN_ID": str(A["id"]),
            "RAILWAY_PUBLIC_DOMAIN": "club.example.org",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(Config.load().url, "https://club.example.org")
            with patch.dict(os.environ, WEBAPP_URL="https://chosen.example.org/"):
                self.assertEqual(Config.load().url, "https://chosen.example.org")
            for k, v in [
                ("WEBAPP_URL", "http://wrong.example.org"),
                ("ADMIN_ID", "12345"),
                ("ADMIN_ID", "@bot"),
                ("BOT_TOKEN", ""),
                ("DATABASE_URL", ""),
            ]:
                with patch.dict(os.environ, {k: v}), self.assertRaises(RuntimeError):
                    Config.load()


@unittest.skipUnless(LOCAL, "Задайте TEST_PG_URL для локальной PostgreSQL")
class Integration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        url = urlsplit(LOCAL)
        if url.hostname not in ("127.0.0.1", "::1", "localhost") or url.query or url.fragment:
            self.fail("Только локальный сервер PostgreSQL.")
        root = await psycopg.AsyncConnection.connect(LOCAL, autocommit=True)
        self.addAsyncCleanup(root.close)
        name = "test_club_" + secrets.token_hex(5)
        await root.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        self.addAsyncCleanup(root.execute, sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        self.dburl = url._replace(path="/" + name).geturl()
        self.cfg = Config(TOKEN, A["id"], self.dburl, "https://example.org")
        self.db = Club(self.dburl, BOT_ID, A["id"])
        await self.db.open()
        self.addAsyncCleanup(self.db.pool.close)
        for p in [U, A, B]:
            await self.db.register(p)

    async def state(self, user=None):
        return await self.db.handle(user or U, "state", {})

    async def adjust(self, kind="triple", user=U):
        v = (await self.state(user))["me"]["v"]
        return await self.db.handle(A, "adjust", {"op": key(), "kind": kind, "v": v, "uid": user["id"]})

    async def spin(self):
        s = await self.state()
        return await self.db.handle(U, "spin", {"op": key(), "v": s["me"]["v"], "rv": s["rv"]})

    async def test_lifecycle(self):
        self.assertEqual((await self.state())["chances"], S)
        self.assertTrue((await self.state(A))["admin"])
        self.assertFalse((await self.state())["admin"])
        with self.assertRaises(Problem):
            await self.spin()
        for n in range(1, 4):
            with self.assertRaises(Problem):
                await self.adjust("issue")
            self.assertEqual((await self.adjust("purchase"))["player"]["total"], n)
        self.assertEqual((await self.state())["me"]["balance"], 0)
        ready = await self.db.handle(A, "members", {"ready": True})
        self.assertEqual([m["uid"] for m in ready["items"]], [U["id"]])
        self.assertEqual((await self.adjust("issue"))["player"]["balance"], 1)
        for kind in ["issue", "undo"]:
            with self.assertRaises(Problem):
                await self.adjust(kind)
        result = await self.spin()
        self.assertEqual(result["state"]["me"]["balance"], 0)
        self.assertEqual(result["state"]["me"]["open"], 1)
        with self.assertRaises(Problem):
            await self.spin()
        w = result["win"]
        self.assertEqual((await self.db.handle(U, "prizes", {}))["items"], [w])
        for q in ["СЕРГЕЙ", w["code"], str(U["id"]), "@user12", w["code"].replace("-", "")]:
            found = await self.db.handle(A, "members", {"q": q})
            self.assertEqual([m["uid"] for m in found["items"]], [U["id"]])
        with self.assertRaises(Problem):
            await self.db.handle(A, "redeem", {"op": key(), "uid": B["id"], "code": w["code"]})
        await self.db.handle(A, "redeem", {"op": key(), "uid": U["id"], "code": w["code"]})
        self.assertEqual((await self.state())["me"]["open"], 0)
        self.assertTrue((await self.db.handle(U, "prizes", {"used": True}))["items"][0]["used"])
        self.assertEqual(
            [e["kind"] for e in (await self.db.handle(U, "history", {}))["items"]],
            ["redeem", "win", "issue", "purchase", "purchase", "purchase"],
        )

    async def test_purchase_undo_and_remainder(self):
        await self.adjust("purchase")
        with self.assertRaises(Problem):
            await self.adjust()
        await self.adjust("undo")
        for _ in range(7):
            await self.adjust("purchase")
        await self.adjust("issue")
        m = (await self.adjust("issue"))["player"]
        self.assertEqual((m["total"], m["issued"], m["balance"]), (7, 2, 2))
        with self.assertRaises(Problem):
            await self.adjust("issue")

    async def test_permissions(self):
        for action in [
            "admin",
            "members",
            "member",
            "adjust",
            "redeem",
            "odds",
            "prizes",
            "history",
            "spin",
            "state",
        ]:
            with self.assertRaises(Problem):
                await self.db.handle(U, action, {"uid": A["id"]})
        for action in ["members", "member", "adjust", "redeem", "odds"]:
            with self.assertRaises(Problem):
                await self.db.handle(U, action, {"op": key()})
        self.assertEqual((await self.state())["me"]["total"], 0)

    async def test_concurrent_and_repeated_grant(self):
        req = {"op": key(), "kind": "triple", "v": 1, "uid": U["id"]}
        res = await asyncio.gather(*(self.db.handle(A, "adjust", req) for _ in range(14)))
        self.assertTrue(all(r == res[0] for r in res))
        with self.assertRaises(Problem):
            await self.db.handle(A, "adjust", {**req, "kind": "purchase"})
        req["v"] = 2
        other = await asyncio.gather(
            *(self.db.handle(A, "adjust", {**req, "op": key()}) for _ in range(10)), return_exceptions=True
        )
        self.assertEqual(sum(isinstance(x, Problem) for x in other), 9)
        self.assertEqual((await self.state())["me"]["balance"], 2)
        async with self.db.pool.connection() as c:
            self.assertEqual((await one(c, "SELECT COUNT(*) AS n FROM notices"))["n"], 2)

    async def test_spin_race_and_redeem_once(self):
        await self.adjust()
        await self.adjust()
        keys = [key() for _ in range(15)]

        async def request(i):
            return await self.db.handle(U, "spin", {"op": i, "v": 3, "rv": 1})

        rows = await asyncio.gather(*(request(k) for k in keys), return_exceptions=True)
        self.assertEqual(sum(isinstance(x, Problem) for x in rows), 14)
        i = next(i for i, r in enumerate(rows) if isinstance(r, dict))
        self.assertEqual(rows[i], await request(keys[i]))
        self.assertEqual((await self.state())["me"]["balance"], 1)
        w = rows[i]["win"]
        requests = [{"op": key(), "code": w["code"], "uid": U["id"]} for _ in range(10)]
        used = await asyncio.gather(
            *(self.db.handle(A, "redeem", r) for r in requests), return_exceptions=True
        )
        self.assertEqual(sum(isinstance(x, Problem) for x in used), 9)
        self.assertEqual((await self.state())["me"]["open"], 0)

    async def test_isolation_restart(self):
        await self.adjust()
        other = Club(self.dburl, 9876, A["id"])
        await other.open()
        self.addAsyncCleanup(other.pool.close)
        self.assertEqual((await other.handle(U, "state", {}))["me"]["balance"], 0)
        await self.db.pool.close()
        fresh = Club(self.dburl, BOT_ID, A["id"])
        await fresh.open()
        self.addAsyncCleanup(fresh.pool.close)
        self.assertEqual((await fresh.handle(U, "state", {}))["me"]["balance"], 1)

    async def test_upgrade_previous_defaults_once(self):
        previous = [24, 19, 15, 11, 8, 5, 2, 10, 6]
        async with self.db.pool.connection() as c:
            await c.execute("UPDATE rates SET chances=%s,rv=1 WHERE id=1", (previous,))
        await self.adjust()
        await self.spin()
        await self.adjust()
        before = await self.state()
        async with self.db.pool.connection() as c:
            for _ in range(2):
                await c.execute(SCHEMA, prepare=False)
            saved = await one(c, "SELECT chances,rv FROM prizes")
        self.assertEqual(saved, {"chances": previous, "rv": 1})
        now = await self.state()
        self.assertEqual((now["chances"], now["rv"], now["me"]), (S, 2, before["me"]))
        with self.assertRaises(Problem):
            await self.db.handle(U, "spin", {"op": key(), "v": now["me"]["v"], "rv": 1})
        self.assertEqual((await self.state())["me"]["balance"], 1)
        await self.db.handle(A, "odds", {"op": key(), "chances": previous, "rv": 2})
        async with self.db.pool.connection() as c:
            await c.execute(SCHEMA, prepare=False)
        after = await self.state()
        self.assertEqual((after["chances"], after["rv"]), (previous, 3))

    async def test_rates_and_stale_spin(self):
        await self.adjust()

        def new(r):
            return {"op": key(), "chances": r, "rv": 1}

        with self.assertRaises(Problem):
            await self.db.handle(A, "odds", new([0] * 9))
        updated = [S[0] - 1, *S[1:-1], 7]
        await self.db.handle(A, "odds", new(updated))
        with self.assertRaises(Problem):
            await self.db.handle(A, "odds", new(S))
        with self.assertRaises(Problem):
            await self.db.handle(U, "spin", {"op": key(), "v": 2, "rv": 1})
        s = await self.state()
        self.assertEqual((s["me"]["balance"], s["rv"], s["chances"]), (1, 2, updated))
        with patch("rewards.secrets.randbelow", return_value=99):
            result = await self.db.handle(U, "spin", {"op": key(), "v": 2, "rv": 2, "p": 0})
            self.assertEqual(result["win"]["p"], 8)
        async with self.db.pool.connection() as c:
            self.assertEqual((await one(c, "SELECT chances FROM prizes"))["chances"], updated)

    async def test_http_api_and_web_assets(self):
        webapp = http_app(self.cfg, self.db, "luciano_test_bot")
        async with TestClient(TestServer(webapp)) as client:
            index = await (await client.get("/")).text()
            self.assertIn('data-bot="luciano_test_bot"', index)
            self.assertIn("https://telegram.org/js/telegram-web-app.js", index)
            self.assertNotIn(TOKEN, index)
            for path in [
                "health",
                "app.js",
                "bridge.js",
                "club.css",
                "mark.svg",
                "fonts/bold.woff2",
                "wheel.js",
                "table.webp",
            ]:
                async with client.get("/" + path) as r:
                    self.assertEqual(r.status, 200, path)
                    body = await r.read()
                    self.assertNotIn(TOKEN.encode(), body)
                    if path == "bridge.js":
                        self.assertIn(b"initData", body)
                        self.assertNotIn(b"localStorage", body)
            for path in ["app.py", "schema.sql", "demo-bridge.js", "test_app.py", "requirements.txt"]:
                self.assertEqual((await client.get("/" + path)).status, 404)

            async def send(action, user, status=200, **args):
                if user:
                    args["init"] = signed(user)
                async with client.post("/api/" + action, json=args) as r:
                    result = await r.json()
                    self.assertEqual(r.status, status, result)
                    return result

            await send("state", None, 401)
            await send("state", None, 401, init=signed(U).replace("user12", "admin"))
            self.assertFalse((await send("state", U))["admin"])
            await send("adjust", U, 403, op=key(), kind="triple", v=1)
            await send("members", U, 403)
            await send("adjust", A, uid=U["id"], kind="triple", v=1, op=key())
            data = {"op": key(), "v": 2, "rv": 1}
            a = await send("spin", U, **data)
            self.assertEqual(a, await send("spin", U, **data))
            code = a["win"]["code"]
            self.assertEqual((await send("prizes", B))["items"], [])
            await send("redeem", U, 403, code=code, op=key())
            await send("redeem", A, code=code, op=key(), uid=U["id"])
            await send("redeem", A, 409, code=code, op=key(), uid=U["id"])
            self.assertTrue((await send("prizes", U, used=True))["items"][0]["used"])

    async def test_full_poll_button_and_notice(self):
        from aiohttp import ClientSession

        received = []
        delivered = asyncio.Event()
        polling = asyncio.Event()
        finish = asyncio.Event()

        def message(i, user, cmd, private=True):
            return {
                "update_id": i,
                "message": {
                    "from": user,
                    "chat": {"id": user["id"], "type": "private" if private else "group"},
                    "text": cmd,
                },
            }

        async def endpoint(req):
            name = req.match_info["method"]
            if req.content_type == "multipart/form-data":
                data = await req.post()
                payload = {
                    "caption": data["caption"],
                    "jpeg": data["photo"].file.read(2),
                    "reply_markup": json.loads(data["reply_markup"]),
                    "chat_id": int(data["chat_id"]),
                }
            else:
                payload = await req.json()
            received.append((name, payload))
            if name == "getUpdates":
                if payload["offset"] == 0:
                    result = [
                        message(100, U, "/start"),
                        message(101, A, "/start"),
                        message(102, U, "/admin"),
                        message(103, U, "/start", False),
                    ]
                else:
                    polling.set()
                    await finish.wait()
                    result = []
            elif name == "getWebhookInfo":
                result = {"url": ""}
            elif name == "sendPhoto":
                result = {"photo": [{"file_id": "cached_value"}]}
            elif name == "sendMessage":
                delivered.set()
                result = {"message_id": 4}
            else:
                result = True
            return web.json_response({"ok": True, "result": result})

        service = web.Application()
        service.router.add_post("/{method}", endpoint)
        async with TestServer(service) as local, ClientSession() as session:
            tg = Telegram(session, self.cfg)
            tg.base = str(local.make_url("/"))
            workers = [asyncio.create_task(poll(self.db, tg))]
            try:
                await asyncio.wait_for(polling.wait(), 5)
                results = [r for method, r in received if method == "sendPhoto"]
                self.assertEqual(len(results), 2)
                self.assertEqual(results[0]["jpeg"], b"\xff\xd8")
                self.assertEqual(results[1]["photo"], "cached_value")
                self.assertNotIn("Админку", results[0]["caption"])
                self.assertIn("Админку", results[1]["caption"])
                for result in results:
                    self.assertEqual(
                        result["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"], self.cfg.url
                    )
                self.assertEqual(received[-1][1]["offset"], 104)
                self.assertEqual(
                    next(d for name, d in received if name == "setChatMenuButton")["menu_button"][
                        "web_app"
                    ]["url"],
                    self.cfg.url,
                )
                await self.adjust()
                workers.append(asyncio.create_task(notifications(self.db, tg)))
                await asyncio.wait_for(delivered.wait(), 4)
                notes = [r for method, r in received if method == "sendMessage"]
                self.assertEqual(len(notes), 1)
                self.assertEqual(notes[0]["chat_id"], U["id"])
                self.assertIn("1 прокрут", notes[0]["text"])
            finally:
                for task in workers:
                    task.cancel()
                finish.set()
                await asyncio.gather(*workers, return_exceptions=True)

    async def test_rollback_on_code_collision(self):
        await self.adjust()
        await self.adjust()
        with patch("rewards.ticket_code", return_value="LC-AAA2-BBB2"):
            await self.spin()
            with self.assertRaises(Problem):
                await self.spin()
        self.assertEqual((await self.state())["me"]["balance"], 1)
        self.assertEqual(len((await self.db.handle(U, "prizes", {}))["items"]), 1)

    async def test_admin_pages(self):
        for i in range(25):
            await self.db.register({"id": 80000 + i, "first_name": "Пример " + str(i)})
        users = set()
        for i in range(3):
            page = await self.db.handle(A, "members", {"q": "Пример", "page": i})
            self.assertEqual(page["more"], i < 2)
            users.update(r["uid"] for r in page["items"])
        self.assertEqual(len(users), 25)
        for i in range(11):
            await self.adjust("purchase")
        self.assertTrue((await self.db.handle(U, "history", {}))["more"])
        self.assertEqual(len((await self.db.handle(U, "history", {"page": 1}))["items"]), 1)


if __name__ == "__main__":
    unittest.main()
