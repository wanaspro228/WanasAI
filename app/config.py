from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)
    bot_token: str = ""
    owner_telegram_id: int = 0
    database_url: str = "sqlite+aiosqlite:////data/wanasai.db"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    github_token: str = ""
    max_file_mb: int = 20

settings = Settings()
