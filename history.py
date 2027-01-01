from datetime import datetime, timezone
from db import chats

# Keep the last 5 exchanges (1 customer message + 1 reply = 1 exchange) word for word.
# Anything older is folded into a short summary.
KEEP_EXCHANGES = 5
MAX = KEEP_EXCHANGES * 2


async def get(phone):
    """Return (summary, messages). messages holds the recent word-for-word part."""
    doc = await chats.find_one({"_id": phone})
    if not doc:
        return "", []
    return doc.get("summary", ""), doc.get("messages", [])


async def add(phone, role, content):
    await chats.update_one(
        {"_id": phone},
        {
            "$push": {"messages": {"role": role, "content": content}},
            "$set": {"updated_at": datetime.now(timezone.utc)},
        },
        upsert=True,
    )


async def compact(phone, summarize):
    """Move old messages into the summary. `summarize(old_summary, dropped)` is an async function."""
    summary, msgs = await get(phone)
    if len(msgs) <= MAX:
        return

    cut = len(msgs) - MAX
    while cut < len(msgs) and msgs[cut]["role"] != "user":  # keep exchanges whole
        cut += 1
    dropped, keep = msgs[:cut], msgs[cut:]
    if not dropped:
        return

    try:
        new_summary = await summarize(summary, dropped)
    except Exception as e:
        # Nothing is lost: the messages stay and will be summarized next time.
        print("SUMMARY ERROR:", e)
        return

    await chats.update_one(
        {"_id": phone},
        {"$set": {"summary": new_summary, "messages": keep,
                  "updated_at": datetime.now(timezone.utc)}},
    )


async def show_summary(phone):
    """Text sent back for the Chat-Summary command."""
    summary, msgs = await get(phone)
    if not summary:
        return (f"No summary yet. Mira makes the summary after 5 exchanges. "
                f"Messages kept now: {len(msgs)}.")
    return f"{summary}\n\n(Recent messages kept word for word: {len(msgs)})"
