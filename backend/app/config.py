from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    storage_dir: Path = Path("storage")
    provider_mode: Literal["real", "demo"] = "real"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    piper_voice: Path = Path("storage/voices/pt_BR-faber-medium.onnx")
    speech_speed: float = Field(1, ge=0.5, le=2)
    vad_threshold: float = Field(0.5, gt=0, lt=1)
    max_upload_mb: int = Field(250, gt=0)
    max_duration_ms: int = Field(300_000, gt=0)
    max_scene_ms: int = Field(20_000, ge=1000)
    speech_margin_before_ms: int = Field(250, ge=0)
    speech_margin_after_ms: int = Field(250, ge=0)
    min_gap_ms: int = Field(800, gt=0)
    max_delay_ms: int = Field(6000, ge=0)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
