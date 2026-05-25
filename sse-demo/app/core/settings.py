"""
settings.py
-----------
Centralised configuration loaded from environment variables or .env file.
All tuneable knobs live here — no magic strings scattered across the codebase.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "info"

    # How long the full pipeline is allowed to run before a hard cancel
    pipeline_timeout_seconds: int = 180

    # Simulated delay per agent step (set low in tests)
    step_simulate_delay_seconds: int = 20

    # Max parallel /message calls from the same session_id
    max_concurrent_per_session: int = 2

    # SSE heartbeat cadence — keeps Nginx read-timeout from firing
    queue_heartbeat_interval_seconds: int = 5

    # Queues older than this are swept by the background cleanup task
    queue_stale_ttl_seconds: int = 300

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
