from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Config(BaseSettings):
    session_id: str | None = None
    openai_api_key: SecretStr | None = None  # usado en Fase 6 (clasificación LLM)

    class Config:
        env_file = ".env"
        extra = "ignore"
