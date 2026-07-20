from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field, field_validator


class FolderPickRequest(BaseModel):
    title: str = Field(default="Select folder", min_length=1, max_length=120)


class GenerationFields(BaseModel):
    model: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    video_dir: Path
    actor_dir: Path
    variants: int = Field(gt=0)

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("prompt must not be blank")
        return cleaned

    @field_validator("video_dir", "actor_dir")
    @classmethod
    def directory_must_exist(cls, value: Path) -> Path:
        if not value.exists() or not value.is_dir():
            raise ValueError("directory must exist")
        return value


class GenerateRequest(GenerationFields):
    dry_run: bool = False


class GenerateEstimateRequest(GenerationFields):
    pass
