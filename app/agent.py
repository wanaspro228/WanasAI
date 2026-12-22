from app.ai import complete
from app.db import history,get_memories,save_message
SYSTEM="Ты WanasAI — персональный ассистент. Отвечай на русском, если пользователь пишет по-русски. Не утверждай, что выполнил внешнее действие, если оно фактически не выполнено. Изменения во внешних сервисах выполняй только после отдельного явного подтверждения."
async def answer(owner_id,project,prompt,provider=None):
    memories=await get_memories(owner_id,project); recent=await history(owner_id,project)
    ctx="\n".join("- "+m for m in memories) or "Нет сохранённых заметок."
    msgs=[{"role":"system","content":f"{SYSTEM}\nПроект: {project}\nПамять:\n{ctx}"}]+recent+[{"role":"user","content":prompt}]
    result=await complete(msgs,provider)
    await save_message(owner_id,project,"user",prompt); await save_message(owner_id,project,"assistant",result)
    return result
