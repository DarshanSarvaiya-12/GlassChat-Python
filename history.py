from datetime import datetime, timezone
from db import chats

MAX = 10


async def get(phone):
    doc = await chats.find_one({"_id": phone})
    return doc["messages"] if doc else []


async def add(phone, role, content):
    msgs = await get(phone)
    msgs.append({"role": role, "content": content})
    msgs = msgs[-MAX:]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    await chats.update_one(
        {"_id": phone},
        {"$set": {"messages": msgs, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )