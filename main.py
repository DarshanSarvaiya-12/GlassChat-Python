import os
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, BackgroundTasks
from pymongo.errors import DuplicateKeyError
import history
from ai import ask_mira
from db import init_db, seen
from whatsapp import send_message

VERIFY = os.getenv("VERIFY_TOKEN")


@asynccontextmanager
async def lifespan(app):
    await init_db()
    yield


app = FastAPI(lifespan=lifespan)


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
    data = await request.json()
    try:
        msg = data["entry"][0]["changes"][0]["value"]["messages"][0]
    except (KeyError, IndexError):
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

    bg.add_task(handle, sender, msg["text"]["body"], msg["id"])
    return {"ok": True}


async def handle(sender, text, msg_id):
    await history.add(sender, "user", text)
    try:
        reply = await ask_mira(await history.get(sender), {"phone": sender, "turn": msg_id})
    except Exception as e:
        print("AI ERROR:", e)
        await send_message(sender, "Please thodi der baad try karein.")
        return
    await history.add(sender, "assistant", reply)
    await send_message(sender, reply)