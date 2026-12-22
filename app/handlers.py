from pathlib import Path
from aiogram import Router,F
from aiogram.filters import Command
from aiogram.types import Message,CallbackQuery,InlineKeyboardMarkup,InlineKeyboardButton
from app.config import settings
from app.agent import answer
from app.db import add_memory,get_approval,set_approval_status
from app.files import extract_text,ROOT
router=Router(); projects={}; providers={}
def owner(uid): return uid==settings.owner_telegram_id
@router.message(Command("start"))
async def start(m:Message):
    if owner(m.from_user.id): await m.answer("Привет! Я WanasAI. Напиши сообщение, чтобы начать.\n\n/project имя — проект\n/memory текст — сохранить заметку\n/provider deepseek|openai — выбрать ИИ\n/help — помощь")
@router.message(Command("help"))
async def help_cmd(m:Message):
    if owner(m.from_user.id): await m.answer("/project имя — переключить проект\n/memory текст — сохранить память\n/provider deepseek|openai — выбрать модель\nОтправь документ PDF/DOCX/TXT/ZIP для анализа.")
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
    if not value: await m.answer("Использование: /memory текст"); return
    await add_memory(m.from_user.id,projects.get(m.from_user.id,"general"),value); await m.answer("Сохранил в память проекта.")
@router.message(F.document)
async def document_handler(m:Message):
    if not owner(m.from_user.id): return
    d=m.document
    if d.file_size>settings.max_file_mb*1024*1024: await m.answer("Файл превышает лимит."); return
    f=await m.bot.get_file(d.file_id); path=ROOT/(str(m.from_user.id)+"_"+d.file_unique_id+"_"+Path(d.file_name or "file").name)
    await m.bot.download_file(f.file_path,destination=path)
    try:
        content=extract_text(path); result=await answer(m.from_user.id,projects.get(m.from_user.id,"general"),"Проанализируй файл "+(d.file_name or "")+":\n"+content,providers.get(m.from_user.id)); await m.answer(result[:4000])
    except Exception as e: await m.answer("Ошибка обработки: "+str(e))
    finally: path.unlink(missing_ok=True)
@router.message(F.text)
async def text_handler(m:Message):
    if not owner(m.from_user.id) or (m.text or "").startswith("/"): return
    try: await m.answer((await answer(m.from_user.id,projects.get(m.from_user.id,"general"),m.text,providers.get(m.from_user.id)))[:4000])
    except Exception as e: await m.answer("Ошибка ИИ: "+str(e))
