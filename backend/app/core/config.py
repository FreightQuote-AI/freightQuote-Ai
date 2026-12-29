import os
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator

BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    PROJECT_NAME: str = "FreightQuote AI"
    ENVIRONMENT: str = "development"
    VERSION: str = "1.0.0"
    
    # Security & JWT
    SECRET_KEY: str = "freightquote-ai-development-only-secret-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    
    # Database
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "root"
    DB_NAME: str = "freightquote_ai"
    DATABASE_URL: str = "postgresql+psycopg2://postgres:root@localhost:5432/freightquote_ai"
    DATASET_PATH: str = str(BASE_DIR / "app" / "datasets" / "route.csv")
    PRICING_DATASET_PATH: str = str(BASE_DIR / "app" / "datasets" / "pricing.csv")

    # Optional verified weight limit per container in kg (None = unconfigured)
    VERIFIED_MAX_WEIGHT_PER_CONTAINER_KG: float | None = None

    # External Exchange Rate & Reverse Geocoding APIs (backend-only)
    EXCHANGE_RATE_API_URL: str = "https://open.er-api.com/v6/latest/USD"
    EXCHANGE_RATE_API_KEY: str = ""
    EXCHANGE_RATE_CACHE_TTL_SECONDS: int = 3600
    REVERSE_GEOCODE_API_URL: str = "https://nominatim.openstreetmap.org/reverse"
    OPEN_METEO_FORECAST_API_URL: str = "https://api.open-meteo.com/v1/forecast"
    OPEN_METEO_MARINE_API_URL: str = "https://marine-api.open-meteo.com/v1/marine"
    OPEN_METEO_GEOCODING_API_URL: str = "https://geocoding-api.open-meteo.com/v1/search"
    WEATHER_API_TIMEOUT_SECONDS: float = 15.0
    WEATHER_RISK_WIND_KMH_MODERATE: float = 30.0
    WEATHER_RISK_WIND_KMH_HIGH: float = 45.0
    WEATHER_RISK_WAVE_M_MODERATE: float = 2.5
    WEATHER_RISK_WAVE_M_HIGH: float = 4.0
    WEATHER_RISK_FRESHNESS_MINUTES: int = 180
    DOCUMENT_STORAGE_PATH: str = str(BASE_DIR / "var" / "documents")
    DOCUMENT_MAX_SIZE_BYTES: int = 10 * 1024 * 1024
    QUOTATION_VALIDITY_DAYS: int | None = 30
    
    # Initial Admin Seed
    ADMIN_EMAIL: str = "admin@freightquote.ai"
    ADMIN_PASSWORD: str = "AdminPassword123!"
    ADMIN_FULL_NAME: str = "FreightQuote System Administrator"
    
    # Scoring weights for BALANCED recommendation (sum must equal 1.0)
    WEIGHT_COST: float = 0.40
    WEIGHT_TRANSIT: float = 0.35
    WEIGHT_DISTANCE: float = 0.15
    WEIGHT_TRANSSHIPMENTS: float = 0.10
    
    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    
    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.QUOTATION_VALIDITY_DAYS is not None and self.QUOTATION_VALIDITY_DAYS < 1:
            raise ValueError("QUOTATION_VALIDITY_DAYS must be positive or unset.")
        if self.ENVIRONMENT.lower() == "production":
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY == "freightquote-ai-development-only-secret-change-me":
                raise ValueError("Production requires a unique SECRET_KEY with at least 32 characters.")
            if self.ADMIN_PASSWORD == "AdminPassword123!":
                raise ValueError("Production must set a unique ADMIN_PASSWORD.")
            if self.DB_PASSWORD == "root" or "postgres:root@localhost" in self.DATABASE_URL:
                raise ValueError("Production must set non-default database credentials.")
        return self

settings = Settings()
