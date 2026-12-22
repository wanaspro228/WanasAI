# WanasAI

Персональный Telegram AI-ассистент на Python 3.11, Aiogram 3 и FastAPI.

## Возможности

- DeepSeek и OpenAI-compatible Chat Completions.
- Долговременная память и отдельный контекст проектов.
- Анализ PDF, DOCX, TXT, Markdown, CSV, JSON, исходников и ZIP.
- GitHub: просмотр репозитория и файлов, просмотр каталогов, поиск кода, список веток, создание/обновление/удаление файлов, создание веток и Draft Pull Requests.
- Notion: поиск по страницам, доступным интеграции.
- Google OAuth — заготовка для последующего подключения Drive, Gmail и Calendar.

## GitHub

Добавь репозитории в `GITHUB_ALLOWED_REPOS`, например:

```env
GITHUB_ALLOWED_REPOS=wanaspro228/WanasAI,wanaspro228/telegram-control
```

Команды в Telegram:

- `/github-repo owner/repo` — информация о репозитории.
- `/github-tree owner/repo [путь] [ветка]` — список файлов и папок (без пути — корень).
- `/github-read owner/repo путь [ветка]` — чтение файла.
- `/github-search owner/repo запрос` — поиск кода.
- `/github-branches owner/repo` — список веток.
- `/github-write owner/repo путь | содержимое` — создание или обновление файла в `develop`.
- `/github-delete owner/repo путь` — удаление файла из `develop`.
- `/github-branch owner/repo новая-ветка [база]` — создание ветки.
- `/github-pr owner/repo head base | заголовок` — создание Draft Pull Request.

Чтение выполняется сразу. Все изменения — запись, удаление, создание ветки и PR — сначала показываются владельцу бота и выполняются только после нажатия «Подтвердить». Отказ или ошибка фиксируются в статусе заявки.

### GitHub token permissions

Создай Fine-grained Personal Access Token, выбери только необходимые репозитории и выдай:
- Metadata: Read-only.
- Contents: Read and write.
- Pull requests: Read and write.

Токен хранить только в Amvera как `GITHUB_TOKEN`. Для публичных репозиториев чтение может работать без токена, но WanasAI использует токен для единого доступа и операций записи.

## Безопасность

- Бот закрыт по `OWNER_TELEGRAM_ID`; без ID приложение не запускается.
- GitHub ограничен списком `GITHUB_ALLOWED_REPOS`.
- Внешние изменения требуют отдельного подтверждения в Telegram.
- Секреты хранятся только в переменных окружения Amvera.
- Для сохранения SQLite подключи постоянное хранилище и используй `DATABASE_URL=sqlite+aiosqlite:////data/wanasai.db`.

## Запуск

Python 3.11. Установить зависимости `pip install -r requirements.txt`, заполнить переменные окружения и запустить `python main.py`.

## Статус интеграций

GitHub adapter реализует перечисленные выше операции через REST API. Notion adapter выполняет поиск по доступным страницам. Google module пока только формирует OAuth URL: обмен кода, безопасное хранение токенов и действия Gmail/Drive/Calendar ещё не завершены. Перед публичным запуском нужны тесты, OAuth callback, шифрование токенов, резервные копии и проверка конфигурации Amvera.
