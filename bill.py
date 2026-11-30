from datetime import datetime
from zoneinfo import ZoneInfo
from shop_data import SHOP, delivery_charge


def build_bill(order):
    lines = [
        "🧾 *Ashirwad Apparels*",
        "*Order Bill*",
        "",
        f"Name : {order['name']}",
        f"Phone : {order['phone']}",
        f"Address : {order['address']}",
        "",
    ]
    subtotal = 0
    for item in order["items"]:
        total = item["price"] * item["qty"]
        subtotal += total
        lines += [
            f"Product : {item['code']}",
            f"Size : {item['size']}",
            f"Price : {item['price']}",
            f"Quantity : {item['qty']}",
            f"Total : {total}",
            "",
        ]
    delivery = delivery_charge(subtotal)
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    lines += [
        f"Subtotal : {subtotal}",
        f"Delivery : {delivery}",
        f"*Grand Total : {subtotal + delivery}*",
        "",
        f"Payment : {order['payment']}",
        f"Delivery time : {SHOP['delivery_days']}",
        "",
        "Order Date : " + now.strftime("%d-%m-%Y"),
        "Order Time : " + now.strftime("%I:%M %p"),
    ]
    return "\n".join(lines)