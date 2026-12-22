import base64
from urllib.parse import quote

import httpx

from app.config import settings

API = "https://api.github.com"
API_VERSION = "2022-11-28"


def allowed(repo: str) -> bool:
    return repo.strip().lower() in settings.allowed_repos


def _headers() -> dict[str, str]:
    if not settings.github_token:
        raise RuntimeError("GITHUB_TOKEN is not configured")
    return {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
    }


def _check_repo(repo: str) -> None:
    if not allowed(repo):
        raise PermissionError(
            f"Repository {repo!r} is not allow-listed in GITHUB_ALLOWED_REPOS"
        )


async def _request(method: str, url: str, **kwargs):
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
        response = await client.request(method, url, headers=_headers(), **kwargs)
    if response.status_code >= 400:
        try:
            detail = response.json().get("message", response.text)
        except Exception:
            detail = response.text
        raise RuntimeError(f"GitHub API {response.status_code}: {detail}")
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


async def repository_info(repo: str) -> dict:
    _check_repo(repo)
    return await _request("GET", f"{API}/repos/{repo}")


async def list_contents(repo: str, path: str = "", ref: str = "main") -> list[dict]:
    _check_repo(repo)
    encoded = quote(path.strip("/"), safe="/")
    url = f"{API}/repos/{repo}/contents"
    if encoded:
        url += f"/{encoded}"
    result = await _request("GET", url, params={"ref": ref})
    return result if isinstance(result, list) else [result]


async def read_file(repo: str, path: str, ref: str = "main") -> str:
    _check_repo(repo)
    encoded = quote(path, safe="/")
    result = await _request(
        "GET", f"{API}/repos/{repo}/contents/{encoded}", params={"ref": ref}
    )
    if result.get("type") != "file":
        raise ValueError("Указанный путь не является файлом.")
    raw = result.get("content", "")
    if result.get("encoding") == "base64":
        return base64.b64decode(raw).decode("utf-8", errors="replace")
    return raw


async def search_code(repo: str, query: str, limit: int = 10) -> list[dict]:
    _check_repo(repo)
    result = await _request(
        "GET",
        f"{API}/search/code",
        params={"q": f"{query} repo:{repo}", "per_page": min(max(limit, 1), 30)},
    )
    return result.get("items", [])


async def write_file(
    repo: str, path: str, content: str, message: str, branch: str = "develop"
) -> dict:
    _check_repo(repo)
    encoded = quote(path, safe="/")
    url = f"{API}/repos/{repo}/contents/{encoded}"
    current = None
    try:
        current = await _request("GET", url, params={"ref": branch})
    except RuntimeError as exc:
        if "GitHub API 404" not in str(exc):
            raise
    body = {
        "message": message,
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": branch,
    }
    if current:
        body["sha"] = current["sha"]
    return await _request("PUT", url, json=body)


async def delete_file(
    repo: str, path: str, message: str, branch: str = "develop"
) -> dict:
    _check_repo(repo)
    encoded = quote(path, safe="/")
    url = f"{API}/repos/{repo}/contents/{encoded}"
    current = await _request("GET", url, params={"ref": branch})
    return await _request(
        "DELETE",
        url,
        json={"message": message, "sha": current["sha"], "branch": branch},
    )


async def create_branch(repo: str, branch: str, base: str = "main") -> dict:
    _check_repo(repo)
    source = await _request("GET", f"{API}/repos/{repo}/git/ref/heads/{quote(base, safe='/')}")
    return await _request(
        "POST",
        f"{API}/repos/{repo}/git/refs",
        json={"ref": f"refs/heads/{branch}", "sha": source["object"]["sha"]},
    )


async def list_branches(repo: str, limit: int = 30) -> list[dict]:
    _check_repo(repo)
    return await _request(
        "GET", f"{API}/repos/{repo}/branches", params={"per_page": min(limit, 100)}
    )


async def create_pull_request(
    repo: str, title: str, head: str, base: str = "main", body: str = ""
) -> dict:
    _check_repo(repo)
    return await _request(
        "POST",
        f"{API}/repos/{repo}/pulls",
        json={"title": title, "head": head, "base": base, "body": body, "draft": True},
    )


# Backwards-compatible alias used by older handler code.
create_file = write_file
