from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # PostgreSQL database URL (asyncpg driver).
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/intelliretail"

    # Redis URL for session context.
    redis_url: str = "redis://localhost:6379"

    # Groq API key — used by all AI agents.
    groq_api_key: str = ""

    # Groq chat models.
    groq_model: str = "llama-3.3-70b-versatile"          # general chat and analysis
    groq_model_fast: str = "llama-3.1-8b-instant"        # fast routing/classification
    groq_model_vision: str = "meta-llama/llama-4-scout-17b-16e-instruct"  # image understanding

    # JWT settings.
    secret_key: str = "change-me-in-production-use-a-very-long-random-string"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours

    # AWS credentials for S3 file uploads.
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "ap-south-1"
    s3_bucket_name: str = "intelliretail-uploads"

    # SerpAPI key for market price lookups.
    serpapi_key: str = ""

    # General app settings.
    app_name: str = "IntelliRetail"
    debug: bool = False


settings = Settings()
