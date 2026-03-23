"""Application configuration loaded from environment variables."""

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Central configuration for the scraping agent."""

    # Rate limiting
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "10"))
    RATE_LIMIT_PERIOD: int = int(os.getenv("RATE_LIMIT_PERIOD", "60"))  # seconds

    # Concurrency
    MAX_CONCURRENT: int = int(os.getenv("MAX_CONCURRENT", "5"))

    # History
    HISTORY_FILE: str = os.getenv("HISTORY_FILE", "history.json")

    # Server
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))

    # Scraper
    REQUEST_TIMEOUT: int = int(os.getenv("REQUEST_TIMEOUT", "30"))  # seconds
    PLAYWRIGHT_TIMEOUT: int = int(os.getenv("PLAYWRIGHT_TIMEOUT", "30000"))  # ms
    USER_AGENT: str = os.getenv(
        "USER_AGENT",
        "WebScrapingAgent/1.0 (+https://github.com/kwekudzata/ScrapeAgent)"
    )

    # Twilio SMS
    TWILIO_ACCOUNT_SID: str | None = os.getenv("TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN: str | None = os.getenv("TWILIO_AUTH_TOKEN")
    TWILIO_PHONE_NUMBER: str | None = os.getenv("TWILIO_PHONE_NUMBER")
    TWILIO_WHATSAPP_NUMBER: str | None = os.getenv("TWILIO_WHATSAPP_NUMBER")

    # Ollama LLM
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen3.5:cloud")
    OLLAMA_TIMEOUT: int = int(os.getenv("OLLAMA_TIMEOUT", "300"))

    # Whisper (Voice-to-Text)
    WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "base")

    # Nanobot Agentic Integration
    # Nanobot Integration / Web Search
    NANOBOT_ROOT: str = os.getenv("NANOBOT_ROOT", "")
    NANOBOT_WORKSPACE: str = os.getenv("NANOBOT_WORKSPACE", "./nanobot_workspace")
    NANOBOT_MAX_ITERATIONS: int = int(os.getenv("NANOBOT_MAX_ITERATIONS", "20"))
    TAVILY_API_KEY: str | None = os.getenv("TAVILY_API_KEY")


settings = Settings()
