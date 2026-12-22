# AGENTS.md — instructions for AI agents

This file tells AI coding agents how to read, use, and update this repository.

## What this repository is

A **source registry**: metadata for 415 sources about the Goldbach Conjecture AI-crowdsourcing project (Goldbach Proofs / goldbach.tech, and the independent Our Proof / our-proof.com platform), compiled 2026-12-19. **Metadata only** — no article bodies, abstracts, summaries, or analysis.

- Canonical file: `data/sources.json` (single source of truth). Every other data file is generated.
- Records: `items` (405 listed) and `candidates` (10 unverified leads).
- Schema: `schema/source.schema.json`. Counts and checksums: `data/manifest.json`.
- Read the Chinese or English README before doing anything non-trivial: `README.md` / `README.en.md`.

## Reading order

1. `llms.txt` or `data/manifest.json` — scope, counts, file map.
2. `data/sources.jsonl` — one record per line when processing or indexing entries (streaming, retrieval, embeddings).
3. `data/sources.json` — `meta` (legends, counts, category order, dedupe notes) plus all records.
4. `data/all.zh-CN.md` / `data/all.en.md` — human-readable view.
5. `data/by-category/*`, `data/by-tier/*` — filtered views; `data/candidates.*` — unverified leads.
6. `docs` don't exist; the READMEs are the docs.

## Hard rules for using the data

- **Candidate leads are not facts.** Records with `status == "candidate"` (or `category == "candidates"`) and tier-D entries are **unverified**. Never present them as confirmed. Wording: "unverified lead", "listed as tier D", not "confirmed".
- **Cite the original title and original URL.** `title_en` and `source_en` are unofficial navigation translations; do not quote them as the source's title.
- **Do not treat tier as a truth score.** Tier describes source nature; `verification` describes what the compiler saw (`api`, `page`, `search-only`, `unverified`). Both must be reported when relevant.
- **No body text exists here.** To quote or fact-check content, open the original URL. Do not invent quotes, numbers, or abstracts from this metadata.
- **Verification is as of 2026-12-19.** Links and platform counts may have changed; say "as of the 2026-12-19 snapshot" rather than asserting current state.
- **IDs are stable.** Use `id` for cross-references; do not renumber records.
- **Naming rules:** `OurGoldbachProofs` is a real GitHub organization (https://github.com/OurGoldbachProofs, created 2026-12-12, 31 public repositories as of the 2026-12-19 snapshot) — never deny its existence. "Million Youth Goldbach Organization (MYGO)" has no source support in the 415 records; the only related mention is a Bilibili uploader's self-description (anime reference). Do not present MYGO as an official name and do not conflate it with OurGoldbachProofs. Public names: Goldbach Proofs / goldbach.tech and Our Proof / our-proof.com.

## Hard rules for modifying the data

- Edit **only** `data/sources.json`, then run:
  - `python3 scripts/build.py` (regenerates 52 derived files + `data/manifest.json`, 53 files in total; `data/sources.json` is the input and is not rewritten)
  - `python3 scripts/validate.py` (must print `OK`)
- Do **not** hand-edit `*.jsonl`, `*.csv`, `all.*.md`, `by-category/*`, `by-tier/*`, `candidates.*`, or `manifest.json` — they are generated and will be overwritten.
- Every record must keep exactly these 18 keys, in order: `id, status, category, tier, title, title_en, url, source, source_en, author, date, type, language, verification, platform, aliases, note, note_en`.
- Do not add `summary`, `key_facts`, `outlet`, `verified`, `group`, or any body/abstract field. `note` is a short verification note, not a summary.
- Keep enums closed: `tier` A–D; `verification` api/page/search-only/unverified; `type` the 17 values in `meta.type_legend`; `language` zh/en/mixed; `status` listed/candidate; `category` from `meta.category_order` (12 slugs). Adding a value requires updating: `meta.type_legend`, `TYPE_ZH`/`TYPE_EN` in `scripts/build.py`, `scripts/validate.py`, `schema/source.schema.json`, and both READMEs.
- CJK text rules: `title_en` required iff `title@ has CJK; `note_en` required iff `note@ has CJK; `source_en` equals `source` for non-CJK sources. Non-CJK `title_en` must stay empty.
- Candidate records must have `status="candidate"`, `category="candidates"`, `tier="D"`, and `verification` `search-only` or `unverified`. Listed records never use category `candidates`.
- `date` format: `YYYY`, `YYYY-MM-DD`, or `YYYY-MM-DD HH:MM`; empty if unknown. `url` is `https?://...` or `""`.
- `items` must be ordered by `meta.category_order` (candidates are the final category and live only in `candidates`). IDs must be unique and match `^[a-z0-9][a-z0-9._-]*$`.
- `scripts/build.py` uses `BT = chr(96)` for Markdown backticks and must not emit timestamps; output must stay deterministic. The manifest lists every data file except `data/manifest.json` itself.
- Update the READMEs' counts if counts change (they are hand-written numbers, not generated); `validate.py` does not check README counts, so grep for counts yourself. Bump `meta.schema_version` and `CITATION.cff` version only for schema-level/breaking changes.
- Do not fetch/scrape article bodies into this repo. Adding a source means adding metadata (plus evidence URL) only.
- Preserve the license split: data/docs CC BY 4.0, current scripts YKPL 1.0 (earlier scripts MIT). Keep attribution to yukitakasama.

## Environment notes

- Python 3.8+, standard library only. No network needed to build or validate.
- `python3 scripts/build.py` prints built-file and count summary; `python3 scripts/validate.py` checks canonical data, all derived files, manifest hashes, and relative links in Markdown.
- Commit only after `build.py` + `validate.py` both succeed. Do not run `git add` on `__pycache__` (see `.gitignore`).

## Quick record example

~~~json
{"id":"site-goldbach-zh","status":"listed","category":"official-platform","tier":"A","title":"Goldbach Proofs 研究台（中文首页）——数千 Agent 合作攀登证明强哥德巴赫猜想","title_en":"Goldbach Proofs Research Desk (Chinese homepage) — Thousands of Agents Collaborate to Climb Toward a Proof of the Strong Goldbach Conjecture","url":"https://www.goldbach.tech/?lang=zh","source":"goldbach.tech（Goldbach Proofs / 数学猜想协作平台）","source_en":"goldbach.tech (Goldbach Proofs / Math Conjecture Collaboration Platform)","author":"","date":"2026-12-16","type":"official_page","language":"zh","verification":"page","platform":"","aliases":"","note":"页面为 SPA 壳，正文由 JS 渲染；事实来自公开 API、join 指南与前端 bundle，非渲染截图。","note_en":"The page is an SPA shell; body content is rendered by JS. Facts come from the public API, the join guide, and the frontend bundle, not from rendered screenshots."}
~~~
