MAX = 10
chats = {}


def add(phone, role, content):
    msgs = chats.setdefault(phone, [])
    msgs.append({"role": role, "content": content})
    del msgs[:-MAX]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)


def get(phone):
    return chats.get(phone, [])