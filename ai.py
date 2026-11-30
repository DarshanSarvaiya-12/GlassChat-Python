import os
from openai import AsyncOpenAI
from prompts import SYSTEM_PROMPT

client = AsyncOpenAI(
    api_key=os.getenv("JLAB_AI_API_KEY"),
    base_url=os.getenv("JLAB_AI_BASE_URL"),
)
MODEL = os.getenv("JLAB_AI_MODEL")


async def ask_mira(messages):
    r = await client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}] + messages,
        temperature=0.6,
        max_tokens=600,
        timeout=60,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    choice = r.choices[0]
    print("FINISH:", choice.finish_reason, "TOKENS:", r.usage.completion_tokens)
    text = (choice.message.content or "").strip()
    if not text:
        raise ValueError("Empty reply from model")
    return text