# WanasAI

Telegram AI assistant built with Python 3.11, Aiogram 3 and FastAPI.

## Integrations
- DeepSeek / OpenAI-compatible model providers
- GitHub repository browsing, code search, file edits, branches and pull requests
- Notion API
- Google OAuth adapters (Drive, Gmail and Calendar)

## Security
- Owner-only bot access by default
- All mutating external actions require explicit Telegram confirmation
- Keep tokens in Amvera environment variables; never commit secrets
- Use a persistent Amvera volume for the SQLite database and uploaded files

Development work is maintained on `develop`.
