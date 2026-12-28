"""Telegram webhook and reminders for the Python Worker."""

import json
from datetime import datetime, timezone, timedelta
import hmac
from workers import WorkerEntrypoint, Response
from js import Object, fetch
from pyodide.ffi import to_js
from dialog import reminder, VOICE_REPLY
from engine import AI_MODEL, Session


def jsobj(obj):
    return to_js(obj, dict_converter=Object.fromEntries)


def now():
    return datetime.now(timezone(timedelta(hours=3)))


class Default(WorkerEntrypoint):
    async def infer(self, system, text, length):
        res = await self.env.AI.run(
            AI_MODEL,
            jsobj(
                {
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": text},
                    ],
                    "temperature": 0.1,
                    "max_tokens": length,
                    "chat_template_kwargs": {"enable_thinking": False},
                }
            ),
        )
        data = res.to_py() if hasattr(res, "to_py") else res
        return data.get("response") or data["choices"][0]["message"]["content"]

    async def send(self, payload):
        r = await fetch(
            "https://api.telegram.org/bot" + self.env.BOT_TOKEN + "/sendMessage",
            jsobj(
                {"method": "POST", "headers": {"content-type": "application/json"}, "body": payload}
            ),
        )
        return r.ok or r.status == 403

    def query(self, sql, *args):
        stmt = self.env.DB.prepare(sql)
        return stmt.bind(*args) if args else stmt

    async def fetch(self, request):
        path = request.url.split("/", 3)[-1]
        if path == "health" and request.method == "GET":
            await self.query("SELECT 1 FROM users LIMIT 1").first()
            return Response("ready")
        if request.method != "POST" or path not in ("telegram", "check"):
            return Response("Not found", status=404)
        secret = getattr(self.env, "WEBHOOK_SECRET", None)
        provided = request.headers.get("X-Telegram-Bot-Api-Secret-Token") or ""
        if not secret or not hmac.compare_digest(provided.encode(), secret.encode()):
            return Response("Forbidden", status=403)
        if path == "check":
            params = json.loads(await request.text())
            if params.get("test") == "ai":
                try:
                    answer = await self.infer(
                        "Ответь кратко по-русски.",
                        "Как называется запас денег на непредвиденные расходы?",
                        140,
                    )
                    return Response("ai-ok" if answer and len(answer.strip()) > 3 else "ai-empty")
                except Exception as exc:
                    return Response("ai-failed-" + type(exc).__name__)
            if params.get("test") == "connection":
                me = await fetch("https://api.telegram.org/bot" + self.env.BOT_TOKEN + "/getMe")
                if not me.ok:
                    return Response("telegram unavailable", status=503)
                # Telegram does not assign id 0 to a user. No message is sent.
                try:
                    for mid in (1, 1, 2):
                        result = await self.receive(
                            {
                                "message": {
                                    "chat": {"id": 0, "type": "private"},
                                    "message_id": mid,
                                    "text": "/start",
                                }
                            },
                            probe=True,
                        )
                        if result.status != 200:
                            return Response("storage error", status=503)
                    row = await self.query(
                        "SELECT version,last_id,pending FROM users WHERE id=0"
                    ).first()
                    return Response(
                        "telegram-and-storage-ok"
                        if row.version == 1 and row.last_id == 2 and not row.pending
                        else "storage error"
                    )
                finally:
                    await self.query("DELETE FROM users WHERE id=0").run()
            s = Session(None, 0)
            out = await s.respond(0, "/start", now().date(), 1, self.infer)
            return Response("ok" if s.saved and out["text"] else "error")
        try:
            return await self.receive(json.loads(await request.text()))
        except Exception:
            return Response("Retry", status=503)

    async def receive(self, update, probe=False):
        m = update.get("message", {})
        if m.get("chat", {}).get("type") != "private":
            return Response("ok")
        uid = str(m["chat"]["id"])
        if (uid == "0") != probe:
            return Response("Forbidden", status=403)
        mid = m["message_id"]
        text = m.get("text")
        record = await self.query("SELECT * FROM users WHERE id=?", uid).first()
        prev = record.last_id if record else 0
        version = record.version if record else -1
        if mid <= prev:
            if mid != prev or not record.pending:
                return Response("ok")
            payload = record.pending
        else:
            s = Session(record.data if record else None, prev)
            if not text or text == "/model":
                msg = (
                    "Облачная версия · Workers AI · Qwen 3.8 27B. Суммы проверяет программа."
                    if text
                    else VOICE_REPLY if "voice" in m else "Пока работаю с текстом. Не присылай реквизиты."
                )
                sent = await self.send(json.dumps({"chat_id": uid, "text": msg}))
                return Response("ok" if sent else "retry", status=200 if sent else 503)
            reply = await s.respond(uid, text, now().date(), mid, self.infer)
            payload = json.dumps(reply, ensure_ascii=False)
            if s.saved is None:
                await self.query("DELETE FROM users WHERE id=? AND version=?", uid, version).run()
                await self.send(payload)
                return Response("ok")
            if record:
                changed = await self.query(
                    "UPDATE users SET data=?,last_id=?,version=version+1,pending=? WHERE id=? AND version=?",
                    s.saved,
                    mid,
                    payload,
                    uid,
                    version,
                ).run()
            else:
                changed = await self.query(
                    "INSERT OR IGNORE INTO users(id,data,last_id,pending) VALUES(?,?,?,?)",
                    uid,
                    s.saved,
                    mid,
                    payload,
                ).run()
            if not changed.meta.changes:
                return Response("Retry", status=503)
        if not probe and not await self.send(payload):
            return Response("Retry", status=503)
        await self.query("UPDATE users SET pending=NULL WHERE id=? AND last_id=?", uid, mid).run()
        return Response("ok")

    async def scheduled(self, controller, env=None, ctx=None):
        clock = now()
        if not 10 <= clock.hour < 21 or not getattr(self.env, "BOT_TOKEN", None):
            return
        if not await self.query("SELECT 1 FROM settings WHERE name='active' AND value='1'").first():
            return
        day = clock.date()
        rows = await self.query(
            "SELECT CAST(id AS TEXT) AS uid,data,version FROM users WHERE json_extract(data,'$.notify')=1 AND coalesce(json_extract(data,'$.sent'),'')<>? AND pending IS NULL ORDER BY id LIMIT 12",
            day.isoformat(),
        ).all()
        for r in rows.results.to_py():
            p = json.loads(r["data"])
            msg = reminder(p, day)
            if msg and await self.send(json.dumps({"chat_id": r["uid"], "text": msg})):
                await self.query(
                    "UPDATE users SET data=json_set(data,'$.sent',?),version=version+1 WHERE id=? AND version=?",
                    day.isoformat(),
                    r["uid"],
                    r["version"],
                ).run()
