from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .media import discover_images, discover_videos


@dataclass(frozen=True)
class GenerationItem:
    video: Path
    actor: Path
    variant: int


def plan_generations(video_dir: Path, actor_dir: Path, variants: int) -> list[GenerationItem]:
    if variants < 1:
        raise ValueError("Variants must be at least 1.")
    if not video_dir.is_dir():
        raise ValueError(f"video_dir must be an existing directory: {video_dir}")
    if not actor_dir.is_dir():
        raise ValueError(f"actor_dir must be an existing directory: {actor_dir}")
    videos = discover_videos(video_dir)
    actors = discover_images(actor_dir)
    if not videos:
        raise ValueError(f"No supported videos found in {video_dir}")
    if not actors:
        raise ValueError(f"No supported actor images found in {actor_dir}")
    return [
        GenerationItem(video=video, actor=actor, variant=variant)
        for video in videos
        for actor in actors
        for variant in range(1, variants + 1)
    ]
