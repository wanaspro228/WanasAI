import json
from pathlib import Path
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from app.config import settings
from app.agent import answer
from app.db import (
    add_memory, get_approval, set_approval_status, create_approval,
    set_selected_repository, get_selected_repository, save_github_token,
    get_github_token, disconnect_github,
)
from app.files import extract_text, ROOT
from app.integrations import github

router = Router()
projects: dict[int, str] = {}
github_token_waiting: set[int] = set()
repo_choices: dict[int, list[str]] = {}

def owner(uid: int) -> bool:
    return bool(settings.owner_telegram_id) and uid == settings.owner_telegram_id

def project_for(uid: int) -> str:
    return projects.get(uid, "general")

async def prepare_github(uid: int) -> None:
    token = await get_github_token(uid)
    if not token:
        raise ValueError("GitHub ещё не подключён. Нажми «Подключить GitHub» в меню.")
    github.set_access_token(token)

async def selected_repo(uid: int) -> str:
    await prepare_github(uid)
    repo = await get_selected_repository(uid)
    if not repo:
        raise ValueError("Сначала выбери репозиторий в меню GitHub.")
    return repo

def main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🐙 GitHub", callback_data="gh:menu")],
        [InlineKeyboardButton(text="🧠 Память и проекты", callback_data="menu:memory")],
        [InlineKeyboardButton(text="❔ Помощь", callback_data="menu:help")],
    ])

def github_keyboard(connected: bool, repo: str | None):
    rows = []
    if connected:
        rows.extend([
            [InlineKeyboardButton(text="📚 Выбрать репозиторий", callback_data="gh:repos")],
            [InlineKeyboardButton(text="📂 Файлы", callback_data="gh:tree"), InlineKeyboardButton(text="🌿 Ветки", callback_data="gh:branches")],
            [InlineKeyboardButton(text="🔎 Поиск кода", callback_data="gh:search")],
            [InlineKeyboardButton(text="✏️ Создать / изменить файл", callback_data="gh:write")],
            [InlineKeyboardButton(text="🗑 Удалить файл", callback_data="gh:delete")],
            [InlineKeyboardButton(text="🌱 Создать ветку", callback_data="gh:newbranch")],
            [InlineKeyboardButton(text="🔀 Создать Draft PR", callback_data="gh:newpr")],
            [InlineKeyboardButton(text="ℹ️ Текущий репозиторий", callback_data="gh:info")],
            [InlineKeyboardButton(text="🔌 Отключить GitHub", callback_data="gh:disconnect")],
        ])
    else:
        rows.append([InlineKeyboardButton(text="🔐 Подключить GitHub", callback_data="gh:connect")])
    rows.append([InlineKeyboardButton(text="⬅️ Главное меню", callback_data="menu:home")])
    label = "Подключён" if connected else "Не подключён"
    if repo:
        label += f" · {repo}"
    return InlineKeyboardMarkup(inline_keyboard=rows), label

def approval_keyboard(aid: int):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"approve:{aid}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject:{aid}")
    ]])

async def request_approval(m: Message, action: str, payload: dict, description: str):
    aid = await create_approval(m.from_user.id, action, json.dumps(payload, ensure_ascii=False))
    await m.answer(f"Запрос #{aid}: {description}\nИзменение произойдёт только после твоего подтверждения.", reply_markup=approval_keyboard(aid))

async def show_github_menu(target, uid: int):
    token = await get_github_token(uid)
    repo = await get_selected_repository(uid)
    keyboard, label = github_keyboard(bool(token), repo)
    text = f"🐙 GitHub\nСтатус: {label}\n\n"
    if token:
        text += "Выбери действие. Все изменения в репозитории будут требовать отдельного подтверждения."
    else:
        text += "Подключи GitHub: создай Personal Access Token в настройках GitHub и отправь его сюда после нажатия кнопки. Токен будет зашифрован в базе бота."
    await target.answer(text, reply_markup=keyboard)

@router.message(Command("start"))
async def start(m: Message):
    if not owner(m.from_user.id):
        return
    await m.answer("Привет! Я WanasAI — твой AI-ассистент. Выбирай нужный раздел:", reply_markup=main_keyboard())

@router.message(Command("help"))
async def help_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    await m.answer(
        "GitHub открывается кнопкой «GitHub» или командой /github. Там можно подключить аккаунт, выбрать репозиторий, просматривать файлы и ветки, искать код.\n\n"
        "Изменения: /github-write путь | содержимое, /github-delete путь, /github-branch имя [база], /github-pr head base | заголовок — каждое действие требует подтверждения.\n\n"
        "/project имя — переключить проект.\n/memory текст — сохранить заметку.\nОтправь документ, чтобы я его проанализировал."
    )

@router.callback_query(F.data == "menu:home")
async def menu_home(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    await c.message.edit_text("Главное меню WanasAI:", reply_markup=main_keyboard())
    await c.answer()

@router.callback_query(F.data == "menu:help")
async def menu_help(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    await c.message.edit_text("Помощь: GitHub — управление репозиториями кнопками. /project имя — проект, /memory текст — сохранить заметку. Документы можно отправлять прямо в чат.")
    await c.answer()

@router.callback_query(F.data == "menu:memory")
async def menu_memory(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    await c.message.edit_text("Память и проекты\n/project имя — выбрать проект.\n/memory текст — сохранить заметку.\nОтправляй обычные сообщения, чтобы общаться с DeepSeek.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Главное меню", callback_data="menu:home")]]))
    await c.answer()

@router.message(Command("github"))
async def github_command(m: Message):
    if not owner(m.from_user.id):
        return
    await show_github_menu(m, m.from_user.id)

@router.callback_query(F.data == "gh:menu")
async def github_menu_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    token = await get_github_token(c.from_user.id)
    repo = await get_selected_repository(c.from_user.id)
    keyboard, label = github_keyboard(bool(token), repo)
    text = f"🐙 GitHub\nСтатус: {label}\n\n" + ("Выбери действие. Любые изменения требуют подтверждения." if token else "Нажми «Подключить GitHub», затем отправь Personal Access Token в этот чат.")
    await c.message.edit_text(text, reply_markup=keyboard)
    await c.answer()

@router.callback_query(F.data == "gh:connect")
async def github_connect_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    github_token_waiting.add(c.from_user.id)
    await c.message.answer(
        "Отправь GitHub Personal Access Token следующим сообщением.\n"
        "Для Fine-grained token выбери нужные репозитории и права: Metadata — Read-only; Contents — Read and write; Pull requests — Read and write.\n"
        "Не отправляй токен в групповой чат. После сохранения сообщение с токеном будет удалено."
    )
    await c.answer("Жду токен")

@router.callback_query(F.data == "gh:disconnect")
async def github_disconnect_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    await disconnect_github(c.from_user.id)
    github.set_access_token(None)
    await c.message.edit_text("GitHub отключён. Токен и выбранный репозиторий удалены из базы бота.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔐 Подключить снова", callback_data="gh:connect")], [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="menu:home")]]))
    await c.answer("Отключено")

@router.callback_query(F.data == "gh:repos")
async def github_repositories_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    try:
        await prepare_github(c.from_user.id)
        repos = await github.list_user_repositories(100)
        choices = [r["full_name"] for r in repos if r.get("full_name")][:80]
        repo_choices[c.from_user.id] = choices
        if not choices:
            await c.answer("Нет доступных репозиториев", show_alert=True)
            return
        rows = [[InlineKeyboardButton(text=("🔒 " if repos[i].get("private") else "📦 ") + name, callback_data=f"gh:repo:{i}")] for i, name in enumerate(choices)]
        rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="gh:menu")])
        await c.message.edit_text("Выбери репозиторий:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        await c.answer()
    except Exception as e:
        await c.answer("GitHub: " + str(e)[:180], show_alert=True)

@router.callback_query(F.data.startswith("gh:repo:"))
async def github_select_repository(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    try:
        index = int(c.data.rsplit(":", 1)[1])
        choices = repo_choices.get(c.from_user.id, [])
        repo = choices[index]
        await prepare_github(c.from_user.id)
        info = await github.repository_info(repo)
        await set_selected_repository(c.from_user.id, info["full_name"])
        await c.message.edit_text(f"Выбран репозиторий: {info['full_name']}\nВетка по умолчанию: {info.get('default_branch', '—')}", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Открыть GitHub-меню", callback_data="gh:menu")]]))
        await c.answer("Выбор сохранён")
    except Exception as e:
        await c.answer("Не удалось выбрать: " + str(e)[:160], show_alert=True)

@router.callback_query(F.data == "gh:info")
async def github_info_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    try:
        repo = await selected_repo(c.from_user.id)
        info = await github.repository_info(repo)
        await c.message.edit_text(f"{info.get('full_name')}\nОписание: {info.get('description') or '—'}\nВидимость: {info.get('visibility')}\nВетка по умолчанию: {info.get('default_branch')}\n{info.get('html_url')}", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ GitHub", callback_data="gh:menu")]]))
        await c.answer()
    except Exception as e:
        await c.answer(str(e)[:180], show_alert=True)

@router.callback_query(F.data == "gh:tree")
async def github_tree_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    try:
        repo = await selected_repo(c.from_user.id)
        info = await github.repository_info(repo)
        items = await github.list_contents(repo, "", info.get("default_branch", "main"))
        lines = [("📁 " if x.get("type") == "dir" else "📄 ") + x.get("path", x.get("name", "")) for x in items[:50]]
        await c.message.answer("\n".join(lines)[:3900] or "Корень репозитория пуст.")
        await c.answer()
    except Exception as e:
        await c.answer(str(e)[:180], show_alert=True)

@router.callback_query(F.data == "gh:branches")
async def github_branches_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    try:
        repo = await selected_repo(c.from_user.id)
        branches = await github.list_branches(repo)
        await c.message.answer("Ветки:\n" + "\n".join(x["name"] for x in branches[:50]))
        await c.answer()
    except Exception as e:
        await c.answer(str(e)[:180], show_alert=True)

@router.callback_query(F.data == "gh:search")
async def github_search_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    await c.message.answer("Отправь запрос командой: /github-search текст запроса")
    await c.answer()

@router.callback_query(F.data.in_({"gh:write", "gh:delete", "gh:newbranch", "gh:newpr"}))
async def github_action_prompt(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    prompts = {
        "gh:write": "Отправь команду:\n/github-write путь/файла | полное новое содержимое",
        "gh:delete": "Отправь команду:\n/github-delete путь/файла",
        "gh:newbranch": "Отправь команду:\n/github-branch имя-ветки [база]",
        "gh:newpr": "Отправь команду:\n/github-pr head base | заголовок",
    }
    await c.message.answer(prompts[c.data])
    await c.answer()

@router.message(Command("github-repo"))
async def github_repo_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = await selected_repo(m.from_user.id)
        info = await github.repository_info(repo)
        await m.answer(f"{info.get('full_name')}\nОписание: {info.get('description') or '—'}\nВидимость: {info.get('visibility')}\nВетка по умолчанию: {info.get('default_branch')}\nURL: {info.get('html_url')}")
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("github-tree"))
async def github_tree_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = await selected_repo(m.from_user.id)
        args = (m.text or "").partition(" ")[2].split()
        info = await github.repository_info(repo)
        path = args[0] if args else ""
        ref = args[1] if len(args) > 1 else info.get("default_branch", "main")
        items = await github.list_contents(repo, path, ref)
        await m.answer("\n".join(("📁 " if x.get("type") == "dir" else "📄 ") + x.get("path", x.get("name", "")) for x in items[:50])[:3900] or "Папка пуста.")
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("github-read"))
async def github_read_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = await selected_repo(m.from_user.id)
        args = (m.text or "").partition(" ")[2].split(maxsplit=1)
        if not args:
            raise ValueError("Формат: /github-read путь [ветка]")
        info = await github.repository_info(repo)
        data = await github.read_file(repo, args[0], args[1] if len(args) > 1 else info.get("default_branch", "main"))
        if len(data) <= 3900:
            await m.answer(data or "(пустой файл)")
        else:
            await m.answer_document(BufferedInputFile(data.encode(), filename=Path(args[0]).name or "file.txt"))
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("github-search"))
async def github_search_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = await selected_repo(m.from_user.id)
        query = (m.text or "").partition(" ")[2].strip()
        if not query:
            raise ValueError("Формат: /github-search поисковый запрос")
        items = await github.search_code(repo, query)
        await m.answer("\n".join(f"{x.get('path')} — {x.get('html_url')}" for x in items[:10])[:3900] or "Совпадений нет.")
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("github-branches"))
async def github_branches_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = await selected_repo(m.from_user.id)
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
        await m.answer("Формат: /github-write путь/файла | новое содержимое")
        return
    try:
        repo = await selected_repo(m.from_user.id)
        path, body = raw.split(" | ", 1)
        info = await github.repository_info(repo)
        branch = info.get("default_branch", "main")
        if not body.strip():
            raise ValueError("Содержимое пустое.")
        await request_approval(m, "github.write_file", {"repo": repo, "path": path.strip(), "content": body, "message": "WanasAI: update " + path.strip(), "branch": branch}, f"создать или изменить {repo}/{path.strip()} в {branch}")
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("github-delete"))
async def github_delete_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = await selected_repo(m.from_user.id)
        path = (m.text or "").partition(" ")[2].strip()
        info = await github.repository_info(repo)
        branch = info.get("default_branch", "main")
        if not path:
            raise ValueError("Формат: /github-delete путь/файла")
        await request_approval(m, "github.delete_file", {"repo": repo, "path": path, "message": "WanasAI: delete " + path, "branch": branch}, f"удалить {repo}/{path} из {branch}")
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("github-branch"))
async def github_branch_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    try:
        repo = await selected_repo(m.from_user.id)
        args = (m.text or "").partition(" ")[2].split()
        info = await github.repository_info(repo)
        if not args:
            raise ValueError("Формат: /github-branch новая-ветка [база]")
        branch = args[0]
        base = args[1] if len(args) > 1 else info.get("default_branch", "main")
        await request_approval(m, "github.create_branch", {"repo": repo, "branch": branch, "base": base}, f"создать ветку {branch} от {base} в {repo}")
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("github-pr"))
async def github_pr_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    raw = (m.text or "").partition(" ")[2]
    if " | " not in raw:
        await m.answer("Формат: /github-pr head base | заголовок")
        return
    try:
        repo = await selected_repo(m.from_user.id)
        target, title = raw.split(" | ", 1)
        branches = target.split()
        if len(branches) != 2 or not title.strip():
            raise ValueError("Укажи head, base и заголовок PR.")
        await request_approval(m, "github.create_pr", {"repo": repo, "head": branches[0], "base": branches[1], "title": title.strip(), "body": "Создано через WanasAI."}, f"создать Draft PR в {repo}: {title.strip()}")
    except Exception as e:
        await m.answer("GitHub: " + str(e))

@router.message(Command("project"))
async def project_cmd(m: Message):
    if not owner(m.from_user.id):
        return
    name = (m.text or "").partition(" ")[2].strip()[:120]
    if name:
        projects[m.from_user.id] = name
    await m.answer("Активный проект: " + project_for(m.from_user.id))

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

@router.message(F.document)
async def document_handler(m: Message):
    if not owner(m.from_user.id):
        return
    d = m.document
    if d.file_size and d.file_size > settings.max_file_mb * 1024 * 1024:
        await m.answer("Файл превышает лимит.")
        return
    info = await m.bot.get_file(d.file_id)
    path = ROOT / (str(m.from_user.id) + "_" + d.file_unique_id + "_" + Path(d.file_name or "file").name)
    await m.bot.download_file(info.file_path, destination=path)
    try:
        content = extract_text(path)
        result = await answer(m.from_user.id, project_for(m.from_user.id), "Проанализируй файл " + (d.file_name or "") + ":\n" + content)
        await m.answer(result[:4000])
    except Exception as e:
        await m.answer("Ошибка обработки: " + str(e))
    finally:
        path.unlink(missing_ok=True)

@router.message(F.text)
async def text_handler(m: Message):
    if not owner(m.from_user.id) or (m.text or "").startswith("/"):
        return
    if m.from_user.id in github_token_waiting:
        token = (m.text or "").strip()
        if len(token) < 20 or not (token.startswith("github_pat_") or token.startswith("ghp_") or token.startswith("gho_")):
            await m.answer("Похоже, это не GitHub Personal Access Token. Отправь Fine-grained token (github_pat_...) или classic token (ghp_...).")
            return
        try:
            github.set_access_token(token)
            # Validate the credential before persisting it.
            await github.list_user_repositories(1)
            await save_github_token(m.from_user.id, token)
            github_token_waiting.discard(m.from_user.id)
            try:
                await m.delete()
            except Exception:
                pass
            await m.answer("✅ GitHub подключён. Токен сохранён в зашифрованном виде.", reply_markup=github_keyboard(True, await get_selected_repository(m.from_user.id))[0])
        except Exception as e:
            github.set_access_token(None)
            await m.answer("Не удалось подключить GitHub: " + str(e)[:500] + "\nПроверь токен и его права. Запросить ввод заново можно кнопкой GitHub → Подключить GitHub.")
        return
    try:
        result = await answer(m.from_user.id, project_for(m.from_user.id), m.text)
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
        await prepare_github(c.from_user.id)
        payload = json.loads(item.payload)
        if item.action == "github.write_file":
            result = await github.write_file(payload["repo"], payload["path"], payload["content"], payload["message"], payload["branch"])
            detail = "файл записан; commit " + result["commit"]["sha"][:10]
        elif item.action == "github.delete_file":
            result = await github.delete_file(payload["repo"], payload["path"], payload["message"], payload["branch"])
            detail = "файл удалён; commit " + result["commit"]["sha"][:10]
        elif item.action == "github.create_branch":
            await github.create_branch(payload["repo"], payload["branch"], payload["base"])
            detail = "ветка создана: " + payload["branch"]
        elif item.action == "github.create_pr":
            pr = await github.create_pull_request(payload["repo"], payload["title"], payload["head"], payload["base"], payload.get("body", ""))
            detail = f"Draft PR #{pr['number']}: {pr['html_url']}"
        else:
            raise ValueError("Неизвестное действие.")
        await set_approval_status(aid, "approved")
        await c.message.edit_text(f"Запрос #{aid} выполнен: {detail}")
        await c.answer("Готово")
    except Exception as e:
        if "aid" in locals():
            await set_approval_status(aid, "failed")
        await c.message.edit_text("Не удалось выполнить запрос: " + str(e))
        await c.answer("Ошибка", show_alert=True)
