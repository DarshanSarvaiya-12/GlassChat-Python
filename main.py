import os
import httpx
from fastapi import FastAPI, Request, Response

app = FastAPI()

TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_ID = os.getenv("PHONE_NUMBER_ID")
VERIFY = os.getenv("VERIFY_TOKEN")


@app.get("/")
def home():
    return {"status": "GlassChat running"}


# Meta calls this once to check your server
@app.get("/webhook")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == VERIFY:
        return Response(content=p.get("hub.challenge"), media_type="text/plain")
    return Response(status_code=403)


# Meta sends every customer message here
@app.post("/webhook")
async def receive(request: Request):
    data = await request.json()
    print("GOT:", data)
    try:
        msg = data["entry"][0]["changes"][0]["value"]["messages"][0]
        sender = msg["from"]
        text = msg["text"]["body"]
        await send_message(sender, "You said: " + text)
    except (KeyError, IndexError):
        pass  # not a text message, ignore
    return {"ok": True}


# Sends a reply through WhatsApp
async def send_message(to, text):
    url = f"https://graph.facebook.com/v21.0/{PHONE_ID}/messages"
    headers = {"Authorization": f"Bearer {TOKEN}"}
    body = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text},
    }
    async with httpx.AsyncClient() as client:
        r = await client.post(url, headers=headers, json=body)
        print("SEND:", r.status_code, r.text)