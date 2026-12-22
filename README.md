# WanasAI

Персональный Telegram AI-ассистент на Python 3.11 и Aiogram 3. Использует DeepSeek и GitHub. Дополнительные внешние интеграции отключены.

## Обязательные переменные Amvera

```env
BOT_TOKEN=
OWNER_TELEGRAM_ID=
DEEPSEEK_API_KEY=
GITHUB_TOKEN=
```

База данных по умолчанию: `sqlite+aiosqlite:////data/wanasai.db`. Подключи постоянное хранилище Amvera к `/data`. `DATABASE_URL` можно не задавать, если используешь этот путь.

## GitHub

Команда `/github` загружает список репозиториев, доступных GitHub-токену, и показывает кнопки выбора. Выбранный репозиторий сохраняется в базе данных и переживает перезапуск бота. Переменная со списком репозиториев больше не нужна.

Fine-grained GitHub token: выбери нужные репозитории и выдай Metadata Read-only, Contents Read and write, Pull requests Read and write.

Команды:
- `/github` — выбрать репозиторий.
- `/github-repo` — информация о выбранном репозитории.
- `/github-tree [путь] [ветка]` — список файлов.
- `/github-read путь [ветка]` — чтение файла.
- `/github-search запрос` — поиск кода.
- `/github-branches` — список веток.
- `/github-write путь | содержимое` — запрос на запись.
- `/github-delete путь` — запрос на удаление.
- `/github-branch имя [база]` — запрос на создание ветки.
- `/github-pr head base | заголовок` — запрос на Draft Pull Request.

Любые изменения GitHub требуют отдельного подтверждения в Telegram. Бот закрыт по `OWNER_TELEGRAM_ID`.

## Память и файлы

`/project имя` переключает проект, `/memory текст` сохраняет заметку. Поддерживается загрузка документов для анализа. Установить зависимости через `pip install -r requirements.txt`, запуск — `python main.py`.
