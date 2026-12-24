"""Покупки, прокруты и призы. Все изменения выполняются внутри транзакции."""

import re
import secrets
import time
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
PAGE = 10
PROFILE = """u.uid,u.name,u.username,u.total,u.issued,u.balance,u.v,
   (SELECT count(*) FROM prizes g WHERE g.uid=u.uid AND g.used=0) AS open"""
PRIZES = ["Скидка " + str(p) + "%" for p in (10, 15, 20, 25, 30, 40, 50)] + [
    "Товар на выбор · 0,5 г",
    "Товар на выбор · 1 г",
]
CHANGES = {"spin", "adjust", "redeem", "odds"}
ACTIONS = CHANGES | {"state", "members", "member", "history", "prizes"}


def ms():
    return time.time_ns() // 1000000


class Problem(Exception):
    def __init__(self, msg, status=400, reason="input"):
        super().__init__(msg)
        self.status, self.reason = status, reason


def check(condition, msg="Проверьте введённые данные."):
    if not condition:
        raise Problem(msg)


def integer(n, lo=0, hi=2**52 - 1):
    check(type(n) is int and lo <= n <= hi)
    return n


def valid_rates(values):
    check(
        isinstance(values, list)
        and len(values) == 9
        and all(type(n) is int and 1 <= n <= 100 for n in values)
        and sum(values) == 100
        and values[7] == 10
        and 5 <= values[8] <= 7,
        "Нужны целые положительные шансы в сумме 100%. Для 0,5 г — 10%, для 1 г — от 5 до 7%.",
    )
    return values


def draw(chances):
    value = secrets.randbelow(100)
    for i, w in enumerate(valid_rates(chances)):
        if value < w:
            return i
        value -= w
    raise RuntimeError("Некорректная таблица шансов")


def ticket_code():
    s = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
    return "LC-" + s[:4] + "-" + s[4:]


def clean_user(user):
    uid = integer(user.get("id"), 1)

    def clean(t, length):
        if not isinstance(t, str):
            return ""
        return "".join(c for c in t if c.isprintable() and c != "\0")[:length].strip()

    name = " ".join(clean(user.get(field), 48) for field in ("first_name", "last_name")).strip()
    return uid, name or "Участник", clean(user.get("username"), 64)


async def one(c, s, *args):
    return await (await c.execute(s, args)).fetchone()


async def many(c, s, *args):
    return await (await c.execute(s, args)).fetchall()


async def upsert(c, user):
    uid, name, username = clean_user(user)
    await c.execute(
        """INSERT INTO people(uid,name,username,updated) VALUES(%s,%s,%s,%s)
    ON CONFLICT(uid) DO UPDATE SET name=excluded.name,username=excluded.username
    WHERE (people.name,people.username) IS DISTINCT FROM (excluded.name,excluded.username)""",
        (uid, name, username, ms()),
    )


async def profile(c, uid, lock=False):
    row = await one(
        c, "SELECT " + PROFILE + " FROM people u WHERE uid=%s" + (" FOR UPDATE OF u" if lock else ""), uid
    )
    if not row:
        raise Problem("Участник не найден. Сначала запустите бота.", 404)
    return row


def verify_version(a, b):
    if integer(a, 1) != b:
        raise Problem("Данные изменились. Обновите экран перед подтверждением.", 409, "stale")


async def audit(c, uid, actor, kind, p=None, code=None, extra=None):
    await c.execute(
        "INSERT INTO events(uid,actor,kind,created,p,code,extra) VALUES(%s,%s,%s,%s,%s,%s,%s)",
        (uid, actor, kind, ms(), p, code, Jsonb(extra) if extra else None),
    )


class Club:
    def __init__(self, url, bot_id, owner):
        self.owner = integer(owner, 1)
        self.bot_id = integer(bot_id, 1)
        self.url = url
        self.schema = sql.Identifier("luciano_club_" + str(bot_id))
        self.pool = AsyncConnectionPool(
            url,
            open=False,
            min_size=1,
            max_size=8,
            timeout=6,
            kwargs={
                "autocommit": True,
                "row_factory": dict_row,
                "connect_timeout": 8,
                "options": "-c statement_timeout=8000 -c lock_timeout=4500",
            },
            configure=self.configure,
            check=AsyncConnectionPool.check_connection,
        )

    async def configure(self, c):
        await c.execute(sql.SQL("SET search_path TO {}").format(self.schema))

    async def open(self):
        async with await psycopg.AsyncConnection.connect(self.url, connect_timeout=8) as c:
            await c.execute("SELECT pg_advisory_xact_lock(%s)", (-self.bot_id,))
            await c.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(self.schema))
            await self.configure(c)
            await c.execute(SCHEMA, prepare=False)
        await self.pool.open(wait=True, timeout=15)

    async def register(self, user):
        async with self.pool.connection() as c:
            await upsert(c, user)

    async def state(self, c, uid):
        rates = await one(c, "SELECT chances,rv FROM rates WHERE id=1")
        return {"me": await profile(c, uid), "admin": uid == self.owner, **rates}

    async def handle(self, user, action, a):
        if action not in ACTIONS:
            raise Problem("Команда не найдена.", 404)
        actor = integer(user.get("id"), 1)
        uid = integer(a.get("uid", actor), 1)
        if actor != self.owner and (
            uid != actor or action in {"members", "member", "adjust", "redeem", "odds"}
        ):
            raise Problem("Доступно только администратору.", 403, "admin")
        if action in {"state", "spin", "odds"}:
            check(uid == actor)
        async with self.pool.connection() as c, c.transaction():
            if action == "state":
                await upsert(c, user)
                return await self.state(c, actor)
            if action not in CHANGES:
                return await self.read(c, uid, action, a)
            try:
                key = UUID(str(a.get("op", "")))
            except ValueError:
                raise Problem("Обновите страницу и повторите действие.") from None
            payload = {"action": action, "data": a}
            reserved = await one(
                c,
                """INSERT INTO requests(actor,key,payload,created) VALUES(%s,%s,%s,%s)
                ON CONFLICT DO NOTHING RETURNING key""",
                actor,
                key,
                Jsonb(payload),
                ms(),
            )
            if not reserved:
                old = await one(
                    c, "SELECT payload,response FROM requests WHERE actor=%s AND key=%s", actor, key
                )
                if old["payload"] != payload:
                    raise Problem("Нужен новый номер операции.", 409)
                # Совпадающий повтор возвращает прежний результат без второго списания.
                result = old["response"]
                if action == "spin":
                    result["state"] = await self.state(c, actor)
                return result
            if action == "odds":
                r = await one(c, "SELECT rv,chances FROM rates WHERE id=1 FOR UPDATE")
                verify_version(a.get("rv"), r["rv"])
                values = valid_rates(a.get("chances"))
                await c.execute("UPDATE rates SET chances=%s,rv=rv+1 WHERE id=1", (values,))
                await audit(c, actor, actor, "odds", extra={"old": r["chances"], "new": values})
                result = await self.state(c, actor)
            else:
                m = await profile(c, uid, lock=True)
                if action == "redeem":
                    result = await self.redeem(c, m, a)
                else:
                    verify_version(a.get("v"), m["v"])
                    if action == "adjust":
                        result = await self.adjust(c, m, a.get("kind"))
                    else:
                        result = await self.spin(c, m, a)
            await c.execute(
                "UPDATE requests SET response=%s WHERE actor=%s AND key=%s", (Jsonb(result), actor, key)
            )
            return result

    async def adjust(self, c, m, kind):
        uid = m["uid"]
        pending = m["total"] - m["issued"] * 3
        if kind == "purchase":
            add, issue = 1, 0
        elif kind == "undo":
            check(pending >= 1, "Нет покупок, которые можно отменить.")
            add, issue = -1, 0
        elif kind == "issue":
            check(pending >= 3, "Для выдачи нужно три подтверждённые покупки.")
            add, issue = 0, 1
        elif kind == "triple":
            check(pending == 0, "Сначала завершите текущую тройку покупок.")
            add, issue = 3, 1
        else:
            raise Problem("Неизвестное действие.")
        await c.execute(
            """UPDATE people SET total=total+%s,issued=issued+%s,balance=balance+%s,
                                v=v+1,updated=%s WHERE uid=%s""",
            (add, issue, issue, ms(), uid),
        )
        await audit(c, uid, self.owner, kind)
        if issue:
            await c.execute(
                "INSERT INTO notices(uid,body) VALUES(%s,%s)",
                (
                    uid,
                    "LUCIANO · CASINO\n\nЗа 3 покупки начислен 1 прокрут. Откройте рулетку, чтобы получить подарок.",
                ),
            )
        return {"player": await profile(c, uid)}

    async def spin(self, c, m, a):
        uid = m["uid"]
        check(m["balance"] >= 1, "Нет доступных прокрутов.")
        rates = await one(c, "SELECT chances,rv FROM rates WHERE id=1 FOR SHARE")
        verify_version(a.get("rv"), rates["rv"])
        p = draw(rates["chances"])
        for _ in range(6):
            code = ticket_code()
            win = await one(
                c,
                """INSERT INTO prizes(code,uid,p,created,chances,rv)
                        VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(code) DO NOTHING
                        RETURNING uid,p,created AS "when",code,used""",
                code,
                uid,
                p,
                ms(),
                rates["chances"],
                rates["rv"],
            )
            if win:
                break
        else:
            raise Problem("Не удалось создать код. Прокрут сохранён.", 503)
        await c.execute("UPDATE people SET balance=balance-1,v=v+1,updated=%s WHERE uid=%s", (ms(), uid))
        await audit(c, uid, uid, "win", p, code)
        return {"state": await self.state(c, uid), "win": win}

    async def redeem(self, c, m, a):
        uid = m["uid"]
        code = a.get("code")
        check(isinstance(code, str) and re.fullmatch(r"LC-[A-Z2-9]{4}-[A-Z2-9]{4}", code))
        prize = await one(
            c,
            """UPDATE prizes SET used=%s,used_by=%s
              WHERE uid=%s AND code=%s AND used=0 RETURNING p""",
            ms(),
            self.owner,
            uid,
            code,
        )
        if not prize:
            raise Problem("Код уже использован или принадлежит другому участнику.", 409)
        await c.execute("UPDATE people SET v=v+1,updated=%s WHERE uid=%s", (ms(), uid))
        await audit(c, uid, self.owner, "redeem", prize["p"], code)
        return {"ok": True}

    async def read(self, c, uid, action, a):
        if action == "member":
            return {"player": await profile(c, uid)}
        limit = PAGE + 1
        skip = integer(a.get("page", 0), 0, 1_000_000) * PAGE
        out = {}
        if action == "history":
            rows = await many(
                c,
                """SELECT kind,p,code,created AS "when" FROM events
                WHERE uid=%s AND kind!='odds' ORDER BY seq DESC LIMIT %s OFFSET %s""",
                uid,
                limit,
                skip,
            )
        elif action == "prizes":
            cond = "used>0" if a.get("used") is True else "used=0"
            rows = await many(
                c,
                'SELECT uid,p,code,created AS "when",used FROM prizes WHERE uid=%s AND '
                + cond
                + " ORDER BY seq DESC LIMIT %s OFFSET %s",
                uid,
                limit,
                skip,
            )
        else:
            q = a.get("q", "")
            check(type(q) is str and len(q) <= 80 and "\0" not in q)
            q = q.strip().lstrip("@")
            conditions = ["true"]
            args = []
            if q:
                conditions.append("""(strpos(lower(u.name),lower(%s))>0 OR strpos(lower(u.username),lower(%s))>0
                  OR strpos(u.uid::text,%s)>0 OR u.uid IN
                  (SELECT uid FROM prizes WHERE replace(code,'-','')=%s))""")
                args.extend([q, q, q, q.upper().replace("-", "")])
            if a.get("ready") is True:
                conditions.append("u.total-3*u.issued>=3")
            rows = await many(
                c,
                "SELECT "
                + PROFILE
                + " FROM people u WHERE "
                + " AND ".join(conditions)
                + " ORDER BY u.updated DESC,u.uid DESC LIMIT %s OFFSET %s",
                *args,
                limit,
                skip,
            )
            out["stats"] = await one(
                c,
                """SELECT count(*) AS members,
                count(*) FILTER(WHERE total-issued*3>=3) AS ready,
                (SELECT count(*) FROM prizes) AS draws,(SELECT count(*) FROM prizes WHERE used=0) AS open
                FROM people""",
            )
        return {**out, "items": rows[:PAGE], "more": len(rows) > PAGE}
