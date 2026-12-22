import json
from pathlib import Path
from aiogram import Router,F
from aiogram.filters import Command
from aiogram.types import Message,CallbackQuery,InlineKeyboardMarkup,InlineKeyboardButton
from app.config import settings
from app.agent import answer
from app.db import add_memory,get_approval,set_approval_status,create_approval
from app.files import extract_text,ROOT
from app.integrations.github import read_file,create_file
from app.integrations.notion import search as notion_search

router=Router()
projects={}
providers={}

def owner(uid): return uid==settings.owner_telegram_id

def approval_keyboard(aid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Подтвердить",callback_data=f"approve:{aid}"),
        InlineKeyboardButton(text="Отклонить",callback_data=f"reject:{aid}")
    ]])

@router.message(Command("start"))
async def start(m:Message):
    if owner(m.from_user.id):
        await m.answer("Привет! Я WanasAI. Напиши сообщение, чтобы начать.\n\n/project имя — проект\n/memory текст — сохранить заметку\n/provider deepseek|openai — выбрать ИИ\n/github-read repo path — чтение файла\n/github-write repo path | текст — запрос на запись с подтверждением\n/notion поиск — поиск в Notion\n/help — помощь")

@router.message(Command("help"))
async def help_cmd(m:Message):
    if owner(m.from_user.id):
        await m.answer("/project имя — переключить проект\n/memory текст — сохранить память\n/provider deepseek|openai — выбрать ИИ\n/github-read owner/repo path — чтение файла\n/github-write owner/repo path | содержимое — запрос на изменение с подтверждением\n/notion запрос — поиск страниц\nОтправь документ PDF/DOCX/TXT/ZIP для анализа.")

@router.message(Command("project"))
async def project_cmd(m:Message):
    if not owner(m.from_user.id): return
    name=(m.text or "").partition(" ")[2].strip()[:120]
    if name: projects[m.from_user.id]=name
    await m.answer("Активный проект: "+projects.get(m.from_user.id,"general"))

@router.message(Command("provider"))
async def provider_cmd(m:Message):
    if not owner(m.from_user.id): return
    name=(m.text or "").partition(" ")[2].strip().lower()
    if name in {"deepseek","openai"}: providers[m.from_user.id]=name
    await m.answer("Провайдер: "+providers.get(m.from_user.id,settings.ai_provider))

@router.message(Command("memory"))
async def memory_cmd(m:Message):
    if not owner(m.from_user.id): return
    value=(m.text or "").partition(" ")[2].strip()
    if not value:
        await m.answer("Использование: /memory текст")
        return
    await add_memory(m.from_user.id,projects.get(m.from_user.id,"general"),value)
    await m.answer("Сохранил в память проекта.")

@router.message(Command("github-read"))
async def github_read_cmd(m:Message):
    if not owner(m.from_user.id): return
    args=(m.text or "").partition(" ")[2].split(maxsplit=1)
    if len(args)!=2:
        await m.answer("Формат: /github-read owner/repo путь/к/файлу")
        return
    try:
        data=await read_file(args[0],args[1])
        await m.answer(data[:3900] or "(пустой файл)")
    except Exception as e: await m.answer("GitHub: "+str(e))

@router.message(Command("github-write"))
async def github_write_cmd(m:Message):
    if not owner(m.from_user.id): return
    raw=(m.text or "").partition(" ")[2]
    if " | " not in raw:
        await m.answer("Формат: /github-write owner/repo путь/к/файлу | новое содержимое")
        return
    target,body=raw.split(" | ",1)
    parts=target.split(maxsplit=1)
    if len(parts)!=2 or not body.strip():
        await m.answer("Нужны репозиторий, путь и непустое содержимое.")
        return
    repo,path=parts
    if repo.lower() not in settings.allowed_repos:
        await m.answer("Этот репозиторий не добавлен в GITHUB_ALLOWED_REPOS.")
        return
    payload={"repo":repo,"path":path,"content":body,"message":"WanasAI: update "+path,"branch":"develop"}
    aid=await create_approval(m.from_user.id,"github.create_file",json.dumps(payload,ensure_ascii=False))
    await m.answer(f"Запрос #{aid}: записать {repo}/{path} в ветку develop? Изменение произойдёт только после подтверждения.",reply_markup=approval_keyboard(aid))

@router.message(Command("notion"))
async def notion_cmd(m:Message):
    if not owner(m.from_user.id): return
    query=(m.text or "").partition(" ")[2].strip()
    if not query:
        await m.answer("Формат: /notion поисковый запрос")
        return
    try:
        results=await notion_search(query)
        if not results: await m.answer("Ничего не найдено."); return
        lines=[f"{x['object']}: {x.get('url') or x['id']}" for x in results[:10]]
        await m.answer("\n".join(lines)[:3900])
    except Exception as e: await m.answer("Notion: "+str(e))

@router.message(F.document)
async def document_handler(m:Message):
    if not owner(m.from_user.id): return
    d=m.document
    if d.file_size>settings.max_file_mb*1024*1024:
        await m.answer("Файл превышает лимит.")
        return
    f=await m.bot.get_file(d.file_id)
    path=ROOT/(str(m.from_user.id)+"_"+d.file_unique_id+"_"+Path(d.file_name or "file").name)
    await m.bot.download_file(f.file_path,destination=path)
    try:
        content=extract_text(path)
        result=await answer(m.from_user.id,projects.get(m.from_user.id,"general"),"Проанализируй файл "+(d.file_name or "")+":\n"+content,providers.get(m.from_user.id))
        await m.answer(result[:4000])
    except Exception as e: await m.answer("Ошибка обработки: "+str(e))
    finally: path.unlink(missing_ok=True)

@router.message(F.text)
async def text_handler(m:Message):
    if not owner(m.from_user.id) or (m.text or "").startswith("/"): return
    try:
        result=await answer(m.from_user.id,projects.get(m.from_user.id,"general"),m.text,providers.get(m.from_user.id))
        await m.answer(result[:4000])
    except Exception as e: await m.answer("Ошибка ИИ: "+str(e))

@router.callback_query(F.data.startswith(("approve:","reject:")))
async def approval_callback(c:CallbackQuery):
    if not owner(c.from_user.id):
        await c.answer("Нет доступа",show_alert=True)
        return
    action,raw_id=c.data.split(":")
    aid=int(raw_id)
    item=await get_approval(aid,c.from_user.id)
    if not item:
        await c.answer("Запрос уже обработан или не найден",show_alert=True)
        return
    if action=="reject":
        await set_approval_status(aid,"rejected")
        await c.message.edit_text(f"Запрос #{aid} отклонён.")
        await c.answer()
        return
    if item.action!="github.create_file":
        await c.answer("Неизвестный тип действия",show_alert=True)
        return
    try:
        payload=json.loads(item.payload)
        await create_file(payload["repo"],payload["path"],payload["content"],payload["message"],payload["branch"])
        await set_approval_status(aid,"approved")
        await c.message.edit_text(f"Запрос #{aid} выполнен: {payload['repo']}/{payload['path']} (ветка {payload['branch']}).")
    except Exception as e:
        await set_approval_status(aid,"failed")
        await c.message.edit_text(f"Не удалось выполнить запрос #{aid}: {e}")
    await c.answer()
