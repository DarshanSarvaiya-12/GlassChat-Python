from datetime import datetime, timezone
from db import orders


def now():
    return datetime.now(timezone.utc)


async def get_order(phone):
    o = await orders.find_one({"phone": phone, "status": {"$in": ["draft", "billed"]}})
    if not o:
        o = {"phone": phone, "name": None, "address": None, "payment": None,
             "items": [], "status": "draft", "bill_turn": None, "created_at": now()}
        await orders.insert_one(o)  # adds _id to o
    return o


async def save_order(o):
    o["updated_at"] = now()
    await orders.replace_one({"_id": o["_id"]}, o)


def missing(o):
    m = []
    if not o["items"]:
        m.append("items")
    for k in ("name", "address", "payment"):
        if not o[k]:
            m.append(k)
    return m


def summary(o):
    items = ", ".join(
        f"{i['code']} {i['size']} x{i['qty']} @ {i['price']}" for i in o["items"]
    ) or "none"
    return (
        "CURRENT ORDER (saved by system):\n"
        f"Items: {items}\n"
        f"Name: {o['name'] or '-'}\n"
        f"Address: {o['address'] or '-'}\n"
        f"Payment: {o['payment'] or '-'}\n"
        f"Status: {o['status']}\n"
        f"Still missing: {', '.join(missing(o)) or 'nothing'}"
    )