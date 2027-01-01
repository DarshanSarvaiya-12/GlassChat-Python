import os
import json
import hmac
import hashlib
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, BackgroundTasks
from pymongo.errors import DuplicateKeyError
import history
from admin import is_command, run_command
from ai import ask_mira, summarize, full_summary
from db import init_db, seen
from orders import backfill_orders
from whatsapp import send_message

VERIFY = os.getenv("VERIFY_TOKEN")
APP_SECRET = os.getenv("META_APP_SECRET")  # Meta App Secret, proves a request is really from Meta
OWNER = "".join(ch for ch in (os.getenv("OWNER_PHONE") or "") if ch.isdigit())  # e.g. 919876543210


@asynccontextmanager
async def lifespan(app):
    await init_db()
    await backfill_orders()
    yield


app = FastAPI(lifespan=lifespan)


def signature_ok(raw, header):
    if not APP_SECRET:
        return False
    expected = "sha256=" + hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header or "")


@app.get("/")
def home():
    return {"status": "GlassChat running"}


@app.get("/webhook")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == VERIFY:
        return Response(content=p.get("hub.challenge"), media_type="text/plain")
    return Response(status_code=403)


@app.post("/webhook")
async def receive(request: Request, bg: BackgroundTasks):
    raw = await request.body()
    signed = signature_ok(raw, request.headers.get("X-Hub-Signature-256"))
    if APP_SECRET and not signed:
        print("BAD SIGNATURE: request ignored")
        return Response(status_code=403)

    try:
        data = json.loads(raw)
        msg = data["entry"][0]["changes"][0]["value"]["messages"][0]
    except (ValueError, KeyError, IndexError):
        return {"ok": True}  # status updates etc.

    # ignore duplicates (Meta retries), saved in MongoDB
    try:
        await seen.insert_one({"_id": msg["id"], "created_at": datetime.now(timezone.utc)})
    except DuplicateKeyError:
        return {"ok": True}

    sender = msg["from"]
    if msg.get("type") != "text":
        bg.add_task(send_message, sender, "Please text message bhejiye.")
        return {"ok": True}

    text = msg["text"]["body"]

    # owner commands (PACK, SHIP, DELIVERED...) work only for a signed request from OWNER_PHONE
    if signed and OWNER and sender == OWNER and is_command(text):
        bg.add_task(handle_owner, sender, text)
        return {"ok": True}

    bg.add_task(handle, sender, text, msg["id"])
    return {"ok": True}


async def handle_owner(sender, text):
    try:
        reply = await run_command(text)
    except Exception as e:
        print("ADMIN ERROR:", e)
        reply = "Command failed. Please check Render logs."
    await send_message(sender, reply)


async def handle(sender, text, msg_id):
    if text.strip().lower() == "chat-summary":  # temporary test command, remove before launch
        await send_message(sender, await full_summary(sender))
        return
    await history.add(sender, "user", text)
    try:
        summary, messages = await history.get(sender)
        reply = await ask_mira(messages, {"phone": sender, "turn": msg_id, "summary": summary})
    except Exception as e:
        print("AI ERROR:", e)
        await send_message(sender, "Please thodi der baad try karein.")
        return
    await history.add(sender, "assistant", reply)
    await send_message(sender, reply)
    await history.compact(sender, summarize)  # after the reply is sent, so the customer does not wait