from pathlib import Path

from hfg.media import discover_images, discover_videos


def test_discovers_supported_videos_case_insensitively(tmp_path: Path) -> None:
    (tmp_path / "a.mp4").write_text("", encoding="utf-8")
    (tmp_path / "b.MOV").write_text("", encoding="utf-8")
    (tmp_path / "c.webm").write_text("", encoding="utf-8")
    (tmp_path / "d.txt").write_text("", encoding="utf-8")

    assert [p.name for p in discover_videos(tmp_path)] == ["a.mp4", "b.MOV", "c.webm"]


def test_discovers_supported_actor_images(tmp_path: Path) -> None:
    (tmp_path / "a.jpg").write_text("", encoding="utf-8")
    (tmp_path / "b.jpeg").write_text("", encoding="utf-8")
    (tmp_path / "c.png").write_text("", encoding="utf-8")
    (tmp_path / "d.webp").write_text("", encoding="utf-8")
    (tmp_path / "e.gif").write_text("", encoding="utf-8")

    assert [p.name for p in discover_images(tmp_path)] == [
        "a.jpg",
        "b.jpeg",
        "c.png",
        "d.webp",
    ]
