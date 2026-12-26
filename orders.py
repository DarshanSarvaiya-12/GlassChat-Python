from datetime import datetime, timezone
from pymongo import ReturnDocument
from db import orders, counters


def now():
    return datetime.now(timezone.utc)


async def next_order_no():
    c = await counters.find_one_and_update(
        {"_id": "order_no"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return 1000 + c["seq"]


def parse_order_no(text):
    # "ORD-1001", "#1001" and "1001" all become 1001
    digits = "".join(ch for ch in str(text) if ch.isdigit())
    return int(digits) if digits else None


async def backfill_orders():
    # Old confirmed orders (made before order numbers existed) get a number
    cursor = orders.find(
        {"status": "confirmed", "order_no": {"$exists": False}}
    ).sort("created_at", 1)
    async for o in cursor:
        n = await next_order_no()
        t = o.get("confirmed_at") or o.get("updated_at") or o.get("created_at")
        await orders.update_one(
            {"_id": o["_id"]},
            {"$set": {"order_no": n, "times": {"confirmed": t}}},
        )
        print("Backfilled order number", n)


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