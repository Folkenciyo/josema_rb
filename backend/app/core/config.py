from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://josema:josema@localhost:5432/josema_rb"
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    trainer_email: str = "trainer@example.com"
    trainer_password: str = "change-me"

    cors_origins: list[str] = ["http://localhost:3000"]

    # Used to build the client portal link when the request carries no Origin
    # header (curl, a script). In the browser the real origin always wins.
    public_base_url: str = "http://localhost:3000"

    # False for local dev over plain HTTP; set to true in production (Dokploy),
    # where Traefik terminates TLS and the browser always sees https.
    cookie_secure: bool = False

    # Reads routines and diets out of the trainer's documents. Groq speaks the
    # OpenAI protocol, so another provider is a change of these three values.
    ai_api_key: str | None = None
    ai_base_url: str = "https://api.groq.com/openai/v1"
    ai_model: str = "openai/gpt-oss-120b"
    # Prompt plus answer per request. Groq's free tier allows 8,000 tokens a
    # minute in all, which makes it one document a minute; a paid tier lifts it.
    ai_tokens_per_request: int = 7800


@lru_cache
def get_settings() -> Settings:
    return Settings()
