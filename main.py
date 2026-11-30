import os
from fastapi import FastAPI, Request, Response, BackgroundTasks
import history
from ai import ask_mira
from whatsapp import send_message

app = FastAPI()
VERIFY = os.getenv("VERIFY_TOKEN")
seen_ids = set()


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

    # ignore duplicates (Meta retries)
    if msg["id"] in seen_ids:
        return {"ok": True}
    seen_ids.add(msg["id"])
    if len(seen_ids) > 1000:
        seen_ids.clear()

    sender = msg["from"]
    if msg.get("type") != "text":
        bg.add_task(send_message, sender, "Please text message bhejiye.")
        return {"ok": True}

    bg.add_task(handle, sender, msg["text"]["body"], msg["id"])
    return {"ok": True}


async def handle(sender, text, msg_id):
    history.add(sender, "user", text)
    try:
        reply = await ask_mira(history.get(sender), {"phone": sender, "turn": msg_id})
    except Exception as e:
        print("AI ERROR:", e)
        await send_message(sender, "Please thodi der baad try karein.")
        return
    history.add(sender, "assistant", reply)
    await send_message(sender, reply)