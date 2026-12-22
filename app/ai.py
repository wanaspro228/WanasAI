from openai import AsyncOpenAI
from app.config import settings

def client_for(provider=None):
    provider=(provider or settings.ai_provider).lower()
    if provider=="deepseek":
        if not settings.deepseek_api_key: raise RuntimeError("DEEPSEEK_API_KEY is not configured")
        return AsyncOpenAI(api_key=settings.deepseek_api_key,base_url=settings.deepseek_base_url),settings.deepseek_model
    if provider=="openai":
        if not settings.openai_api_key: raise RuntimeError("OPENAI_API_KEY is not configured")
        return AsyncOpenAI(api_key=settings.openai_api_key),settings.openai_model
    raise ValueError("Unknown provider: use deepseek or openai")
async def complete(messages, provider=None):
    client,model=client_for(provider)
    result=await client.chat.completions.create(model=model,messages=messages)
    return result.choices[0].message.content or ""
