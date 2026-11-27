from decimal import Decimal
from pathlib import Path

from pydantic import Field, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_DIR / ".env", extra="ignore")

    database_url: str = "sqlite:///./finpulse.db"
    demo_user_id: PositiveInt = 1
    demo_mode: bool = False
    weekly_food_delivery_cap_suggestion: Decimal = Field(
        default=Decimal("1500.00"), gt=0, max_digits=14, decimal_places=2, allow_inf_nan=False,
    )
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]

    @property
    def sqlalchemy_url(self) -> URL:
        url = make_url(self.database_url)
        if url.drivername in {"postgres", "postgresql"}:
            return url.set(drivername="postgresql+psycopg")

        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            if not url.database.startswith("file:"):
                return url.set(database=str(BACKEND_DIR / url.database))

        return url


settings = Settings()
