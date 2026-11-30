orders = {}


def get_order(phone):
    o = orders.get(phone)
    if not o or o["status"] == "confirmed":
        o = {"phone": phone, "name": None, "address": None, "payment": None,
             "items": [], "status": "draft", "bill_turn": None}
        orders[phone] = o
    return o


def missing(o):
    m = []
    if not o["items"]:
        m.append("items")
    for k in ("name", "address", "payment"):
        if not o[k]:
            m.append(k)
    return m


def summary(phone):
    o = get_order(phone)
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