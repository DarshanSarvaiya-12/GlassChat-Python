import os
import json
from openai import AsyncOpenAI
from prompts import SYSTEM_PROMPT
from orders import get_order
from db import orders as orders_col
import history
from order_status import build_status
from tools import TOOLS, run_tool

client = AsyncOpenAI(
    api_key=os.getenv("JLAB_AI_API_KEY"),
    base_url=os.getenv("JLAB_AI_BASE_URL"),
)
MODEL = os.getenv("JLAB_AI_MODEL")


SUMMARY_PROMPT = """You write a short summary of a WhatsApp chat between Mira (a T-shirt shop sales assistant) and a customer.

Rules:
- Plain text only. No asterisks, no markdown, no bullet symbols, no headings.
- Write a short story in order: who the customer is, what they asked for first, what they changed, what they ordered, and what is still open.
- Take name, address, items, payment and order number from the ORDER FACTS block. It comes from the database and is always correct.
- Leave out anything that was not said and is not in ORDER FACTS. Never write "not mentioned" or "unknown".
- Do not guess. Skip greetings and small talk.
- Keep it under about 400 words."""


def _facts_text(o):
    if not o:
        return "ORDER FACTS: no order yet."
    items = ", ".join(f"{i['code']} {i['size']} x{i['qty']}" for i in o.get("items", [])) or "none"
    lines = [
        f"Name: {o.get('name') or 'not given'}",
        f"Address: {o.get('address') or 'not given'}",
        f"Items: {items}",
        f"Payment: {o.get('payment') or 'not given'}",
        f"Order number: {o.get('order_no') or 'none yet'}",
        f"Order status: {o.get('status')}",
    ]
    return "ORDER FACTS (from the database):\n" + "\n".join(lines)


async def _latest_order(phone):
    return await orders_col.find_one({"phone": phone}, sort=[("created_at", -1)])


async def _write_summary(phone, old_summary, messages):
    text = "\n".join(f"{m['role']}: {m['content']}" for m in messages)
    prompt = (f"{_facts_text(await _latest_order(phone))}\n\n"
              f"Earlier summary:\n{old_summary or 'none'}\n\n"
              f"Chat messages:\n{text}")
    r = await client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": SUMMARY_PROMPT},
                  {"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=600,
        timeout=60,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    out = (r.choices[0].message.content or "").strip()
    if not out:
        raise ValueError("Empty summary from model")
    return out


async def summarize(phone, old_summary, dropped):
    """Rolling summary: fold messages that left the 5-exchange window into the summary."""
    return await _write_summary(phone, old_summary, dropped)


async def full_summary(phone):
    """Test command: a summary of the whole chat right now (not saved)."""
    summary, msgs = await history.get(phone)
    if not summary and not msgs:
        return "No chat yet."
    return await _write_summary(phone, summary, msgs)


async def ask_mira(messages, ctx):
    order = await get_order(ctx["phone"])
    # Fixed prompt first, then customer-specific parts (keeps the start cacheable)
    system = SYSTEM_PROMPT + "\n\n" + await build_status(order, ctx["phone"])
    if ctx.get("summary"):
        system += "\n\nEARLIER CHAT SUMMARY (older messages with this customer):\n" + ctx["summary"]
    convo = [{"role": "system", "content": system}] + messages

    for _ in range(5):  # max 5 tool rounds
        r = await client.chat.completions.create(
            model=MODEL,
            messages=convo,
            tools=TOOLS,
            temperature=0.4,
            max_tokens=600,
            timeout=60,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        choice = r.choices[0]
        msg = choice.message
        print("FINISH:", choice.finish_reason, "IN:", r.usage.prompt_tokens, "OUT:", r.usage.completion_tokens)

        if not msg.tool_calls:
            text = (msg.content or "").strip()
            if not text:
                raise ValueError("Empty reply from model")
            return text

        convo.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [{
                "id": tc.id, "type": "function",
                "function": {"name": tc.function.name,
                             "arguments": tc.function.arguments},
            } for tc in msg.tool_calls],
        })
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = await run_tool(tc.function.name, args, ctx)
            convo.append({"role": "tool", "tool_call_id": tc.id,
                          "content": json.dumps(result, ensure_ascii=False)})

    return "Please thodi der baad try karein."