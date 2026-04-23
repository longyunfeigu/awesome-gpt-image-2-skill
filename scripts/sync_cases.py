"""Parse awesome-gpt-image-2-prompts README into structured cases."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


CATEGORY_SLUGS = {
    "Portrait & Photography Cases": "portrait",
    "Poster & Illustration Cases": "poster",
    "Character Design Cases": "character",
    "UI & Social Media Mockup Cases": "ui",
    "Comparison & Community Examples": "comparison",
}

SECTION_RE = re.compile(r"^## (.+?)\s*$", re.MULTILINE)
CASE_HEADER_RE = re.compile(
    r"^### Case (\d+): \[(.+?)\]\((.+?)\) \(by \[@(.+?)\]\(.+?\)\)\s*$",
    re.MULTILINE,
)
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


def parse_readme(text: str) -> list[Case]:
    """Parse README text into a list of Case objects, preserving document order."""
    sections = _split_sections(text)
    cases: list[Case] = []
    for category_slug, body in sections:
        cases.extend(_parse_section_cases(category_slug, body))
    return cases


def _split_sections(text: str) -> list[tuple[str, str]]:
    """Yield (category_slug, section_body) for sections we care about."""
    matches = list(SECTION_RE.finditer(text))
    out: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        heading = m.group(1).strip()
        if heading not in CATEGORY_SLUGS:
            continue
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append((CATEGORY_SLUGS[heading], text[start:end]))
    return out


def _parse_section_cases(category: str, body: str) -> list[Case]:
    """Parse all cases within one section body. Dedupes IDs when upstream has duplicate Case numbers."""
    headers = list(CASE_HEADER_RE.finditer(body))
    out: list[Case] = []
    seen: dict[str, int] = {}
    for i, h in enumerate(headers):
        case_num, title, url, author = h.group(1), h.group(2), h.group(3), h.group(4)
        block_end = headers[i + 1].start() if i + 1 < len(headers) else len(body)
        block = body[h.end():block_end]
        prompt_match = PROMPT_RE.search(block)
        if not prompt_match:
            continue  # Skip cases without a prompt block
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
    from pathlib import Path
    refs = Path(references_dir)
    refs.mkdir(parents=True, exist_ok=True)
    index = "\n".join(render_index_line(c) for c in cases) + "\n"
    library = "\n".join(render_library_entry(c) for c in cases)
    (refs / "case-index.md").write_text(index)
    (refs / "case-library.md").write_text(library)


import json
from pathlib import Path

import yaml

VOCAB_FILE = Path(__file__).parent / "tag-vocabulary.yaml"


def load_vocabulary(path) -> set[str]:
    """Flatten the category->tags YAML into a single set of allowed tags."""
    data = yaml.safe_load(Path(path).read_text())
    vocab: set[str] = set()
    for tags in data.values():
        vocab.update(tags)
    return vocab


def filter_tags(raw_tags: list[str], vocab: set[str]) -> list[str]:
    """Normalize (strip, lowercase) and keep only whitelist tags, preserving order, deduped."""
    seen: set[str] = set()
    out: list[str] = []
    for t in raw_tags:
        norm = t.strip().lower()
        if norm in vocab and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def _call_openai_for_tags(prompt: str, vocab: set[str]) -> list[str]:
    """Ask OpenAI to pick 3-7 tags from the vocabulary for this prompt. Returns raw list."""
    from openai import OpenAI
    client = OpenAI()  # uses OPENAI_API_KEY from env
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
    """Tag a single case in place, filtering against the vocabulary."""
    raw = _call_openai_for_tags(case.prompt, vocab)
    case.tags = filter_tags(raw, vocab)
