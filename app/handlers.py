import json
from pathlib import Path
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from app.config import settings
from app.agent import answer
from app.db import add_memory, get_approval, set_approval_status, create_approval, set_selected_repository, get_selected_repository
from app.files import extract_text, ROOT
from app.integrations import github

router = Router()
projects: dict[int, str] = {}

def owner(uid: int) -> bool:
    return bool(settings.owner_telegram_id) and uid == settings.owner_telegram_id

def project_for(uid: int) -> str:
    return projects.get(uid, "general")

async def selected_repo(uid: int) -> str:
    repo = await get_selected_repository(uid)
    if not repo:
        raise ValueError("Сначала выбери репозиторий: /github")
    return repo

def approval_keyboard(aid: int):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Подтвердить",callback_data=f"approve:{aid}"),InlineKeyboardButton(text="Отклонить",callback_data=f"reject:{aid}")]])

async def request_approval(m: Message, action: str, payload: dict, description: str):
    aid=await create_approval(m.from_user.id,action,json.dumps(payload,ensure_ascii=False))
    await m.answer(f"Запрос #{aid}: {description}\nИзменение произойдёт только после твоего подтверждения.",reply_markup=approval_keyboard(aid))

@router.message(Command("start"))
async def start(m: Message):
    if not owner(m.from_user.id): return
    repo=await get_selected_repository(m.from_user.id)
    await m.answer("Привет! Я WanasAI.\n\nТекущий репозиторий: "+(repo or "не выбран")+"\n\n/github — выбрать GitHub-репозиторий\n/github-repo — информация о выбранном репозитории\n/github-tree [путь] [ветка] — список файлов\n/github-read путь [ветка] — прочитать файл\n/github-search запрос — поиск кода\n/github-branches — список веток\n/github-write путь | содержимое — запросить запись\n/github-delete путь — запросить удаление\n/github-branch новая-ветка [база] — создать ветку\n/github-pr head base | заголовок — создать Draft PR\n\n/project имя — переключить проект\n/memory текст — сохранить заметку\n/help — помощь")

@router.message(Command("help"))
async def help_cmd(m: Message):
    if not owner(m.from_user.id): return
    await m.answer("/github — выбрать один из доступных тебе GitHub-репозиториев. Выбор сохраняется.\n/github-repo — информация о выбранном репозитории.\n/github-tree [путь] [ветка] — список файлов.\n/github-read путь [ветка] — чтение.\n/github-search запрос — поиск кода.\n/github-branches — список веток.\n/github-write путь | содержимое — запись после подтверждения.\n/github-delete путь — удаление после подтверждения.\n/github-branch имя [база] — создание ветки после подтверждения.\n/github-pr head base | заголовок — Draft PR после подтверждения.\n/project имя и /memory текст — память проектов. Отправь документ для анализа.")

@router.message(Command("github"))
async def github_choose(m: Message):
    if not owner(m.from_user.id): return
    try:
        repos=await github.list_user_repositories(100)
        if not repos:
            await m.answer("GitHub не вернул доступных репозиториев. Проверь GITHUB_TOKEN и права токена.")
            return
        rows=[]
        for r in repos[:80]:
            full=r.get("full_name")
            if full: rows.append([InlineKeyboardButton(text=("🔹 " if r.get("private") else "📦 ")+full,callback_data="repo:"+full)])
        current=await get_selected_repository(m.from_user.id)
        await m.answer("Выбери репозиторий из доступных твоему GitHub-токену.\nСейчас выбран: "+(current or "нет"),reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.callback_query(F.data.startswith("repo:"))
async def choose_repo_callback(c: CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа",show_alert=True); return
    repo=c.data.split(":",1)[1]
    try:
        info=await github.repository_info(repo)
        await set_selected_repository(c.from_user.id,info["full_name"])
        await c.message.edit_text("Выбран репозиторий: "+info["full_name"]+"\nВетка по умолчанию: "+info.get("default_branch","main"))
        await c.answer("Выбор сохранён")
    except Exception as e: await c.answer("GitHub: "+str(e),show_alert=True)

@router.message(Command("github-repo"))
async def github_repo_cmd(m: Message):
    if not owner(m.from_user.id): return
    try:
        repo=await selected_repo(m.from_user.id); info=await github.repository_info(repo)
        await m.answer(f"{info.get('full_name')}\nОписание: {info.get('description') or '—'}\nВидимость: {info.get('visibility')}\nВетка по умолчанию: {info.get('default_branch')}\nURL: {info.get('html_url')}")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-tree"))
async def github_tree_cmd(m: Message):
    if not owner(m.from_user.id): return
    try:
        repo=await selected_repo(m.from_user.id); args=(m.text or "").partition(" ")[2].split(); info=await github.repository_info(repo); path=args[0] if args else ""; ref=args[1] if len(args)>1 else info.get("default_branch","main")
        items=await github.list_contents(repo,path,ref)
        if not items: await m.answer("Папка пуста."); return
        lines=[("📁 " if x.get("type")=="dir" else "📄 ")+x.get("path",x.get("name","")) for x in items[:50]]
        await m.answer("\n".join(lines)[:3900])
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-read"))
async def github_read_cmd(m: Message):
    if not owner(m.from_user.id): return
    try:
        repo=await selected_repo(m.from_user.id); args=(m.text or "").partition(" ")[2].split(maxsplit=1)
        if not args: raise ValueError("Формат: /github-read путь [ветка]")
        path=args[0]; info=await github.repository_info(repo); ref=args[1] if len(args)>1 else info.get("default_branch","main"); data=await github.read_file(repo,path,ref)
        if len(data)<=3900: await m.answer(data or "(пустой файл)")
        else: await m.answer_document(BufferedInputFile(data.encode(),filename=Path(path).name or "file.txt"),caption=f"{repo}/{path} ({ref})")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-search"))
async def github_search_cmd(m: Message):
    if not owner(m.from_user.id): return
    try:
        repo=await selected_repo(m.from_user.id); query=(m.text or "").partition(" ")[2].strip()
        if not query: raise ValueError("Формат: /github-search поисковый запрос")
        items=await github.search_code(repo,query)
        await m.answer("\n".join(f"{x.get('path')} — {x.get('html_url')}" for x in items[:10])[:3900] or "Совпадений нет.")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-branches"))
async def github_branches_cmd(m: Message):
    if not owner(m.from_user.id): return
    try:
        repo=await selected_repo(m.from_user.id); branches=await github.list_branches(repo)
        await m.answer("\n".join(x["name"] for x in branches[:50]) or "Веток нет.")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-write"))
async def github_write_cmd(m: Message):
    if not owner(m.from_user.id): return
    raw=(m.text or "").partition(" ")[2]
    if " | " not in raw: await m.answer("Формат: /github-write путь/файла | новое содержимое"); return
    try:
        repo=await selected_repo(m.from_user.id); path,body=raw.split(" | ",1); info=await github.repository_info(repo); branch=info.get("default_branch","main")
        if not body.strip(): raise ValueError("Содержимое пустое.")
        await request_approval(m,"github.write_file",{"repo":repo,"path":path.strip(),"content":body,"message":"WanasAI: update "+path.strip(),"branch":branch},f"записать {repo}/{path.strip()} в {branch}")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-delete"))
async def github_delete_cmd(m: Message):
    if not owner(m.from_user.id): return
    try:
        repo=await selected_repo(m.from_user.id); path=(m.text or "").partition(" ")[2].strip(); info=await github.repository_info(repo); branch=info.get("default_branch","main")
        if not path: raise ValueError("Формат: /github-delete путь/файла")
        await request_approval(m,"github.delete_file",{"repo":repo,"path":path,"message":"WanasAI: delete "+path,"branch":branch},f"удалить {repo}/{path} из {branch}")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-branch"))
async def github_branch_cmd(m: Message):
    if not owner(m.from_user.id): return
    try:
        repo=await selected_repo(m.from_user.id); args=(m.text or "").partition(" ")[2].split(); info=await github.repository_info(repo)
        if not args: raise ValueError("Формат: /github-branch новая-ветка [база]")
        branch=args[0]; base=args[1] if len(args)>1 else info.get("default_branch","main")
        await request_approval(m,"github.create_branch",{"repo":repo,"branch":branch,"base":base},f"создать ветку {branch} от {base} в {repo}")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-pr"))
async def github_pr_cmd(m: Message):
    if not owner(m.from_user.id): return
    raw=(m.text or "").partition(" ")[2]
    if " | " not in raw: await m.answer("Формат: /github-pr head base | заголовок"); return
    try:
        repo=await selected_repo(m.from_user.id); target,title=raw.split(" | ",1); branches=target.split()
        if len(branches)!=2 or not title.strip(): raise ValueError("Укажи head, base и заголовок PR.")
        await request_approval(m,"github.create_pr",{"repo":repo,"head":branches[0],"base":branches[1],"title":title.strip(),"body":"Создано через WanasAI."},f"создать Draft PR в {repo}: {title.strip()}")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("project"))
async def project_cmd(m: Message):
    if not owner(m.from_user.id): return
    name=(m.text or "").partition(" ")[2].strip()[:120]
    if name: projects[m.from_user.id]=name
    await m.answer("Активный проект: "+project_for(m.from_user.id))

@router.message(Command("memory"))
async def memory_cmd(m: Message):
    if not owner(m.from_user.id): return
    value=(m.text or "").partition(" ")[2].strip()
    if not value: await m.answer("Использование: /memory текст"); return
    await add_memory(m.from_user.id,project_for(m.from_user.id),value); await m.answer("Сохранил в память проекта.")

@router.message(F.document)
async def document_handler(m: Message):
    if not owner(m.from_user.id): return
    d=m.document
    if d.file_size and d.file_size>settings.max_file_mb*1024*1024: await m.answer("Файл превышает лимит."); return
    info=await m.bot.get_file(d.file_id); path=ROOT/(str(m.from_user.id)+"_"+d.file_unique_id+"_"+Path(d.file_name or "file").name)
    await m.bot.download_file(info.file_path,destination=path)
    try:
        content=extract_text(path); result=await answer(m.from_user.id,project_for(m.from_user.id),"Проанализируй файл "+(d.file_name or "")+":\n"+content)
        await m.answer(result[:4000])
    except Exception as e: await m.answer("Ошибка обработки: "+str(e))
    finally: path.unlink(missing_ok=True)

@router.message(F.text)
async def text_handler(m: Message):
    if not owner(m.from_user.id) or (m.text or "").startswith("/"): return
    try: result=await answer(m.from_user.id,project_for(m.from_user.id),m.text); await m.answer(result[:4000])
    except Exception as e: await m.answer("Ошибка ИИ: "+str(e))

@router.callback_query(F.data.startswith(("approve:","reject:")))
async def approval_callback(c: CallbackQuery):
    if not owner(c.from_user.id): await c.answer("Нет доступа",show_alert=True); return
    try:
        action,raw_id=c.data.split(":",1); aid=int(raw_id); item=await get_approval(aid,c.from_user.id)
        if not item: await c.answer("Запрос уже обработан или не найден",show_alert=True); return
        if action=="reject":
            await set_approval_status(aid,"rejected"); await c.message.edit_text(f"Запрос #{aid} отклонён."); await c.answer("Отклонено"); return
        payload=json.loads(item.payload)
        if item.action=="github.write_file":
            result=await github.write_file(payload["repo"],payload["path"],payload["content"],payload["message"],payload.get("branch","develop")); detail=result.get("content",{}).get("html_url","файл обновлён")
        elif item.action=="github.delete_file":
            await github.delete_file(payload["repo"],payload["path"],payload["message"],payload.get("branch","develop")); detail="файл удалён"
        elif item.action=="github.create_branch":
            await github.create_branch(payload["repo"],payload["branch"],payload["base"]); detail="ветка создана: "+payload["branch"]
        elif item.action=="github.create_pr":
            pr=await github.create_pull_request(payload["repo"],payload["title"],payload["head"],payload["base"],payload.get("body","")); detail=f"Draft PR #{pr['number']}: {pr['html_url']}"
        else: raise ValueError("Неизвестное действие.")
        await set_approval_status(aid,"approved"); await c.message.edit_text(f"Запрос #{aid} выполнен: {detail}"); await c.answer("Готово")
    except Exception as e:
        if "aid" in locals(): await set_approval_status(aid,"failed")
        await c.message.edit_text("Не удалось выполнить запрос: "+str(e)); await c.answer("Ошибка",show_alert=True)
