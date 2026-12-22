from openai import AsyncOpenAI
from app.config import settings

async def complete(messages):
    if not settings.deepseek_api_key:
        raise RuntimeError("DEEPSEEK_API_KEY is not configured")
    client=AsyncOpenAI(api_key=settings.deepseek_api_key,base_url=settings.deepseek_base_url)
    result=await client.chat.completions.create(model=settings.deepseek_model,messages=messages)
    return result.choices[0].message.content or ""
