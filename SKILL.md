---
name: gpt-image-prompt-lib
description: Match a user's image-generation intent against a curated library of real-world gpt-image-2 prompts, synthesize a tailored prompt, and directly invoke the image_gen tool. Use when the user describes a vague or partially-specified image request (subject + usage hint, possibly missing style) and would benefit from style-matched reference cases — especially for Chinese-context scenes (小红书配图, 海报, 人物立绘) where imagegen's default English templates fall short. Do not use when the user already provides a fully detailed prompt; defer to imagegen in that case.
---

# gpt-image-prompt-lib

Turn a vague image-generation intent into a gpt-image-2 prompt by borrowing a skeleton from a curated case library, then call `image_gen` directly. No manual copy-paste.

## When to use

Use this skill when the user's request has a clear subject and some usage hint, but the style/aesthetic is under-specified — for example:
- "帮我生成广州春天小红书配图"
- "来一张赛博女孩立绘"
- "给我做个 App 首页 UI 概念图"

Do NOT use this skill when:
- The user already supplied a fully detailed prompt → call `image_gen` directly.
- The user wants to edit an existing image → use `imagegen`'s edit mode.
- The user asks about the case library itself (e.g., "show me all poster cases") → just read and summarize `references/case-index.md`.

## Workflow

### Step 0. Auto-check for upstream updates

Before Step 1, run `python scripts/check_updates.py` (1h cache; ~7s live / <50ms cached). Parse its JSON output:

- **All sources `fresh` or `offline`** → continue to Step 1.
- **Any source `stale`** → run `python scripts/sync_cases.py` to pull new cases. New cases arrive with empty tags.
- **If `references/case-index.md` now contains any line with empty tags** (format ends with ` |  | `) → ask the user once: "发现 N 条新 case 未打标，要我现在打吗？（几十秒）"
  - If yes → read each new case's prompt from `references/case-library.md`, pick 3-7 tags per case from `scripts/tag-vocabulary.yaml` (strict whitelist, lowercase), then update both reference files.
  - If no → continue; untagged cases still surface by title/category but won't match tag queries in Step 3.

Keep Step 0's output terse: one line like `Sources fresh ✓` or `Synced 35 new cases from anilmatcha`. Don't flood the chat.

### Step 1. Extract intent

From the user's message, extract:
- `subject` — what the image is of
- `usage_hint` — where it will be used (小红书 / 公众号 / 海报 / UI / 头像 / 通用)
- `style_hint` — explicit style words if the user mentioned any (赛博 / 胶片 / 扁平 / 水彩 / ...)
- `aspect_ratio` — infer from usage per this mapping:
  - 小红书 → 9:16
  - 公众号封面 → 16:9
  - 头像 / icon → 1:1
  - 海报 → 2:3
  - App UI → 9:16
  - 未指定 → inherit from matched case
- `language` — 中文 vs English (affects region-affinity)

### Step 2. Read the case index

Read `references/case-index.md`. Each line has the format:
```
- [{id}] {category} | {tag1,tag2,...} | {title} (@{author})
```

This is a small (~3-5 KB) scan, not an LLM embedding search.

### Step 3. Rank candidates by this priority

- **P1 — usage_hint alignment:** lock the `category` first. `小红书/海报` → `poster`; `立绘/人物/三视图` → `character`; `App/UI/界面` → `ui`; `头像/写真` → `portrait`; `游戏截图/game screenshot` → `game`; `图片编辑/风格迁移/局部修改` → `editing`; `信息图/数据可视化/infographic` → `infographic`; `comparison` is rarely what the user wants — avoid unless explicit.
- **P2 — style_hint alignment:** if the user gave style words, prefer cases whose tags match (direct or near-synonym).
- **P3 — subject-class affinity:** prefer cases whose tags or titles describe a similar subject class (city / portrait / product / food).
- **P4 — language/region affinity:** for Chinese requests, prefer cases with `chinese` region tag or Chinese authors.

### Step 4. Auto-pick top-1

Pick the single best candidate. If two candidates are essentially tied, use the first one but mention the alternative in one sentence ("备选：[id] title, 如果你想换就说一声").

### Step 5. Read the full case

From `references/case-library.md`, grep for `## [{chosen-id}]` and read that block until the next `## `. You now have the full original prompt and metadata.

### Step 6. Synthesize the final prompt

Build one single-paragraph natural-language prompt (gpt-image-2's native idiom — NOT a labeled schema):

1. **Anchor with the case's style DNA:** copy the case's style keywords, lighting, composition, material descriptors, and hard constraints (like "no watermark", "no text") verbatim or near-verbatim.
2. **Swap the subject:** replace subject-specific terms with the user's subject. If the case is "Korean idol at convenience store" and the user asked for "广州女孩春日街拍", swap "Korean idol / convenience store" → "Guangzhou girl / spring street".
3. **Merge usage cues:** if the aspect ratio matters, mention it naturally (e.g., "vertical 3:4 composition suitable for Xiaohongshu"). Do NOT add it as a label line.
4. **Keep it one paragraph.** gpt-image-2 prefers dense prose over structured fields.
5. **Preserve negative constraints from the case** (no watermark, no text, no plastic skin, etc.) at the end.

### Step 7. Show the reference and call image_gen

Output two things to the user, in this order:

1. A single line announcing the reference:
   ```
   本次参考：[portrait-01] Convenience Store Neon Portrait (@BubbleBrain) — 35mm-film, neon, night, cinematic
   ```

2. Then invoke the built-in `image_gen` tool with the synthesized prompt. Follow `imagegen`'s default built-in mode conventions for save path:
   - If the image is preview/brainstorming, let it sit at `$CODEX_HOME/generated_images/...` and render inline.
   - If the user named a project destination, copy the result there after generation.

3. After generation, echo the synthesized prompt as a fenced block so the user can tweak it:
   ```
   生成用的 prompt（供你微调参考）：
   <paragraph>
   ```

### Step 8. Handle iteration

If the user says "换一个风格" or "用别的 case"：go back to Step 4 and pick top-2 instead.
If they say "XX 改成 YY": do a single-change rewrite of the prompt and regenerate.

## Inputs this skill reads
- `references/case-index.md` — always read in Step 2
- `references/case-library.md` — grep-read in Step 5

## What this skill outputs
- A reference case announcement (one line)
- A generated image (via `image_gen` tool)
- The synthesized prompt (for user reference)

## What this skill never does
- Ask the user to manually copy-paste the prompt — always call `image_gen` directly.
- Invent tags outside `scripts/tag-vocabulary.yaml`.
- Call the OpenAI API for tagging — Claude tags new cases directly (Step 0).
