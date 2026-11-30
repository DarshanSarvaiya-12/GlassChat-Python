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
        max_tokens=300,
        timeout=60,
    )
    return r.choices[0].message.content.strip()