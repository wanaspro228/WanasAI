import httpx,base64
from app.config import settings
API="https://api.github.com"
def allowed(repo): return repo.lower() in settings.allowed_repos
async def read_file(repo,path,ref="main"):
    if not allowed(repo): raise PermissionError("Repository is not allow-listed")
    if not settings.github_token: raise RuntimeError("GITHUB_TOKEN is not configured")
    h={"Authorization":f"Bearer {settings.github_token}","Accept":"application/vnd.github+json"}
    async with httpx.AsyncClient(timeout=25) as c:
        r=await c.get(f"{API}/repos/{repo}/contents/{path}",params={"ref":ref},headers=h); r.raise_for_status()
        return base64.b64decode(r.json()["content"]).decode("utf-8")
async def create_file(repo,path,content,message,branch="develop"):
    if not allowed(repo): raise PermissionError("Repository is not allow-listed")
    if not settings.github_token: raise RuntimeError("GITHUB_TOKEN is not configured")
    h={"Authorization":f"Bearer {settings.github_token}","Accept":"application/vnd.github+json"}
    url=f"{API}/repos/{repo}/contents/{path}"
    async with httpx.AsyncClient(timeout=25) as c:
        current=await c.get(url,params={"ref":branch},headers=h)
        if current.status_code==200:
            body={"message":message,"content":base64.b64encode(content.encode()).decode(),"branch":branch,"sha":current.json()["sha"]}
        elif current.status_code==404:
            body={"message":message,"content":base64.b64encode(content.encode()).decode(),"branch":branch}
        else:
            current.raise_for_status()
        r=await c.put(url,json=body,headers=h); r.raise_for_status(); return r.json()
