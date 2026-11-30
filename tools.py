from shop_data import PRODUCTS, SIZES, SHOP, get_product
from orders import get_order, summary, missing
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
]


def _num(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def find_products(colour=None, size=None, min_price=None, max_price=None, style=None):
    lo, hi = _num(min_price), _num(max_price)
    out = []
    for p in PRODUCTS:
        if colour and p["colour"] != colour.lower().strip():
            continue
        if size and p["stock"].get(size.upper().strip(), 0) <= 0:
            continue
        if lo and p["price"] < lo:
            continue
        if hi and p["price"] > hi:
            continue
        if style and style.lower().strip() not in p["name"].lower():
            continue
        out.append({
            "code": p["code"], "name": p["name"], "colour": p["colour"],
            "price": p["price"],
            "sizes_in_stock": [s for s, n in p["stock"].items() if n > 0],
        })
    return {"count": len(out), "products": out[:5]}


def add_item(ctx, code, size, qty=1):
    p = get_product(code)
    if not p:
        return {"error": "Unknown product code"}
    size = size.upper().strip()
    qty = _num(qty) or 0
    if size not in SIZES or qty < 1:
        return {"error": "Invalid size or quantity"}
    o = get_order(ctx["phone"])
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
    return {"ok": True, "order": summary(ctx["phone"])}


def remove_item(ctx, code, size):
    o = get_order(ctx["phone"])
    before = len(o["items"])
    o["items"] = [i for i in o["items"]
                  if not (i["code"] == code.upper().strip() and i["size"] == size.upper().strip())]
    o["status"] = "draft"
    if len(o["items"]) == before:
        return {"error": "That item is not in the order"}
    return {"ok": True, "order": summary(ctx["phone"])}


def set_details(ctx, name=None, address=None, payment=None):
    o = get_order(ctx["phone"])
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
    return {"ok": True, "order": summary(ctx["phone"])}


async def send_bill(ctx):
    o = get_order(ctx["phone"])
    miss = missing(o)
    if miss:
        return {"error": "Cannot send bill yet. Missing: " + ", ".join(miss)}
    await send_message(ctx["phone"], build_bill(o))
    o["status"] = "billed"
    o["bill_turn"] = ctx["turn"]
    return {"ok": True, "note": "Bill already sent to the customer. Do NOT repeat it. Ask the customer to reply YES to confirm."}


def confirm_order(ctx):
    o = get_order(ctx["phone"])
    if o["status"] != "billed":
        return {"error": "Send the bill first"}
    if o["bill_turn"] == ctx["turn"]:
        return {"error": "Wait for the customer to reply YES in a new message"}
    for i in o["items"]:
        get_product(i["code"])["stock"][i["size"]] -= i["qty"]
    o["status"] = "confirmed"
    return {"ok": True, "note": "Order confirmed. Thank the customer."}


async def run_tool(name, args, ctx):
    print("TOOL:", name, args)
    try:
        if name == "find_products":
            return find_products(**args)
        if name == "add_item":
            return add_item(ctx, **args)
        if name == "remove_item":
            return remove_item(ctx, **args)
        if name == "set_details":
            return set_details(ctx, **args)
        if name == "send_bill":
            return await send_bill(ctx)
        if name == "confirm_order":
            return confirm_order(ctx)
    except Exception as e:
        print("TOOL ERROR:", e)
        return {"error": "Tool failed: " + str(e)}
    return {"error": "Unknown tool"}