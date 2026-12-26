from db import orders as orders_col
from orders import now, parse_order_no
from order_status import label, total, items_text
from shop_data import SHOP
from whatsapp import send_message

COMMANDS = {"PACK", "SHIP", "DELIVERED", "ORDERS", "INFO", "HELP"}

# command -> (new status, statuses it is allowed from)
FLOW = {
    "PACK": ("packed", ["confirmed"]),
    "SHIP": ("shipped", ["confirmed", "packed"]),
    "DELIVERED": ("delivered", ["shipped"]),
}

HELP_TEXT = (
    "Owner commands:\n"
    "ORDERS - orders waiting to be packed, shipped or delivered\n"
    "INFO 1001 - name, address and items of an order\n"
    "PACK 1001 - mark packed\n"
    "SHIP 1001 DTDC123 - mark shipped (tracking is optional)\n"
    "DELIVERED 1001 - mark delivered"
)


def is_command(text):
    parts = text.strip().split()
    return bool(parts) and parts[0].upper() in COMMANDS


def customer_text(o, status):
    name = label(o)
    if status == "packed":
        return f"📦 Your order {name} is packed and will be shipped soon."
    if status == "shipped":
        track = f"\nTracking: {o['tracking']}" if o.get("tracking") else ""
        return f"🚚 Your order {name} has been shipped.{track}"
    return f"✅ Your order {name} is delivered. Thank you for shopping with {SHOP['name']}!"


async def pending_list():
    docs = await (orders_col
                  .find({"status": {"$in": ["confirmed", "packed", "shipped"]},
                         "order_no": {"$exists": True}})
                  .sort("order_no", 1).limit(20).to_list())
    if not docs:
        return "No pending orders."
    return "\n".join(
        f"{label(o)} | {o['status']} | {o['name']} | {total(o)} | {o['payment']}"
        for o in docs
    )


async def run_command(text):
    parts = text.strip().split(None, 2)
    verb = parts[0].upper()
    if verb == "HELP":
        return HELP_TEXT
    if verb == "ORDERS":
        return await pending_list()

    n = parse_order_no(parts[1]) if len(parts) > 1 else None
    if n is None:
        return f"Order number missing. Example: {verb} 1001"
    o = await orders_col.find_one({"order_no": n})
    if not o:
        return f"ORD-{n} not found."

    if verb == "INFO":
        return (f"{label(o)} | {o['status']}\n"
                f"Name: {o['name']}\nPhone: {o['phone']}\nAddress: {o['address']}\n"
                f"Items: {items_text(o, False)}\n"
                f"Total: {total(o)} ({o['payment']})")

    new_status, allowed = FLOW[verb]
    if o["status"] not in allowed:
        return f"ORD-{n} is '{o['status']}', so {verb} is not possible now."

    t = now()
    sets = {"status": new_status, "updated_at": t, f"times.{new_status}": t}
    if verb == "SHIP":
        if "packed" not in (o.get("times") or {}):
            sets["times.packed"] = t
        note = parts[2].strip() if len(parts) > 2 else None
        if note:
            sets["tracking"] = note
            o["tracking"] = note
    r = await orders_col.update_one(
        {"_id": o["_id"], "status": {"$in": allowed}}, {"$set": sets})
    if r.modified_count != 1:
        return "Could not update, please try again."

    sent = await send_message(o["phone"], customer_text(o, new_status))
    tail = ("Customer notified." if sent else
            "Customer could NOT be notified (WhatsApp 24-hour rule). "
            "Status is saved, and Mira will tell them if they ask.")
    return f"✅ {label(o)} marked {new_status}. {tail}"