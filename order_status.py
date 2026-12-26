from datetime import timezone
from zoneinfo import ZoneInfo
from db import orders as orders_col
from orders import missing
from shop_data import SHOP, delivery_charge

IST = ZoneInfo("Asia/Kolkata")
STAGES = [("confirmed", "Confirmed"), ("packed", "Packed"),
          ("shipped", "Shipped"), ("delivered", "Delivered")]


def label(o):
    return f"ORD-{o['order_no']}"


def fmt(dt):
    if not dt:
        return ""
    if dt.tzinfo is None:  # MongoDB gives UTC times without a timezone
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).strftime("%d-%m-%Y %I:%M %p")


def total(o):
    sub = sum(i["price"] * i["qty"] for i in o["items"])
    return sub + delivery_charge(sub)


def tick(done):
    return "✅" if done else "⬜"


def items_text(o, price=True):
    parts = []
    for i in o["items"]:
        s = f"{i['code']} {i['size']} x{i['qty']}"
        if price:
            s += f" @ {i['price']}"
        parts.append(s)
    return ", ".join(parts) or "none"


def open_block(o):
    """Checklist for the order the customer is building right now."""
    miss = missing(o)
    billed = o["status"] == "billed"
    billed_at = fmt((o.get("times") or {}).get("billed"))
    lines = [
        "CURRENT ORDER (not confirmed yet):",
        f"{tick('items' not in miss)} Items: {items_text(o)}",
        f"{tick(bool(o['name']))} Name: {o['name'] or '-'}",
        f"{tick(bool(o['address']))} Address: {o['address'] or '-'}",
        f"{tick(bool(o['payment']))} Payment: {o['payment'] or '-'}",
        f"{tick(billed)} Bill sent" + (f": {billed_at}" if billed and billed_at else ""),
        "⬜ Customer confirmation (YES): pending",
    ]
    if "items" in miss:
        nxt = "Help the customer choose a T-shirt (use find_products), then call add_item."
    elif miss:
        nxt = f"Ask the customer for their {miss[0]} (one question only), then save it with set_details."
    elif not billed:
        nxt = "Everything is collected. Call send_bill now."
    else:
        nxt = ("Bill was sent. Wait for the customer to say YES in a new message, then call confirm_order. "
               "If they want a change, edit the order and call send_bill again.")
    lines.append("NEXT STEP: " + nxt)
    return "\n".join(lines)


def order_block(o):
    """Checklist for a confirmed order (confirmed, packed, shipped, delivered, cancelled)."""
    t = o.get("times") or {}
    st = o["status"]
    head = f"{label(o)} | {st.upper()} | Total {total(o)} | {o.get('payment') or '-'} | {items_text(o, False)}"
    if st == "cancelled":
        return head + f"\n  Cancelled: {fmt(t.get('cancelled'))}"
    if st == "delivered":
        return head + f"\n  Delivered: {fmt(t.get('delivered'))}"
    lines = [head]
    for key, name in STAGES:
        when = t.get(key)
        line = f"  {tick(bool(when))} {name}" + (f": {fmt(when)}" if when else "")
        if key == "shipped" and when and o.get("tracking"):
            line += f" (Tracking: {o['tracking']})"
        lines.append(line)
    return "\n".join(lines)


async def past_block(phone, limit=3):
    docs = await (orders_col
                  .find({"phone": phone, "order_no": {"$exists": True}})
                  .sort("order_no", -1).limit(limit).to_list())
    if not docs:
        return ""
    return ("PAST ORDERS (newest first):\n"
            + "\n".join(order_block(o) for o in docs)
            + f"\nDelivery time: {SHOP['delivery_days']} after confirmation.")


async def build_status(o, phone):
    parts = ["ORDER STATUS (saved by the system, the only truth about this customer's orders):",
             open_block(o)]
    past = await past_block(phone)
    if past:
        parts.append(past)
    return "\n\n".join(parts)