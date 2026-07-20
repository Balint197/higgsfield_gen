from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

DEFAULT_MODEL = "seedance_2_0"
Phase = Literal["generate"]


@dataclass(frozen=True)
class ModelParameter:
    name: str
    type: str
    default: Any = None
    required: bool = False


@dataclass(frozen=True)
class VideoModel:
    display_name: str
    job_type: str
    parameters: tuple[ModelParameter, ...]
    rules: tuple[str, ...] = ()
    rule_expressions: tuple[str, ...] = ()
    live: bool = True
    metadata_error: str | None = None

    def supports(self, name: str) -> bool:
        return self.parameter(name) is not None

    def parameter(self, name: str) -> ModelParameter | None:
        return next((parameter for parameter in self.parameters if parameter.name == name), None)

    def compatibility(self, phase: Phase) -> tuple[bool, list[str]]:
        del phase
        if self.metadata_error:
            return False, ["model metadata unavailable"]
        reasons: list[str] = []
        if not self.supports("video_references"):
            reasons.append("does not accept a video reference")
        if not self.supports("image_references"):
            reasons.append("does not accept an actor image reference")
        if not self.supports("prompt"):
            reasons.append("does not accept a prompt")
        return not reasons, reasons
