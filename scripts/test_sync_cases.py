from pathlib import Path
from sync_cases import parse_readme, Case

FIXTURE = Path(__file__).parent / "fixtures" / "sample-readme.md"


def test_parses_three_cases():
    cases = parse_readme(FIXTURE.read_text())
    assert len(cases) == 3


def test_case_fields():
    cases = parse_readme(FIXTURE.read_text())
    c = cases[0]
    assert c.id == "portrait-01"
    assert c.category == "portrait"
    assert c.title == "Neon Portrait"
    assert c.author == "alice"
    assert c.url == "https://x.com/alice/status/1"
    assert c.image_path == "./images/portrait_case1/output.jpg"
    assert "harsh neon light" in c.prompt


def test_category_resets_case_numbering():
    cases = parse_readme(FIXTURE.read_text())
    poster = [c for c in cases if c.category == "poster"]
    assert len(poster) == 1
    assert poster[0].id == "poster-01"


def test_missing_image_is_none():
    cases = parse_readme(FIXTURE.read_text())
    c = cases[1]  # Minimal Portrait, no image
    assert c.image_path is None


def test_duplicate_case_numbers_get_suffixed():
    fixture = """## Portrait & Photography Cases

### Case 1: [First](https://x.com/a/status/1) (by [@a](https://x.com/a))

**Prompt:**

```
prompt one
```

### Case 1: [Duplicate](https://x.com/b/status/2) (by [@b](https://x.com/b))

**Prompt:**

```
prompt two
```

### Case 1: [Triple](https://x.com/c/status/3) (by [@c](https://x.com/c))

**Prompt:**

```
prompt three
```
"""
    cases = parse_readme(fixture)
    assert [c.id for c in cases] == ["portrait-01", "portrait-01-2", "portrait-01-3"]


from sync_cases import render_index_line, render_library_entry


def _sample_case():
    return Case(
        id="portrait-01",
        category="portrait",
        title="Neon Portrait",
        author="alice",
        url="https://x.com/alice/status/1",
        prompt="harsh neon light, 35mm film",
        image_path="./images/portrait_case1/output.jpg",
        tags=["neon", "35mm-film", "portrait"],
    )


def test_render_index_line():
    line = render_index_line(_sample_case())
    assert line == "- [portrait-01] portrait | neon,35mm-film,portrait | Neon Portrait (@alice)"


def test_render_index_line_no_tags():
    c = _sample_case()
    c.tags = []
    line = render_index_line(c)
    assert "|  |" in line  # empty tag section still renders cleanly


def test_render_library_entry():
    entry = render_library_entry(_sample_case())
    assert "## [portrait-01] Neon Portrait" in entry
    assert "- category: portrait" in entry
    assert "- author: @alice" in entry
    assert "- source: https://x.com/alice/status/1" in entry
    assert "- tags: neon, 35mm-film, portrait" in entry
    assert "- image: ./images/portrait_case1/output.jpg" in entry
    assert "harsh neon light, 35mm film" in entry


from unittest.mock import patch
from sync_cases import (
    load_vocabulary,
    filter_tags,
    tag_case,
    VOCAB_FILE,
)


def test_load_vocabulary_flattens_categories():
    vocab = load_vocabulary(VOCAB_FILE)
    assert "neon" in vocab
    assert "35mm-film" in vocab
    assert "cinematic" in vocab
    # Category names themselves should not be in the flat set
    assert "mood" not in vocab
    assert "lighting" not in vocab


def test_filter_tags_drops_non_whitelist():
    vocab = {"neon", "35mm-film", "portrait"}
    raw = ["neon", "gibberish", "35mm-film", "Chinese_Idol"]
    assert filter_tags(raw, vocab) == ["neon", "35mm-film"]


def test_filter_tags_normalizes_case_and_spacing():
    vocab = {"neon", "35mm-film"}
    raw = ["  Neon ", "35MM-FILM", "neon"]  # dup + case + whitespace
    assert filter_tags(raw, vocab) == ["neon", "35mm-film"]


@patch("sync_cases._call_openai_for_tags")
def test_tag_case_uses_openai_and_filters(mock_call):
    mock_call.return_value = ["neon", "35mm-film", "hallucinated-tag", "portrait"]
    c = Case(id="x-01", category="portrait", title="t", author="a",
             url="u", prompt="some prompt")
    vocab = {"neon", "35mm-film", "portrait"}
    tag_case(c, vocab)
    assert c.tags == ["neon", "35mm-film", "portrait"]
    mock_call.assert_called_once()


from sync_cases import apply_tagger_mode


def test_manual_mode_leaves_tags_empty():
    c = Case(id="x-01", category="c", title="t", author="a", url="u", prompt="p")
    apply_tagger_mode([c], mode="manual", vocab=set(), existing_tags={})
    assert c.tags == []


@patch("sync_cases._call_openai_for_tags", return_value=["neon"])
def test_llm_mode_overwrites(mock_call):
    c = Case(id="x-01", category="c", title="t", author="a", url="u",
             prompt="p", tags=["old"])
    apply_tagger_mode([c], mode="llm", vocab={"neon"},
                      existing_tags={"x-01": ["old"]})
    assert c.tags == ["neon"]


@patch("sync_cases._call_openai_for_tags")
def test_hybrid_mode_preserves_existing(mock_call):
    c = Case(id="x-01", category="c", title="t", author="a", url="u", prompt="p")
    apply_tagger_mode([c], mode="hybrid", vocab={"neon"},
                      existing_tags={"x-01": ["neon", "portrait"]})
    assert c.tags == ["neon", "portrait"]
    mock_call.assert_not_called()  # hybrid skips LLM when tags already exist


@patch("sync_cases._call_openai_for_tags", return_value=["neon"])
def test_hybrid_mode_tags_new_cases(mock_call):
    c = Case(id="x-02", category="c", title="t", author="a", url="u", prompt="p")
    apply_tagger_mode([c], mode="hybrid", vocab={"neon"},
                      existing_tags={"x-01": ["old"]})  # x-02 not in existing
    assert c.tags == ["neon"]
    mock_call.assert_called_once()
