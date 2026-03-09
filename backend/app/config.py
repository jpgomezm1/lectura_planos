from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    upload_dir: Path = Path(__file__).resolve().parent.parent / "uploads"
    output_dir: Path = Path(__file__).resolve().parent.parent / "outputs"
    max_upload_size_mb: int = 50
    cors_origins: List[str] = ["http://localhost:3000"]
    anthropic_api_key: str = ""
    default_floors: int = 1

    model_config = {"env_prefix": "STEEL_"}


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.output_dir.mkdir(parents=True, exist_ok=True)
