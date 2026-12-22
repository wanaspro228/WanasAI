from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)
    bot_token: str = ""
    owner_telegram_id: int = 0
    database_url: str = "sqlite+aiosqlite:///./data/wanasai.db"
    ai_provider: str = "deepseek"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-5.2"
    github_token: str = ""
    github_allowed_repos: str = ""
    notion_token: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    app_base_url: str = ""
    max_file_mb: int = 20

    @property
    def allowed_repos(self) -> set[str]:
        return {x.strip().lower() for x in self.github_allowed_repos.split(",") if x.strip()}

settings = Settings()
