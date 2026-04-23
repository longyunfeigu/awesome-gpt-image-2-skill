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
