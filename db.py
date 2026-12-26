import os
from pymongo import AsyncMongoClient
from shop_data import PRODUCTS

client = AsyncMongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("MONGODB_DB", "glasschat")]

products = db["products"]
orders = db["orders"]
chats = db["chats"]
seen = db["seen_messages"]
counters = db["counters"]


async def init_db():
    await products.create_index("code", unique=True)
    await orders.create_index([("phone", 1), ("status", 1)])
    await orders.create_index(
        "order_no",
        unique=True,
        partialFilterExpression={"order_no": {"$exists": True}},
    )
    await seen.create_index("created_at", expireAfterSeconds=86400)
    if await products.count_documents({}) == 0:
        await products.insert_many([dict(p) for p in PRODUCTS])
        print("Seeded products")