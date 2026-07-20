from hfg.prompts import DEFAULT_RECREATION_PROMPT


def test_default_prompt_describes_reference_recreation() -> None:
    assert "reference video's pacing" in DEFAULT_RECREATION_PROMPT
    assert "actor shown in the image reference" in DEFAULT_RECREATION_PROMPT
    assert "natural handheld smartphone footage" in DEFAULT_RECREATION_PROMPT
    assert "Do not include visible text" in DEFAULT_RECREATION_PROMPT
    assert "Variant" not in DEFAULT_RECREATION_PROMPT
