import os
import json
from openai import AsyncOpenAI
from prompts import SYSTEM_PROMPT
from orders import get_order
from order_status import build_status
from tools import TOOLS, run_tool

client = AsyncOpenAI(
    api_key=os.getenv("JLAB_AI_API_KEY"),
    base_url=os.getenv("JLAB_AI_BASE_URL"),
)
MODEL = os.getenv("JLAB_AI_MODEL")


SUMMARY_PROMPT = """Summarize this WhatsApp chat between a T-shirt shop assistant (Mira) and a customer.
Write plain English as short bullet points, at most about 400 words.
Keep: customer name, address, product codes, sizes, quantities, prices, payment choice, order numbers, complaints, questions still open, and the customer's language preference.
Only write facts that were actually said in the chat. Do not guess. Skip greetings and small talk."""


async def summarize(old_summary, dropped):
    text = "\n".join(f"{m['role']}: {m['content']}" for m in dropped)
    prompt = f"Earlier summary:\n{old_summary or 'none'}\n\nNew messages to add:\n{text}"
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