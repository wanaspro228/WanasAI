# WanasAI

Персональный Telegram AI-ассистент: DeepSeek/OpenAI, долговременная память по проектам, анализ документов, GitHub с подтверждением записи, поиск в Notion и заготовка Google OAuth.

## Безопасность
- Доступ к боту закрыт по OWNER_TELEGRAM_ID; без ID приложение не запускается.
- Секреты хранятся только в переменных окружения Amvera.
- GitHub ограничен списком GITHUB_ALLOWED_REPOS.
- GitHub-запись выполняется только после нажатия «Подтвердить» в Telegram.
- Google OAuth требует отдельной настройки OAuth Client в Google Cloud и callback URL.

## Запуск
Python 3.11. Установить зависимости командой pip install -r requirements.txt, скопировать .env.example в .env, заполнить BOT_TOKEN, OWNER_TELEGRAM_ID и DEEPSEEK_API_KEY, затем запустить python main.py.

## Amvera
Добавить переменные из .env.example. Для сохранения SQLite подключить постоянное хранилище и использовать DATABASE_URL=sqlite+aiosqlite:////data/wanasai.db. Альтернатива — PostgreSQL.

## Команды
- /project имя — переключить проект.
- /memory текст — сохранить заметку в память проекта.
- /provider deepseek|openai — выбрать ИИ-провайдера.
- /github-read owner/repo path — прочитать файл из разрешённого репозитория.
- /github-write owner/repo path | содержимое — запросить запись; изменение будет только после подтверждения.
- /notion запрос — найти доступные страницы Notion.
- /help — справка.

## Статус
DeepSeek использует актуальный API model id deepseek-flash и OpenAI-compatible Chat Completions. OpenAI adapter использует Chat Completions. GitHub adapter умеет читать и создавать файлы в allow-listed репозиториях; создание файла защищено подтверждением. Notion adapter выполняет поиск по доступным страницам. Google module пока только формирует OAuth URL: обмен кода, защищённое хранение токенов, Gmail/Drive/Calendar действия ещё не завершены. Файлы: PDF, DOCX, TXT, Markdown, CSV, JSON, исходники и ZIP с ограничениями.

Это MVP, не production-ready. До реального использования необходимы OAuth callback и token encryption, тесты, лимиты запросов, резервные копии, настройка постоянного хранилища и проверка Amvera deploy.

Документация: https://api-docs.deepseek.com/quick_start/pricing/ ; https://developers.openai.com/api/reference/python ; https://developers.google.com/identity/protocols/oauth2/scopes ; https://developers.notion.com/.
