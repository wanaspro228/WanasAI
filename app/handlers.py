import json
from pathlib import Path

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile,
)

from app.config import settings
from app.agent import answer
from app.db import add_memory, get_approval, set_approval_status, create_approval
from app.files import extract_text, ROOT
from app.integrations import github
from app.integrations.notion import search as notion_search

router = Router()
projects: dict[int, str] = {}
providers: dict[int, str] = {}


def owner(uid: int) -> bool:
    return bool(settings.owner_telegram_id) and uid == settings.owner_telegram_id


def project_for(uid: int) -> str:
    return projects.get(uid, "general")


def approval_keyboard(aid: int):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Подтвердить", callback_data=f"approve:{aid}"),
        InlineKeyboardButton(text="Отклонить", callback_data=f"reject:{aid}"),
    ]])


async def request_approval(m: Message, action: str, payload: dict, description: str):
    aid = await create_approval(
        m.from_user.id, action, json.dumps(payload, ensure_ascii=False)
    )
    await m.answer(
        f"Запрос #{aid}: {description}\n\nGitHub ничего не изменит без твоего подтверждения.",
        reply_markup=approval_keyboard(aid),
    )


def parse_repo_and_tail(raw: str):
    parts = raw.strip().split(maxsplit=1)
    if len(parts) != 2:
        raise ValueError("Укажи owner/repo и аргументы команды.")
    repo, tail = parts
    if repo.lower() not in settings.allowed_repos:
        raise PermissionError("Репозиторий отсутствует в GITHUB_ALLOWED_REPOS.")
    return repo, tail


@router.message(Command("start"))
async def start(m: Message):
    if not owner(m.from_user.id):
        return
    await m.answer(
        "Привет! Я WanasAI — твой персональный ИИ-ассистент.\n\n"
        "/project имя — переключить проект\n"
        "/memory текст — сохранить заметку\n"
        "/provider deepseek|openai — выбрать ИИ\n"
        "/github-repo owner/repo — информация о репозитории\n"
        "/github-tree owner/repo [путь] — список файлов\n"
        "/github-read owner/repo путь [ветка] — прочитать файл\n"
        "/github-search owner/repo запрос — поиск кода\n"
        "/github-branches owner/repo — список веток\n"
        "/github-write owner/repo путь | содержимое — запросить запись\n"
        "/github-delete owner/repo путь — запросить удаление\n"
        "/github-branch owner/repo новая-ветка [база] — запросить ветку\n"
        "/github-pr owner/repo head base | заголовок — запросить Draft PR\n"
        "/notion запрос — поиск в Notion\n/help — помощь"
    )


@router.message(Command("help"))
async def help_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    await m.answer(
        "Проекты и память: /project имя, /memory текст.\n"
        "ИИ: /provider deepseek|openai.\n\n"
        "GitHub (репозитории должны быть перечислены в GITHUB_ALLOWED_REPOS):\n"
        "/github-repo owner/repo\n"
        "/github-tree owner/repo [путь]\n"
        "/github-read owner/repo путь [ветка]\n"
        "/github-search owner/repo поисковый запрос\n"
        "/github-branches owner/repo\n"
        "/github-write owner/repo путь | содержимое\n"
        "/github-delete owner/repo путь\n"
        "/github-branch owner/repo новая-ветка [база]\n"
        "/github-pr owner/repo head base | заголовок\n\n"
        "Чтение выполняется сразу. Любая запись, удаление, создание ветки "
        "или Pull Request требует отдельного подтверждения.\n"
        "/notion запрос — поиск в Notion. Отправь PDF/DOCX/TXT/ZIP для анализа."
    )


@router.message(Command("project"))
async def project_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    name = (m.text or "").partition(" ")[2].strip()[:120]
    if name:
        projects[m.from_user.id] = name
    await m.answer("Активный проект: " + project_for(m.from_user.id))


@router.message(Command("provider"))
async def provider_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    name = (m.text or "").partition(" ")[2].strip().lower()
    if name in {"deepseek", "openai"}:
        providers[m.from_user.id] = name
    await m.answer("Провайдер: " + providers.get(m.from_user.id, settings.ai_provider))


@router.message(Command("memory"))
async def memory_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    value = (m.text or "").partition(" ")[2].strip()
    if not value:
        await m.answer("Использование: /memory текст")
        return
    await add_memory(m.from_user.id, project_for(m.from_user.id), value)
    await m.answer("Сохранил в память проекта.")


@router.message(Command("github-repo"))
async def github_repo_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    repo = (m.text or "").partition(" ")[2].strip()
    try:
        info = await github.repository_info(repo)
        await m.answer(
            f"{info.get('full_name')}\n"
            f"Описание: {info.get('description') or '—'}\n"
            f"Видимость: {info.get('visibility')}\n"
            f"Ветка по умолчанию: {info.get('default_branch')}\n"
            f"Размер: {info.get('size')} KB\n"
            f"URL: {info.get('html_url')}"
        )
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-tree"))
async def github_tree_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        raw = (m.text or "").partition(" ")[2].strip()
        repo, _, tail = raw.partition(" ")
        if repo.lower() not in settings.allowed_repos:
            raise PermissionError("Репозиторий отсутствует в GITHUB_ALLOWED_REPOS.")
        parts = tail.split(maxsplit=1) if tail else []
        path = parts[0] if parts else ""
        ref = parts[1] if len(parts) > 1 else "main"
        items = await github.list_contents(repo, path, ref)
        if not items:
            await m.answer("Папка пуста.")
            return
        lines = [
            ("📁 " if x.get("type") == "dir" else "📄 ")
            + x.get("path", x.get("name", ""))
            for x in items[:50]
        ]
        await m.answer("\n".join(lines)[:3900])
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-read"))
async def github_read_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo, tail = parse_repo_and_tail((m.text or "").partition(" ")[2])
        args = tail.split(maxsplit=1)
        path = args[0]
        ref = args[1] if len(args) > 1 else "main"
        data = await github.read_file(repo, path, ref)
        if len(data) <= 3900:
            await m.answer(data or "(пустой файл)")
        else:
            await m.answer_document(
                document=BufferedInputFile(
                    data.encode("utf-8"), filename=Path(path).name or "file.txt"
                ),
                caption=f"{repo}/{path} ({ref})",
            )
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-search"))
async def github_search_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo, query = parse_repo_and_tail((m.text or "").partition(" ")[2])
        items = await github.search_code(repo, query)
        if not items:
            await m.answer("Совпадений не найдено.")
            return
        lines = [
            f"{x.get('path')} — {x.get('html_url')}"
            for x in items[:10]
        ]
        await m.answer("\n".join(lines)[:3900])
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-branches"))
async def github_branches_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = (m.text or "").partition(" ")[2].strip()
        branches = await github.list_branches(repo)
        await m.answer("\n".join(x["name"] for x in branches[:50]) or "Веток нет.")
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-write"))
async def github_write_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    raw = (m.text or "").partition(" ")[2]
    if " | " not in raw:
        await m.answer("Формат: /github-write owner/repo путь/файла | новое содержимое")
        return
    try:
        target, body = raw.split(" | ", 1)
        repo, path = parse_repo_and_tail(target)
        await request_approval(
            m, "github.write_file",
            {"repo": repo, "path": path, "content": body,
             "message": f"WanasAI: update {path}", "branch": "develop"},
            f"записать файл {repo}/{path} в ветку develop",
        )
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-delete"))
async def github_delete_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo, path = parse_repo_and_tail((m.text or "").partition(" ")[2])
        await request_approval(
            m, "github.delete_file",
            {"repo": repo, "path": path, "message": f"WanasAI: delete {path}", "branch": "develop"},
            f"удалить файл {repo}/{path} из ветки develop",
        )
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-branch"))
async def github_branch_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo, tail = parse_repo_and_tail((m.text or "").partition(" ")[2])
        args = tail.split()
        if not args:
            raise ValueError("Укажи имя новой ветки.")
        branch = args[0]
        base = args[1] if len(args) > 1 else "main"
        await request_approval(
            m, "github.create_branch",
            {"repo": repo, "branch": branch, "base": base},
            f"создать ветку {branch} от {base} в {repo}",
        )
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("github-pr"))
async def github_pr_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    raw = (m.text or "").partition(" ")[2]
    if " | " not in raw:
        await m.answer("Формат: /github-pr owner/repo head-ветка base-ветка | заголовок PR")
        return
    try:
        target, title = raw.split(" | ", 1)
        repo, tail = parse_repo_and_tail(target)
        branches = tail.split()
        if len(branches) != 2 or not title.strip():
            raise ValueError("Укажи head, base и заголовок PR.")
        await request_approval(
            m, "github.create_pr",
            {"repo": repo, "head": branches[0], "base": branches[1],
             "title": title.strip(), "body": "Создано через WanasAI."},
            f"создать Draft Pull Request в {repo}: {title.strip()} ({branches[0]} → {branches[1]})",
        )
    except Exception as e:
        await m.answer("GitHub: " + str(e))


@router.message(Command("notion"))
async def notion_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    query = (m.text or "").partition(" ")[2].strip()
    if not query:
        await m.answer("Формат: /notion поисковый запрос")
        return
    try:
        results = await notion_search(query)
        if not results:
            await m.answer("Ничего не найдено.")
            return
        lines = [f"{x['object']}: {x.get('url') or x['id']}" for x in results[:10]]
        await m.answer("\n".join(lines)[:3900])
    except Exception as e:
        await m.answer("Notion: " + str(e))


@router.message(F.document)
async def document_handler(m: Message):
    if not owner(m.from_user.id):
        return
    d = m.document
    if d.file_size and d.file_size > settings.max_file_mb * 1024 * 1024:
        await m.answer("Файл превышает лимит.")
        return
    file_info = await m.bot.get_file(d.file_id)
    path = ROOT / (str(m.from_user.id) + "_" + d.file_unique_id + "_" + Path(d.file_name or "file").name)
    await m.bot.download_file(file_info.file_path, destination=path)
    try:
        content = extract_text(path)
        result = await answer(
            m.from_user.id, project_for(m.from_user.id),
            "Проанализируй файл " + (d.file_name or "") + ":\n" + content,
            providers.get(m.from_user.id),
        )
        await m.answer(result[:4000])
    except Exception as e:
        await m.answer("Ошибка обработки: " + str(e))
    finally:
        path.unlink(missing_ok=True)


@router.message(F.text)
async def text_handler(m: Message):
    if not owner(m.from_user.id) or (m.text or "").startswith("/"):
        return
    try:
        result = await answer(
            m.from_user.id, project_for(m.from_user.id), m.text,
            providers.get(m.from_user.id),
        )
        await m.answer(result[:4000])
    except Exception as e:
        await m.answer("Ошибка ИИ: " + str(e))


@router.callback_query(F.data.startswith(("approve:", "reject:")))
async def approval_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    try:
        action, raw_id = c.data.split(":", 1)
        aid = int(raw_id)
        item = await get_approval(aid, c.from_user.id)
        if not item:
            await c.answer("Запрос уже обработан или не найден", show_alert=True)
            return
        if action == "reject":
            await set_approval_status(aid, "rejected")
            await c.message.edit_text(f"Запрос #{aid} отклонён.")
            await c.answer("Отклонено")
            return

        payload = json.loads(item.payload)
        if item.action == "github.write_file":
            result = await github.write_file(
                payload["repo"], payload["path"], payload["content"],
                payload["message"], payload.get("branch", "develop"),
            )
            detail = result.get("content", {}).get("html_url", "файл обновлён")
        elif item.action == "github.delete_file":
            await github.delete_file(
                payload["repo"], payload["path"], payload["message"],
                payload.get("branch", "develop"),
            )
            detail = "файл удалён"
        elif item.action == "github.create_branch":
            await github.create_branch(payload["repo"], payload["branch"], payload["base"])
            detail = f"ветка {payload['branch']} создана"
        elif item.action == "github.create_pr":
            pr = await github.create_pull_request(
                payload["repo"], payload["title"], payload["head"],
                payload["base"], payload.get("body", ""),
            )
            detail = f"Draft PR #{pr['number']}: {pr['html_url']}"
        else:
            raise ValueError("Неизвестный тип подтверждаемого действия.")

        await set_approval_status(aid, "approved")
        await c.message.edit_text(f"Запрос #{aid} выполнен: {detail}")
        await c.answer("Готово")
    except Exception as e:
        if "aid" in locals():
            await set_approval_status(aid, "failed")
        await c.message.edit_text(f"Не удалось выполнить запрос: {e}")
        await c.answer("Ошибка", show_alert=True)
