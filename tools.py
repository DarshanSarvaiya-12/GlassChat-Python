import re
from shop_data import SIZES, SHOP
from db import products, orders as orders_col
from orders import get_order, save_order, missing, now, next_order_no
from order_status import open_block, order_block, label, total
from bill import build_bill
from whatsapp import send_message


def _tool(name, desc, props, required=()):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props,
                       "required": list(required)}}}


TOOLS = [
    _tool("find_products",
          "Search T-shirts. Use for any product, colour, size, price or availability question. Returns max 5.",
          {"colour": {"type": "string", "enum": ["red", "white", "maroon"]},
           "size": {"type": "string", "enum": SIZES},
           "min_price": {"type": "integer"},
           "max_price": {"type": "integer"},
           "style": {"type": "string", "description": "e.g. polo, round neck, premium"}}),
    _tool("add_item", "Add a T-shirt to the customer's order.",
          {"code": {"type": "string", "description": "Product code like TS03"},
           "size": {"type": "string", "enum": SIZES},
           "qty": {"type": "integer"}},
          ["code", "size", "qty"]),
    _tool("remove_item", "Remove a T-shirt from the order.",
          {"code": {"type": "string"}, "size": {"type": "string", "enum": SIZES}},
          ["code", "size"]),
    _tool("set_details", "Save customer details. Send only the fields that are new.",
          {"name": {"type": "string"}, "address": {"type": "string"},
           "payment": {"type": "string", "enum": ["COD", "UPI"]}}),
    _tool("send_bill", "Send the bill to the customer. Only when no detail is missing.", {}),
    _tool("confirm_order",
          "Confirm the order. Only after the customer says YES to the bill.", {}),
    _tool("track_order",
          "Show the status of a confirmed order. Use when the customer asks where their order is, whether it is packed or shipped, or for an older order.",
          {"order_no": {"type": "integer",
                        "description": "ORD-1001 means 1001. Leave empty for the latest order."}}),
    _tool("cancel_order",
          "Cancel an order. Only after the customer clearly asks to cancel and says YES. Not possible once the order is packed.",
          {"order_no": {"type": "integer",
                        "description": "Leave empty for the current or latest order."}}),
]


def _num(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


async def get_product(code):
    return await products.find_one({"code": str(code).upper().strip()}, {"_id": 0})


async def find_products(colour=None, size=None, min_price=None, max_price=None, style=None):
    q = {}
    if colour:
        q["colour"] = colour.lower().strip()
    if size:
        q[f"stock.{size.upper().strip()}"] = {"$gt": 0}
    price = {}
    if _num(min_price):
        price["$gte"] = _num(min_price)
    if _num(max_price):
        price["$lte"] = _num(max_price)
    if price:
        q["price"] = price
    if style:
        q["name"] = {"$regex": re.escape(style.strip()), "$options": "i"}

    count = await products.count_documents(q)
    docs = await products.find(q, {"_id": 0}).sort("code", 1).limit(5).to_list()
    out = [{
        "code": p["code"], "name": p["name"], "colour": p["colour"],
        "price": p["price"],
        "sizes_in_stock": [s for s, n in p["stock"].items() if n > 0],
    } for p in docs]
    return {"count": count, "products": out}


async def add_item(ctx, code, size, qty=1):
    p = await get_product(code)
    if not p:
        return {"error": "Unknown product code"}
    size = size.upper().strip()
    qty = _num(qty) or 0
    if size not in SIZES or qty < 1:
        return {"error": "Invalid size or quantity"}
    o = await get_order(ctx["phone"])
    in_cart = sum(i["qty"] for i in o["items"]
                  if i["code"] == p["code"] and i["size"] == size)
    if in_cart + qty > p["stock"][size]:
        return {"error": f"Only {p['stock'][size]} pieces in stock for {p['code']} {size}"}
    for i in o["items"]:
        if i["code"] == p["code"] and i["size"] == size:
            i["qty"] += qty
            break
    else:
        o["items"].append({"code": p["code"], "size": size,
                           "price": p["price"], "qty": qty})
    o["status"] = "draft"
    await save_order(o)
    return {"ok": True, "order": open_block(o)}


async def remove_item(ctx, code, size):
    o = await get_order(ctx["phone"])
    before = len(o["items"])
    o["items"] = [i for i in o["items"]
                  if not (i["code"] == code.upper().strip() and i["size"] == size.upper().strip())]
    if len(o["items"]) == before:
        return {"error": "That item is not in the order"}
    o["status"] = "draft"
    await save_order(o)
    return {"ok": True, "order": open_block(o)}


async def set_details(ctx, name=None, address=None, payment=None):
    o = await get_order(ctx["phone"])
    if payment:
        payment = payment.upper().strip()
        if payment not in SHOP["payments"]:
            return {"error": "Payment must be COD or UPI"}
        o["payment"] = payment
    if name:
        o["name"] = name.strip()
    if address:
        o["address"] = address.strip()
    o["status"] = "draft"
    await save_order(o)
    return {"ok": True, "order": open_block(o)}


async def send_bill(ctx):
    o = await get_order(ctx["phone"])
    miss = missing(o)
    if miss:
        return {"error": "Cannot send bill yet. Missing: " + ", ".join(miss)}
    await send_message(ctx["phone"], build_bill(o))
    o["status"] = "billed"
    o["bill_turn"] = ctx["turn"]
    o.setdefault("times", {})["billed"] = now()
    await save_order(o)
    return {"ok": True, "note": "Bill already sent to the customer. Do NOT repeat it. Ask the customer to reply YES to confirm."}


async def confirm_order(ctx):
    o = await get_order(ctx["phone"])
    if o["status"] != "billed":
        return {"error": "Send the bill first"}
    if o["bill_turn"] == ctx["turn"]:
        return {"error": "Wait for the customer to reply YES in a new message"}
    done = []
    for i in o["items"]:
        r = await products.update_one(
            {"code": i["code"], f"stock.{i['size']}": {"$gte": i["qty"]}},
            {"$inc": {f"stock.{i['size']}": -i["qty"]}},
        )
        if r.modified_count != 1:
            for d in done:  # give back stock already taken
                await products.update_one(
                    {"code": d["code"]}, {"$inc": {f"stock.{d['size']}": d["qty"]}})
            o["status"] = "draft"
            await save_order(o)
            return {"error": f"{i['code']} {i['size']} just went out of stock. Tell the customer and ask what to change."}
        done.append(i)
    t = now()
    o["status"] = "confirmed"
    o["confirmed_at"] = t
    o["order_no"] = await next_order_no()
    o.setdefault("times", {})["confirmed"] = t
    await save_order(o)
    await send_message(
        ctx["phone"],
        f"✅ *Order confirmed!*\n\nOrder No : {label(o)}\nTotal : {total(o)} ({o['payment']})\n"
        f"Delivery time : {SHOP['delivery_days']}\n\nAsk me anytime for your order status.",
    )
    return {"ok": True, "note": "Order confirmed and the confirmation with the order number is already sent. Reply with one short friendly line only. Do not repeat the order number or total."}


async def track_order(ctx, order_no=None):
    q = {"phone": ctx["phone"], "order_no": {"$exists": True}}
    n = _num(order_no)
    if n:
        q["order_no"] = n
    o = await orders_col.find_one(q, sort=[("order_no", -1)])
    if not o:
        return {"error": "No confirmed order found for this customer"}
    return {"order": order_block(o), "delivery_time": SHOP["delivery_days"] + " after confirmation"}


async def cancel_order(ctx, order_no=None):
    phone = ctx["phone"]
    n = _num(order_no)
    if n:
        o = await orders_col.find_one({"phone": phone, "order_no": n})
    else:
        o = await orders_col.find_one({"phone": phone, "status": {"$in": ["draft", "billed"]}})
        if not o:
            o = await orders_col.find_one(
                {"phone": phone, "order_no": {"$exists": True}}, sort=[("order_no", -1)])
    if not o:
        return {"error": "No order found to cancel"}
    st = o["status"]
    if st == "cancelled":
        return {"error": "This order is already cancelled"}
    if st in ("packed", "shipped", "delivered"):
        return {"error": f"The order is already {st}, so it cannot be cancelled now. Tell the customer to contact the shop. For returns, the parcel opening video is compulsory."}
    t = now()
    r = await orders_col.update_one(
        {"_id": o["_id"], "status": st},
        {"$set": {"status": "cancelled", "updated_at": t, "times.cancelled": t}})
    if r.modified_count != 1:
        return {"error": "The order just changed. Check the status again."}
    if st == "confirmed":  # stock was taken at confirmation, give it back
        for i in o["items"]:
            await products.update_one(
                {"code": i["code"]}, {"$inc": {f"stock.{i['size']}": i["qty"]}})
    return {"ok": True, "note": "Order cancelled. Tell the customer in one short line."}


async def run_tool(name, args, ctx):
    print("TOOL:", name, args)
    try:
        if name == "find_products":
            return await find_products(**args)
        if name == "add_item":
            return await add_item(ctx, **args)
        if name == "remove_item":
            return await remove_item(ctx, **args)
        if name == "set_details":
            return await set_details(ctx, **args)
        if name == "send_bill":
            return await send_bill(ctx)
        if name == "confirm_order":
            return await confirm_order(ctx)
        if name == "track_order":
            return await track_order(ctx, **args)
        if name == "cancel_order":
            return await cancel_order(ctx, **args)
    except Exception as e:
        print("TOOL ERROR:", e)
        return {"error": "Tool failed: " + str(e)}
    return {"error": "Unknown tool"}