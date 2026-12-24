"""LUCIANO · Telegram Bot + Mini App (один процесс Railway)."""

import asyncio
import hmac
import json
import logging
import os
import re
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import aiohttp
from aiohttp import web
from rewards import Club, Problem, clean_user, ms, one

log = logging.getLogger("luciano")
ROOT = Path(__file__).with_name("public")
VALID_FILES = {
    str(p.relative_to(ROOT)): p
    for p in ROOT.rglob("*")
    if p.is_file()
    and p.name != "index.html"
    and p.suffix in {".css", ".js", ".svg", ".webp", ".woff2", ".txt"}
}
SESSION = 12 * 3600


@dataclass(frozen=True, repr=False)
class Config:
    token: str
    owner: int
    database: str
    url: str

    @classmethod
    def load(cls):
        token = os.getenv("BOT_TOKEN", "").strip()
        raw = os.getenv("ADMIN_ID", "").strip()
        db = os.getenv("DATABASE_URL", "").strip()
        url = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
        if not url and (domain := os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()):
            url = "https://" + domain
        if not re.fullmatch(r"[1-9]\d{0,15}:[\w-]{20,}", token, re.ASCII):
            raise RuntimeError("Проверьте BOT_TOKEN нового бота из BotFather.")
        if (
            not re.fullmatch(r"[1-9][0-9]{0,15}", raw)
            or not 0 < int(raw) < 2**52
            or raw == token.split(":")[0]
        ):
            raise RuntimeError("В ADMIN_ID укажите личный числовой Telegram ID владельца.")
        if not db.startswith(("postgres://", "postgresql://")):
            raise RuntimeError("В DATABASE_URL укажите ссылку на PostgreSQL.")
        if url:
            p = urlsplit(url)
            if not (
                p.scheme == "https"
                and p.hostname
                and p.username is None
                and not (p.path or p.fragment or p.query)
                and not re.search(r"\s", url)
            ):
                raise RuntimeError("WEBAPP_URL должен быть вида https://example.up.railway.app")
        return cls(token, int(raw), db, url)


def verify(raw, token):
    """Проверяем только подписанные Telegram поля. initDataUnsafe не используется."""
    try:
        if not isinstance(raw, str) or len(raw) > 12288:
            raise ValueError
        pairs = parse_qsl(
            raw, keep_blank_values=True, strict_parsing=True, max_num_fields=32, errors="strict"
        )
        data = dict(pairs)
        if len(data) != len(pairs) or any(
            not re.fullmatch(r"[a-z0-9_]+", k) or "\n" in v or "\r" in v for k, v in pairs
        ):
            raise ValueError
        sent = data.pop("hash")
        line = "\n".join(k + "=" + data[k] for k in sorted(data))
        secret = hmac.digest(b"WebAppData", token.encode(), "sha256")
        expected = hmac.digest(secret, line.encode(), "sha256").hex()
        if not hmac.compare_digest(expected, sent):
            raise ValueError
        if not -60 <= int(time.time()) - int(data["auth_date"]) <= SESSION:
            raise ValueError
        user = json.loads(data["user"])
        if not isinstance(user, dict) or user.get("is_bot"):
            raise ValueError
        clean_user(user)
        return user
    except (ValueError, TypeError, KeyError, Problem, RecursionError):
        raise Problem("Откройте приложение заново через Telegram.", 401, "auth") from None


class TelegramError(Exception):
    def __init__(self, code, retry=0):
        self.code = code
        self.retry = retry
        super().__init__(f"Telegram {code}")


class Telegram:
    def __init__(self, session, cfg):
        self.session = session
        self.cfg = cfg
        self.base = f"https://api.telegram.org/bot{cfg.token}/"
        self.cover_id = None

    async def call(self, method, **data):
        try:
            payload = {"json": data}
            if isinstance(data.get("photo"), bytes):
                form = aiohttp.FormData()
                photo = data.pop("photo")
                for k, v in data.items():
                    form.add_field(k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
                form.add_field("photo", photo, filename="LUCIANO_Casino.jpg", content_type="image/jpeg")
                payload = {"data": form}
            async with self.session.post(
                self.base + method,
                **payload,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=37 if method == "getUpdates" else 12),
            ) as response:
                result = await response.json(content_type=None)
                if not result.get("ok"):
                    raise TelegramError(
                        result.get("error_code", response.status),
                        result.get("parameters", {}).get("retry_after", 0),
                    )
                return result["result"]
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, AttributeError):
            raise TelegramError(0) from None

    async def message(self, uid, text, cover=False):
        body = {"chat_id": uid, "text": text}
        if self.cfg.url:
            body["reply_markup"] = {
                "inline_keyboard": [[{"text": "Открыть рулетку", "web_app": {"url": self.cfg.url}}]]
            }
        if cover:
            try:
                photo = self.cover_id or Path(__file__).with_name("LUCIANO_Casino.jpg").read_bytes()
                result = await self.call(
                    "sendPhoto", chat_id=uid, photo=photo, caption=text, reply_markup=body["reply_markup"]
                )
                if result.get("photo"):
                    self.cover_id = result["photo"][-1]["file_id"]
                return result
            except OSError:
                log.warning("Не удалось прочитать обложку. Отправляю текст.")
            except TelegramError as err:
                if err.code != 400:
                    raise
                self.cover_id = None
        return await self.call("sendMessage", **body)

    async def setup(self):
        if not self.cfg.url:
            return
        await self.call(
            "setChatMenuButton",
            menu_button={"type": "web_app", "text": "Казино", "web_app": {"url": self.cfg.url}},
        )
        await self.call(
            "setMyCommands",
            commands=[
                {"command": "start", "description": "Открыть LUCIANO Casino"},
                {"command": "help", "description": "Правила и мой ID"},
            ],
        )

    async def update(self, db, update):
        msg = update.get("message", {})
        actor = msg.get("from", {})
        chat = msg.get("chat", {})
        text = msg.get("text", "").strip()
        if (
            not text
            or actor.get("is_bot")
            or chat.get("type") != "private"
            or not actor.get("id")
            or actor.get("id") != chat.get("id")
        ):
            return
        cmd = text.split()[0].split("@")[0].lower()
        uid = actor["id"]
        if cmd not in ("/start", "/help", "/menu", "/admin"):
            return
        if cmd == "/admin" and uid != self.cfg.owner:
            return
        await db.register(actor)
        if not self.cfg.url:
            note = (
                "В Railway создайте публичный домен сервиса, задайте WEBAPP_URL и перезапустите сервис."
                if uid == self.cfg.owner
                else "Приложение готовится к запуску."
            )
            return await self.message(uid, note)
        body = (
            "♛  LUCIANO  ·  CASINO\n\n"
            "За каждые 3 подтверждённые покупки вы получаете 1 прокрут. "
            "На колесе 9 призов, пустых секторов нет.\n\n"
            "Шансы указаны в правилах. Код выигрыша хранится в разделе «Мои призы».\n\n"
            f"Ваш ID  ·  {uid}"
        )
        if uid == self.cfg.owner:
            body += "\n\nДля выдачи прокрутов откройте «Админку» и выберите участника."
        await self.message(uid, body, cover=cmd == "/start")


async def poll(db, tg):
    """Только один получатель getUpdates на токен в этой PostgreSQL."""
    while True:
        try:
            async with db.pool.connection() as c:
                got = await one(c, "SELECT pg_try_advisory_lock(%s) AS ok", db.bot_id)
                if not got["ok"]:
                    await asyncio.sleep(5)
                    continue
                try:
                    info = await tg.call("getWebhookInfo")
                    if info.get("url"):
                        log.error("У бота уже есть webhook. Нужен отдельный бот без webhook.")
                        await asyncio.sleep(40)
                        continue
                    try:
                        await tg.setup()
                    except TelegramError as err:
                        log.warning("Кнопка меню недоступна (%s). Используйте /start.", err.code)
                    offset = (await one(c, "SELECT cursor_id FROM polling WHERE id=1"))["cursor_id"]
                    while True:
                        rows = await tg.call(
                            "getUpdates", offset=offset, timeout=25, allowed_updates=["message"]
                        )
                        if not rows:
                            await c.execute("SELECT 1")
                        for u in rows:
                            try:
                                await tg.update(db, u)
                            except TelegramError as err:
                                if err.code not in (400, 403):
                                    raise
                                log.info("Не доставлен ответ Telegram (%s).", err.code)
                            offset = u["update_id"] + 1
                            await c.execute("UPDATE polling SET cursor_id=%s WHERE id=1", (offset,))
                finally:
                    if not c.closed:
                        await c.execute("SELECT pg_advisory_unlock(%s)", (db.bot_id,))
        except TelegramError as err:
            log.warning("Telegram %s. При 409 оставьте один сервис с токеном нового бота.", err.code)
            await asyncio.sleep(max(5, err.retry))
        except Exception as err:
            log.warning("Повторное подключение бота (%s).", type(err).__name__)
            await asyncio.sleep(5)


async def notifications(db, tg):
    """Доставка уведомлений независима от транзакции выдачи."""
    while True:
        try:
            async with db.pool.connection() as c:
                item = await one(
                    c,
                    """UPDATE notices SET attempts=attempts+1,wake=%s WHERE id=(
                    SELECT id FROM notices WHERE wake<=%s AND attempts<6 ORDER BY id
                    LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *""",
                    ms() + 60000,
                    ms(),
                )
            if not item:
                await asyncio.sleep(3)
                continue
            delay = 0
            try:
                await tg.message(item["uid"], item["body"])
            except TelegramError as err:
                if err.code not in (400, 403):
                    delay = max(err.retry, 5 * 2 ** item["attempts"])
                log.warning("Уведомление Telegram %s. Баланс сохранён.", err.code)
            async with db.pool.connection() as c:
                if delay:
                    await c.execute(
                        "UPDATE notices SET wake=%s WHERE id=%s", (ms() + 1000 * delay, item["id"])
                    )
                else:
                    await c.execute("DELETE FROM notices WHERE id=%s", (item["id"],))
            await asyncio.sleep(0.1)
        except Exception as err:
            log.warning("Повтор очереди уведомлений (%s).", type(err).__name__)
            await asyncio.sleep(5)


def http_app(cfg, db, username):
    instance = web.Application(client_max_size=20480)
    page = (ROOT / "index.html").read_text(encoding="utf-8").replace("__BOT__", username)
    calls = {}

    async def index(request):
        return web.Response(
            text=page,
            content_type="text/html",
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org https://telegram.org",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            },
        )

    async def asset(request):
        path = VALID_FILES.get(request.match_info["path"])
        if not path:
            raise web.HTTPNotFound()
        return web.FileResponse(
            path, headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
        )

    async def health(request):
        try:
            async with db.pool.connection(timeout=2) as c:
                await one(c, "SELECT 1")
            return web.json_response({"ok": True, "domain": bool(cfg.url)})
        except Exception:
            return web.json_response({"ok": False}, status=503)

    async def api(request):
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        try:
            if request.content_type != "application/json":
                raise Problem("Нужен JSON.", 415)
            try:
                data = await request.json()
                if type(data) is not dict:
                    raise ValueError
            except (ValueError, RecursionError, UnicodeError):
                raise Problem("Проверьте запрос.") from None
            user = verify(data.pop("init", None), cfg.token)
            t = time.monotonic()
            if len(calls) > 8192:
                for k in list(calls):
                    if not calls[k] or calls[k][-1] < t - 60:
                        del calls[k]
            recent = calls.setdefault(user["id"], deque())
            while recent and recent[0] < t - 10:
                recent.popleft()
            if len(recent) >= 60:
                raise Problem("Подождите несколько секунд.", 429)
            recent.append(t)
            action = request.match_info["action"]
            result = await db.handle(user, action, data)
            return web.json_response(result, headers=headers)
        except Problem as err:
            return web.json_response(
                {"error": str(err), "reason": err.reason}, status=err.status, headers=headers
            )
        except web.HTTPException:
            raise
        except Exception as err:
            log.error("Ошибка операции (%s).", type(err).__name__)
            return web.json_response(
                {"error": "Сервис временно недоступен. Проверьте историю и обновите экран."},
                status=503,
                headers=headers,
            )

    instance.router.add_get("/", index)
    instance.router.add_get("/health", health)
    instance.router.add_post("/api/{action}", api)
    instance.router.add_get("/{path:.*}", asset)
    return instance


async def start():
    cfg = Config.load()
    session = aiohttp.ClientSession()
    db = None
    try:
        tg = Telegram(session, cfg)
        try:
            me = await tg.call("getMe")
        except TelegramError as err:
            raise RuntimeError(f"Telegram {err.code}. Проверьте BOT_TOKEN и связь с Telegram.") from None
        if not re.fullmatch(r"[A-Za-z0-9_]+", me["username"]):
            raise RuntimeError("Проверьте имя бота.")
        db = Club(cfg.database, me["id"], cfg.owner)
        await db.open()
        app = http_app(cfg, db, me["username"])
    except BaseException:
        if db:
            await db.pool.close()
        await session.close()
        raise

    async def workers(app):
        tasks = [asyncio.create_task(poll(db, tg))]
        if cfg.url:
            tasks.append(asyncio.create_task(notifications(db, tg)))
            log.info("LUCIANO Casino запущен. @%s · %s", me["username"], cfg.url)
        else:
            log.warning(
                "Нет домена. Создайте домен сервиса Railway и перезапустите его или задайте WEBAPP_URL."
            )
        try:
            yield
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await db.pool.close()
            await session.close()

    app.cleanup_ctx.append(workers)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        web.run_app(start(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")), access_log=None)
    except RuntimeError as ex:
        raise SystemExit(str(ex)) from None
    except Exception as ex:
        raise SystemExit(
            f"Ошибка запуска {type(ex).__name__}. Проверьте переменные, порт и права PostgreSQL."
        ) from None
