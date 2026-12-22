import httpx
from app.config import settings
async def search(query):
    if not settings.notion_token: raise RuntimeError("NOTION_TOKEN is not configured")
    h={"Authorization":f"Bearer {settings.notion_token}","Notion-Version":"2022-06-28"}
    async with httpx.AsyncClient(timeout=25) as c:
        r=await c.post("https://api.notion.com/v1/search",headers=h,json={"query":query,"page_size":20}); r.raise_for_status()
        return [{"id":x["id"],"url":x.get("url"),"object":x.get("object")} for x in r.json().get("results",[])]
