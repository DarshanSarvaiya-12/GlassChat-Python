SHOP = {
    "name": "Ashirwad Apparels",
    "delivery_days": "5-7 days",
    "payments": ["COD", "UPI"],
    "free_delivery_above": 1000,
    "delivery_charge": 60,
    "return_policy": (
        "Return is possible, but you must record a video while "
        "opening the parcel. Without the opening video, return is not accepted."
    ),
}

SIZES = ["L", "XL", "XXL"]

# Sample products. Change names, prices and stock as you like.
PRODUCTS = [
    {"code": "TS01", "name": "Round Neck Cotton T-Shirt", "colour": "red",    "price": 399},
    {"code": "TS02", "name": "Round Neck Cotton T-Shirt", "colour": "white",  "price": 399},
    {"code": "TS03", "name": "Round Neck Cotton T-Shirt", "colour": "maroon", "price": 449},
    {"code": "TS04", "name": "Round Neck Cotton T-Shirt", "colour": "red",    "price": 449},
    {"code": "TS05", "name": "Polo Cotton T-Shirt",       "colour": "white",  "price": 499},
    {"code": "TS06", "name": "Polo Cotton T-Shirt",       "colour": "maroon", "price": 499},
    {"code": "TS07", "name": "Polo Cotton T-Shirt",       "colour": "red",    "price": 549},
    {"code": "TS08", "name": "Polo Cotton T-Shirt",       "colour": "white",  "price": 549},
    {"code": "TS09", "name": "Premium Cotton T-Shirt",    "colour": "maroon", "price": 549},
    {"code": "TS10", "name": "Premium Cotton T-Shirt",    "colour": "red",    "price": 599},
    {"code": "TS11", "name": "Premium Cotton T-Shirt",    "colour": "white",  "price": 599},
    {"code": "TS12", "name": "Premium Cotton T-Shirt",    "colour": "maroon", "price": 599},
]

# Every product has 5 pieces in every size (sample)
for p in PRODUCTS:
    p["stock"] = {size: 5 for size in SIZES}


def get_product(code):
    code = code.upper().strip()
    for p in PRODUCTS:
        if p["code"] == code:
            return p
    return None


def find_products(colour=None, size=None):
    result = []
    for p in PRODUCTS:
        if colour and p["colour"] != colour.lower().strip():
            continue
        if size and p["stock"].get(size.upper().strip(), 0) <= 0:
            continue
        result.append(p)
    return result


def delivery_charge(subtotal):
    if subtotal >= SHOP["free_delivery_above"]:
        return 0
    return SHOP["delivery_charge"]