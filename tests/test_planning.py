from pathlib import Path

import pytest

from hfg.planning import GenerationItem, plan_generations


def touch_media(folder: Path, names: list[str]) -> None:
    folder.mkdir()
    for name in names:
        (folder / name).write_text("fixture", encoding="utf-8")


def test_plans_full_video_actor_variant_cartesian_product(tmp_path: Path) -> None:
    videos = tmp_path / "videos"
    actors = tmp_path / "actors"
    touch_media(videos, [f"video-{index:02d}.mp4" for index in range(10)])
    touch_media(actors, [f"actor-{index:02d}.jpg" for index in range(3)])

    items = plan_generations(videos, actors, variants=2)

    assert len(items) == 60
    assert items[0] == GenerationItem(videos / "video-00.mp4", actors / "actor-00.jpg", 1)
    assert items[1] == GenerationItem(videos / "video-00.mp4", actors / "actor-00.jpg", 2)
    assert items[2] == GenerationItem(videos / "video-00.mp4", actors / "actor-01.jpg", 1)
    assert items[-1] == GenerationItem(videos / "video-09.mp4", actors / "actor-02.jpg", 2)
    assert len({(item.video, item.actor, item.variant) for item in items}) == 60


@pytest.mark.parametrize(
    ("video_names", "actor_names", "message"),
    [
        ([], ["actor.jpg"], "No supported videos"),
        (["source.mp4"], [], "No supported actor images"),
    ],
)
def test_rejects_empty_supported_media_sets(
    tmp_path: Path,
    video_names: list[str],
    actor_names: list[str],
    message: str,
) -> None:
    videos = tmp_path / "videos"
    actors = tmp_path / "actors"
    touch_media(videos, video_names)
    touch_media(actors, actor_names)

    with pytest.raises(ValueError, match=message):
        plan_generations(videos, actors, variants=1)


def test_rejects_non_positive_variants(tmp_path: Path) -> None:
    videos = tmp_path / "videos"
    actors = tmp_path / "actors"
    touch_media(videos, ["source.mp4"])
    touch_media(actors, ["actor.jpg"])

    with pytest.raises(ValueError, match="Variants must be at least 1"):
        plan_generations(videos, actors, variants=0)


@pytest.mark.parametrize("folder_name", ["video_dir", "actor_dir"])
@pytest.mark.parametrize("path_kind", ["missing", "file"])
def test_rejects_paths_that_are_not_directories(tmp_path: Path, folder_name: str, path_kind: str) -> None:
    videos = tmp_path / "videos"
    actors = tmp_path / "actors"
    touch_media(videos, ["source.mp4"])
    touch_media(actors, ["actor.jpg"])
    invalid = tmp_path / f"invalid-{folder_name}"
    if path_kind == "file":
        invalid.write_text("not a directory", encoding="utf-8")
    if folder_name == "video_dir":
        videos = invalid
    else:
        actors = invalid

    with pytest.raises(ValueError, match=f"{folder_name} must be an existing directory"):
        plan_generations(videos, actors, variants=1)
