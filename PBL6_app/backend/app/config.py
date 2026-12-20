from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str = Field(min_length=32)
    admin_email: str = "admin@pbl6.local"
    admin_password: str = Field(min_length=6)
    media_root: Path = Path("storage")
    access_minutes: int = 15
    refresh_days: int = 7
    max_image_bytes: int = 8 * 1024 * 1024


settings = Settings()
