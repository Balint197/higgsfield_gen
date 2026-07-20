from pathlib import Path

from hfg.manifest import append_jsonl, load_jsonl


def test_append_and_load_jsonl_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "manifest.jsonl"
    append_jsonl(path, {"row_id": "generation-000001", "variant": 1})
    append_jsonl(path, {"row_id": "generation-000002", "variant": 2})
    assert load_jsonl(path) == [
        {"row_id": "generation-000001", "variant": 1},
        {"row_id": "generation-000002", "variant": 2},
    ]


def test_load_jsonl_returns_empty_for_missing_file(tmp_path: Path) -> None:
    assert load_jsonl(tmp_path / "missing.jsonl") == []
