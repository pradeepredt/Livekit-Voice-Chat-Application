from datetime import UTC, datetime
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: Literal["development", "production"] = "development"
    frontend_url: str = "http://localhost:5173"
    mongodb_uri: str = ""
    mongodb_database: str = "hellobuddy"
    firebase_project_id: str = ""
    google_application_credentials: str = ""
    livekit_url: str = "ws://localhost:7880"
    livekit_internal_url: str = "ws://localhost:7880"
    livekit_public_url: str = "ws://localhost:7880"
    livekit_api_key: str = "devkey"
    livekit_api_secret: str = ""
    livekit_agent_name: str = "hellobuddy"
    internal_service_token: str = ""
    backend_url: str = "http://localhost:8000"
    agent_activation_cooldown_seconds: int = 5
    agent_idle_timeout_seconds: int = 120
    deepgram_api_key: str = ""
    deepgram_stt_model: str = "flux-general-en"
    deepgram_tts_model: str = "aura-2-thalia-en"
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "mistralai/mistral-large-4-1t-a52b"
    nvidia_max_tokens: int = 600
    tavily_api_key: str = ""
    tavily_max_results: int = 5
    super_admin_uids: str = ""
    trace_endpoint: str = ""
    jaeger_query_url: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""


cfg = Settings()


def now() -> datetime:
    return datetime.now(UTC)
