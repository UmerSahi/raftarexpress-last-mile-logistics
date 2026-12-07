"""Environment-driven application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "RaftarExpress Logistics Platform"
    app_env: str = "development"
    log_level: str = "INFO"
    random_seed: int = 42

    # Paths
    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    raw_dir: Path = BASE_DIR / "data" / "raw"
    processed_dir: Path = BASE_DIR / "data" / "processed"
    synthetic_dir: Path = BASE_DIR / "data" / "synthetic"
    reference_dir: Path = BASE_DIR / "data" / "reference"
    cache_dir: Path = BASE_DIR / "data" / "cache"
    reports_dir: Path = BASE_DIR / "reports"

    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "raftarexpress"
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    database_url: str | None = None

    # Routing
    routing_backend: Literal["auto", "osrm", "networkx"] = "auto"
    osrm_base_url: str = "http://localhost:5000"
    osrm_timeout_seconds: float = 10.0
    osrm_max_retries: int = 3

    # Geocoding
    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    nominatim_user_agent: str = (
        "RaftarExpress-Logistics-Platform/1.0 (engineering@raftarexpress.example)"
    )
    nominatim_rate_limit_seconds: float = 1.1

    # Optional LLM
    llm_provider: Literal["none", "openai", "gemini"] = "none"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = "https://api.openai.com/v1"

    # Spatial
    h3_resolution: int = Field(default=8, ge=0, le=15)
    lahore_crs_metric: str = "EPSG:32643"
    lahore_crs_geo: str = "EPSG:4326"

    # Synthetic Data Generation
    generation_mode: Literal["development", "production"] = "development"
    dev_daily_orders: int = 500
    dev_days: int = 7
    dev_riders: int = 80
    prod_daily_orders: int = 25000
    prod_days: int = 60
    prod_riders: int = 800
    batch_size: int = 25000
    ramadan_start_day: int = 45
    ramadan_end_day: int = 59

    # Real-Time Streaming & State Store (Day 5)
    redis_url: str = ""
    kafka_bootstrap_servers: str = ""
    geofence_radius_m: float = 150.0

    @property
    def effective_database_url(self) -> str:
        """Return explicit DATABASE_URL or construct one from Postgres components."""
        if self.database_url and "[YOUR-DATABASE-PASSWORD]" not in self.database_url:
            return self.database_url
        encoded_pw = quote_plus(self.postgres_password)
        ssl_suffix = "?sslmode=require" if "supabase.com" in self.postgres_host else ""
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{encoded_pw}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}{ssl_suffix}"
        )

    def ensure_directories(self) -> None:
        """Create required data and report directories if they do not exist."""
        for directory in (
            self.raw_dir,
            self.processed_dir,
            self.synthetic_dir,
            self.reference_dir,
            self.cache_dir,
            self.reports_dir / "maps",
            self.reports_dir / "figures",
            self.reports_dir / "metrics",
            self.reports_dir / "address_evaluation",
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    settings = Settings()
    settings.ensure_directories()
    return settings
