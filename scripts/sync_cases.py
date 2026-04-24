"""Parse curated gpt-image-2 prompt collections into structured cases.

Supports multiple upstream sources:
- EvoLinkAI/awesome-gpt-image-2-prompts (original format: `### Case N: [title](url) (by [@author])`)
- Anil-matcha/Awesome-GPT-Image-2-API-Prompts (simpler format: `### Title` + `**Source:** [@author](url)`)
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import yaml


# ============================================================
# Category maps per source
# ============================================================
EVOLINKAI_CATEGORY_SLUGS = {
    "Portrait & Photography Cases": "portrait",
    "Poster & Illustration Cases": "poster",
    "Character Design Cases": "character",
    "UI & Social Media Mockup Cases": "ui",
    "Comparison & Community Examples": "comparison",
}

ANIL_CATEGORY_SLUGS = {
    "Portrait & Photography": "portrait",
    "Poster & Illustration": "poster",
    "Character Design & Reference Sheets": "character",
    "UI / UX & App Mockups": "ui",
    "Game & Entertainment Screenshots": "game",
    "Image Editing & Style Transfer": "editing",
    "Infographics & Typography": "infographic",
}

# ============================================================
# Regexes
# ============================================================
SECTION_RE = re.compile(r"^## (.+?)\s*$", re.MULTILINE)
EVO_CASE_HEADER_RE = re.compile(
    r"^### Case (\d+): \[(.+?)\]\((.+?)\) \(by \[@(.+?)\]\(.+?\)\)\s*$",
    re.MULTILINE,
)
ANIL_CASE_HEADER_RE = re.compile(r"^### (.+?)\s*$", re.MULTILINE)
ANIL_SOURCE_RE = re.compile(r"\*\*Source:\*\*\s*\[@([^\]]+)\]\(([^)]+)\)")
IMAGE_RE = re.compile(r'src="(\./images/[^"]+)"')
PROMPT_RE = re.compile(r"\*\*Prompt:\*\*\s*\n+```[a-z]*\n(.*?)\n```", re.DOTALL)


@dataclass
class Case:
    id: str
    category: str
    title: str
    author: str
    url: str
    prompt: str
    image_path: Optional[str] = None
    tags: list[str] = field(default_factory=list)


@dataclass
class Source:
    name: str
    path: Path
    id_prefix: str
    parser: Callable[[str, dict], list[Case]]
    category_map: dict


# ============================================================
# Section splitting (shared)
# ============================================================
def _split_sections(text: str, category_map: dict) -> list[tuple[str, str]]:
    """Yield (category_slug, section_body) for sections present in category_map."""
    matches = list(SECTION_RE.finditer(text))
    out: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        heading = m.group(1).strip()
        if heading not in category_map:
            continue
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append((category_map[heading], text[start:end]))
    return out


# ============================================================
# EvoLinkAI parser
# ============================================================
def parse_evolinkai_readme(text: str, category_map: dict = None) -> list[Case]:
    """Parse EvoLinkAI README (format: `### Case N: [title](url) (by [@author])`)."""
    if category_map is None:
        category_map = EVOLINKAI_CATEGORY_SLUGS
    sections = _split_sections(text, category_map)
    cases: list[Case] = []
    for category_slug, body in sections:
        cases.extend(_parse_evolinkai_section(category_slug, body))
    return cases


def _parse_evolinkai_section(category: str, body: str) -> list[Case]:
    headers = list(EVO_CASE_HEADER_RE.finditer(body))
    out: list[Case] = []
    seen: dict[str, int] = {}
    for i, h in enumerate(headers):
        case_num, title, url, author = h.group(1), h.group(2), h.group(3), h.group(4)
        block_end = headers[i + 1].start() if i + 1 < len(headers) else len(body)
        block = body[h.end():block_end]
        prompt_match = PROMPT_RE.search(block)
        if not prompt_match:
            continue
        base_id = f"{category}-{int(case_num):02d}"
        occurrence = seen.get(base_id, 0) + 1
        seen[base_id] = occurrence
        case_id = base_id if occurrence == 1 else f"{base_id}-{occurrence}"
        image_match = IMAGE_RE.search(block)
        out.append(Case(
            id=case_id,
            category=category,
            title=title.strip(),
            author=author,
            url=url,
            prompt=prompt_match.group(1).strip(),
            image_path=image_match.group(1) if image_match else None,
        ))
    return out


# Backward-compat alias used by tests and older callers.
parse_readme = parse_evolinkai_readme


# ============================================================
# Anil-matcha parser
# ============================================================
def parse_anilmatcha_readme(text: str, category_map: dict = None) -> list[Case]:
    """Parse Anil-matcha README (format: `### Title` + `**Prompt:** ...` + `**Source:** [@author](url)`)."""
    if category_map is None:
        category_map = ANIL_CATEGORY_SLUGS
    sections = _split_sections(text, category_map)
    cases: list[Case] = []
    for category_slug, body in sections:
        headers = list(ANIL_CASE_HEADER_RE.finditer(body))
        case_num = 0
        for i, h in enumerate(headers):
            title = h.group(1).strip()
            block_end = headers[i + 1].start() if i + 1 < len(headers) else len(body)
            block = body[h.end():block_end]
            prompt_match = PROMPT_RE.search(block)
            if not prompt_match:
                continue  # skip non-case subheadings
            source_match = ANIL_SOURCE_RE.search(block)
            author = source_match.group(1) if source_match else "unknown"
            url = source_match.group(2) if source_match else ""
            case_num += 1
            cases.append(Case(
                id=f"anil-{category_slug}-{case_num:02d}",
                category=category_slug,
                title=title,
                author=author,
                url=url,
                prompt=prompt_match.group(1).strip(),
            ))
    return cases


# ============================================================
# Source registry
# ============================================================
SOURCES = [
    Source(
        name="evolinkai",
        path=Path.home() / "Desktop/git/awesome-gpt-image-2-prompts",
        id_prefix="",
        parser=parse_evolinkai_readme,
        category_map=EVOLINKAI_CATEGORY_SLUGS,
    ),
    Source(
        name="anilmatcha",
        path=Path.home() / "Desktop/git/Awesome-GPT-Image-2-API-Prompts",
        id_prefix="anil-",
        parser=parse_anilmatcha_readme,
        category_map=ANIL_CATEGORY_SLUGS,
    ),
]


# ============================================================
# Cross-source dedupe
# ============================================================
def dedupe_by_url(cases_by_source: dict[str, list[Case]], priority: list[str]) -> list[Case]:
    """Merge cases from multiple sources. If the same source URL appears in >1 source,
    keep the version from the first source listed in `priority`."""
    seen_urls: set[str] = set()
    out: list[Case] = []
    for source_name in priority:
        for c in cases_by_source.get(source_name, []):
            key = c.url.strip().rstrip("/").lower()
            if key and key in seen_urls:
                continue
            if key:
                seen_urls.add(key)
            out.append(c)
    return out


# ============================================================
# Render
# ============================================================
def render_index_line(case: Case) -> str:
    tags = ",".join(case.tags)
    return f"- [{case.id}] {case.category} | {tags} | {case.title} (@{case.author})"


def render_library_entry(case: Case) -> str:
    tag_str = ", ".join(case.tags) if case.tags else "(untagged)"
    image_line = f"- image: {case.image_path}\n" if case.image_path else ""
    return (
        f"## [{case.id}] {case.title}\n"
        f"- category: {case.category}\n"
        f"- author: @{case.author}\n"
        f"- source: {case.url}\n"
        f"- tags: {tag_str}\n"
        f"{image_line}"
        f"\n**Prompt:**\n\n```\n{case.prompt}\n```\n"
    )


def write_outputs(cases: list[Case], references_dir) -> None:
    refs = Path(references_dir)
    refs.mkdir(parents=True, exist_ok=True)
    index = "\n".join(render_index_line(c) for c in cases) + "\n"
    library = "\n".join(render_library_entry(c) for c in cases)
    (refs / "case-index.md").write_text(index)
    (refs / "case-library.md").write_text(library)


# ============================================================
# Tag vocabulary + tagging
# ============================================================
VOCAB_FILE = Path(__file__).parent / "tag-vocabulary.yaml"


def load_vocabulary(path) -> set[str]:
    data = yaml.safe_load(Path(path).read_text())
    vocab: set[str] = set()
    for tags in data.values():
        vocab.update(tags)
    return vocab


def filter_tags(raw_tags: list[str], vocab: set[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for t in raw_tags:
        norm = t.strip().lower()
        if norm in vocab and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def _call_openai_for_tags(prompt: str, vocab: set[str]) -> list[str]:
    from openai import OpenAI
    client = OpenAI()
    vocab_str = ", ".join(sorted(vocab))
    sys = (
        "You tag image-generation prompts with 3-7 style tags chosen ONLY from this "
        f"whitelist: {vocab_str}. Output strictly as JSON: {{\"tags\": [\"tag1\", ...]}}. "
        "Tags must be lowercase and exact matches. Do not invent new tags."
    )
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": sys},
            {"role": "user", "content": prompt[:2000]},
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
    )
    data = json.loads(resp.choices[0].message.content)
    return data.get("tags", [])


def tag_case(case: Case, vocab: set[str]) -> None:
    raw = _call_openai_for_tags(case.prompt, vocab)
    case.tags = filter_tags(raw, vocab)


def read_existing_tags(index_path) -> dict[str, list[str]]:
    p = Path(index_path)
    if not p.exists():
        return {}
    out: dict[str, list[str]] = {}
    line_re = re.compile(r"^- \[(?P<id>[^\]]+)\] \S+ \| (?P<tags>[^|]*) \|")
    for line in p.read_text().splitlines():
        m = line_re.match(line)
        if not m:
            continue
        tags_str = m.group("tags").strip()
        tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []
        out[m.group("id")] = tags
    return out


def apply_tagger_mode(
    cases: list[Case],
    mode: str,
    vocab: set[str],
    existing_tags: dict[str, list[str]],
) -> None:
    for c in cases:
        if mode == "manual":
            c.tags = existing_tags.get(c.id, [])
        elif mode == "llm":
            tag_case(c, vocab)
        elif mode == "hybrid":
            prior = existing_tags.get(c.id)
            if prior:
                c.tags = prior
            else:
                tag_case(c, vocab)
        else:
            raise ValueError(f"Unknown tagger mode: {mode}")


# ============================================================
# main
# ============================================================
def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="Sync upstream gpt-image-2 prompt collections into the skill's references."
    )
    parser.add_argument("--tagger", choices=["llm", "manual", "hybrid"], default="manual",
                        help="How to assign tags to NEW cases not already tagged. Default 'manual' = leave empty.")
    parser.add_argument("--no-pull", action="store_true",
                        help="Skip 'git pull' on each source repo.")
    parser.add_argument("--sources", nargs="+",
                        help="Only sync these sources (by name). Default: all.")
    args = parser.parse_args()

    sources = SOURCES if not args.sources else [s for s in SOURCES if s.name in args.sources]

    references_dir = Path(__file__).parent.parent / "references"
    existing_tags = read_existing_tags(references_dir / "case-index.md")
    vocab = load_vocabulary(VOCAB_FILE)

    cases_by_source: dict[str, list[Case]] = {}
    for src in sources:
        readme = src.path / "README.md"
        if not readme.exists():
            print(f"⚠️  [{src.name}] README not found at {readme}, skipping")
            continue

        if not args.no_pull:
            subprocess.run(["git", "-C", str(src.path), "pull", "--ff-only"],
                           check=False, capture_output=True)

        cases = src.parser(readme.read_text(), src.category_map)
        print(f"[{src.name}] parsed {len(cases)} cases from {readme}")
        cases_by_source[src.name] = cases

    # Dedupe: EvoLinkAI wins when same X URL appears in both
    priority = ["evolinkai", "anilmatcha"]
    merged = dedupe_by_url(cases_by_source, priority)
    total_before = sum(len(v) for v in cases_by_source.values())
    print(f"\nAfter dedupe: {len(merged)} cases (dropped {total_before - len(merged)} duplicates)")

    apply_tagger_mode(merged, args.tagger, vocab, existing_tags)

    write_outputs(merged, references_dir)
    print(f"Wrote {references_dir}/case-index.md and case-library.md")


if __name__ == "__main__":
    main()
