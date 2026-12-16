#!/usr/bin/env python3
"""Regenerate every derived file from data/sources.json.

Usage:
    python3 scripts/build.py

data/sources.json is the single canonical input. This script rewrites:
  - data/sources.jsonl, data/sources.csv
  - data/all.zh-CN.md, data/all.en.md
  - data/candidates.jsonl, data/candidates.zh-CN.md, data/candidates.en.md
  - data/by-category/<slug>.{jsonl,zh-CN.md,en.md}
  - data/by-tier/<A|B|C|D>.{jsonl,zh-CN.md,en.md}
  - data/manifest.json (counts, file list, sha256 checksums)

Only the Python standard library is required. Output is deterministic.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REPO_URL = "https://github.com/yukitakasama/goldbach-sources"
RAW_BASE = "https://raw.githubusercontent.com/yukitakasama/goldbach-sources/main"
BT = chr(96)

FIELDS = [
    "id", "status", "category", "tier",
    "title", "title_en",
    "url", "source", "source_en", "author", "date",
    "type", "language", "verification", "platform",
    "aliases", "note", "note_en",
]

CATEGORIES = [
    {
        "slug": "official-platform",
        "group": "official-site",
        "name_zh": "官方平台与公开接口",
        "name_en": "Official platform & APIs",
        "prefix": "01",
    },
    {
        "slug": "github-orgs",
        "group": "github-org",
        "name_zh": "GitHub 组织与官方账号",
        "name_en": "GitHub organizations & official accounts",
        "prefix": "02",
    },
    {
        "slug": "github-repos",
        "group": "github-repo",
        "name_zh": "官方 GitHub 仓库",
        "name_en": "Official GitHub repositories",
        "prefix": "03",
    },
    {
        "slug": "ecosystem-repos",
        "group": "ecosystem",
        "name_zh": "生态与背景仓库",
        "name_en": "Ecosystem & background repositories",
        "prefix": "04",
    },
    {
        "slug": "papers",
        "group": "paper",
        "name_zh": "项目预印本",
        "name_en": "Project preprints",
        "prefix": "05",
    },
    {
        "slug": "background-papers",
        "group": "background-paper",
        "name_zh": "背景论文与文献",
        "name_en": "Background papers & literature",
        "prefix": "06",
    },
    {
        "slug": "zenodo",
        "group": "zenodo",
        "name_zh": "Zenodo 归档",
        "name_en": "Zenodo archives",
        "prefix": "07",
    },
    {
        "slug": "english-community",
        "group": "english-media",
        "name_zh": "英文社区（Hacker News）",
        "name_en": "English-language community (Hacker News)",
        "prefix": "08",
    },
    {
        "slug": "community-channels",
        "group": "community",
        "name_zh": "社区渠道（微信 / QQ）",
        "name_en": "Community channels (WeChat / QQ)",
        "prefix": "09",
    },
    {
        "slug": "chinese-media",
        "group": "cn-media",
        "name_zh": "中文媒体报道与评论",
        "name_en": "Chinese media coverage & commentary",
        "prefix": "10",
    },
    {
        "slug": "social-video",
        "group": "social-video",
        "name_zh": "视频与社交平台",
        "name_en": "Video & social platforms",
        "prefix": "11",
    },
]
CATEGORY_BY_SLUG = {c["slug"]: c for c in CATEGORIES}
CATEGORY_BY_GROUP = {c["group"]: c["slug"] for c in CATEGORIES}
CATEGORY_SLUGS = [c["slug"] for c in CATEGORIES] + ["candidates"]
TIERS = ["A", "B", "C", "D"]
TYPE_VALUES = [
    "repo", "video", "dataset", "repost", "article", "commentary", "paper",
    "post", "official_page", "other", "social", "news", "blog", "question",
    "answer", "video-article", "video-or-note",
]
VERIFICATION_VALUES = ["api", "page", "search-only", "unverified"]
LANGUAGE_VALUES = ["zh", "en", "mixed"]
STATUS_VALUES = ["listed", "candidate"]

TIER_INFO = {
    "A": {
        "zh": "一手官方/项目方原始材料（官网、API、官方仓库、原始报道）",
        "en": "primary official or project-originated material (official sites, APIs, official repositories, original reporting)",
    },
    "B": {
        "zh": "预印本、Zenodo 归档、官方组织仓库、生态仓库、背景论文、项目关联内容",
        "en": "preprints, Zenodo archives, official organization repositories, ecosystem repositories, background papers, and project-related content",
    },
    "C": {
        "zh": "转载、评论、自媒体、社区讨论、二手报道",
        "en": "reposts, commentary, self-media, community discussion, and secondhand reporting",
    },
    "D": {
        "zh": "未核实、仅搜索摘要、个人推测或存疑条目",
        "en": "unverified, search-snippet-only, personal speculation, or doubtful entries",
    },
}
VERIFICATION_INFO = {
    "api": ("API 实测", "verified via API"),
    "page": ("页面可达", "page fetched"),
    "search-only": ("仅搜索摘要", "search snippet only"),
    "unverified": ("未核实", "unverified"),
}
TYPE_ZH = {
    "repo": "仓库",
    "video": "视频",
    "dataset": "数据集",
    "repost": "转载",
    "article": "文章",
    "commentary": "评论",
    "paper": "论文",
    "post": "帖子",
    "official_page": "官方页面",
    "other": "其他",
    "social": "社交平台帖",
    "news": "新闻",
    "blog": "博客",
    "question": "问题",
    "answer": "回答",
    "video-article": "视频专栏文章",
    "video-or-note": "视频/笔记",
}
TYPE_EN = {
    "repo": "repository",
    "video": "video",
    "dataset": "dataset",
    "repost": "repost",
    "article": "article",
    "commentary": "commentary",
    "paper": "paper",
    "post": "post",
    "official_page": "official page",
    "other": "other",
    "social": "social post",
    "news": "news",
    "blog": "blog",
    "question": "question",
    "answer": "answer",
    "video-article": "video article",
    "video-or-note": "video or note",
}


def read_sources():
    raw = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
    return raw["meta"], raw["items"], raw["candidates"]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_bytes(rel: str, data: bytes):
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def md_escape(text: str) -> str:
    text = (text or "").replace("\r", " ").replace("\n", " ")
    for ch in ("\\", BT, "*", "_", "[", "]", "<", ">"):
        text = text.replace(ch, "\\" + ch)
    return text.strip()


def md_link(rec, lang: str) -> str:
    title = rec["title_en"] if lang == "en" else rec["title"]
    if not title:
        title = rec["title_en"] or rec["title"] or rec["id"]
    escaped = md_escape(title)
    if rec["url"]:
        return "[" + escaped + "](<" + rec["url"] + ">)"
    return escaped


def item_line(rec, lang: str) -> str:
    if lang == "zh":
        source = rec["source"] or "来源未注明"
        date = rec["date"] or "日期不详"
        tier = rec["tier"] + " 级"
        typ = TYPE_ZH.get(rec["type"], rec["type"])
        verification = VERIFICATION_INFO[rec["verification"]][0]
        note = rec["note"]
        note_label = "备注："
    else:
        source = rec["source_en"] or rec["source"] or "source unknown"
        date = rec["date"] or "date unknown"
        tier = "tier " + rec["tier"]
        typ = TYPE_EN.get(rec["type"], rec["type"])
        verification = VERIFICATION_INFO[rec["verification"]][1]
        note = rec["note_en"] or rec["note"]
        note_label = "Note: "
    parts = [source, date, tier, typ, verification]
    line = "- **" + BT + rec["id"] + BT + "** · " + md_link(rec, lang) + " — " + " · ".join(parts)
    if note:
        line += "\n  - " + note_label + md_escape(note)
    return line


def md_items(records, lang: str) -> str:
    return "\n".join(item_line(r, lang) for r in records) + "\n"


def render_all(meta, items, candidates, lang: str) -> str:
    compiled = meta["compiled"]
    n_items = len(items)
    n_cand = len(candidates)
    out = []
    if lang == "zh":
        out.append("# 哥德巴赫猜想 AI 众包 / Our Proof 信源总表")
        out.append("")
        out.append("> **中文版** · [English](all.en.md) · 编译日期 " + compiled
                   + " · " + str(n_items) + " 条信源 + " + str(n_cand) + " 条候选线索（未核实）")
        out.append("> 只收录信源元数据（标题、链接、来源、日期、类型、分级、核验方式与核验备注），不含正文、摘要或分析。")
        out.append("> [返回仓库主页](../README.md) · [JSONL](sources.jsonl) · [CSV](sources.csv) · [JSON](sources.json) · [JSON Schema](../schema/source.schema.json)")
        out.append("")
        out.append("## 目录")
        out.append("")
        for c in CATEGORIES:
            n = sum(1 for r in items if r["category"] == c["slug"])
            p = c["prefix"] + "-" + c["slug"]
            out.append("- " + c["prefix"] + " " + c["name_zh"] + "（" + str(n) + " 条）· [单独文件](by-category/" + p + ".zh-CN.md)")
        out.append("- 候选线索（未核实，" + str(n_cand) + " 条）· [单独文件](candidates.zh-CN.md)")
        out.append("")
        for c in CATEGORIES:
            recs = [r for r in items if r["category"] == c["slug"]]
            n = len(recs)
            p = c["prefix"] + "-" + c["slug"]
            out.append("## " + c["prefix"] + " " + c["name_zh"] + "（" + str(n) + " 条）")
            out.append("")
            out.append("> [单独文件](by-category/" + p + ".zh-CN.md) · [JSONL](by-category/" + p + ".jsonl)")
            out.append("")
            out.append(md_items(recs, "zh"))
        out.append("---")
        out.append("")
        out.append("## 候选线索（未核实，" + str(n_cand) + " 条）")
        out.append("")
        out.append("> 以下条目来自搜索摘要或未能打开，均未核实，层级均为 D；**不进入正文引用**。单独文件：[candidates.zh-CN.md](candidates.zh-CN.md)。")
        out.append("")
        out.append(md_items(candidates, "zh"))
        out.append("")
        out.append("---")
        out.append("")
        out.append("## 分级说明")
        out.append("")
        for t in TIERS:
            out.append("- **" + t + " 级**：" + TIER_INFO[t]["zh"])
        out.append("")
        out.append("## 核验方式")
        out.append("")
        for k in VERIFICATION_VALUES:
            out.append("- **" + BT + k + BT + "**：" + VERIFICATION_INFO[k][0] + "（核验日期 " + compiled + "）")
        out.append("")
        out.append("## 引用说明")
        out.append("")
        out.append("- 引用时优先使用原始标题与原始链接；中文条目的英文标题为非官方翻译，仅供检索，不作为引用标题。")
        out.append("- 本表是信源索引，不构成对条目内容真实性的背书；A/B/C/D 分级和核验方式见上。")
        out.append("- 候选线索（candidates）与 D 级条目不得作为已核实事实引用。")
        out.append("- 数据许可：[CC BY 4.0](../LICENSE)；完整说明见 [README.md](../README.md)。")
        out.append("")
        return "\n".join(out)
    out.append("# Goldbach Conjecture AI Crowdsourcing / Our Proof — Source Registry")
    out.append("")
    out.append("> **English** · [中文](all.zh-CN.md) · Compiled " + compiled
               + " · " + str(n_items) + " listed sources + " + str(n_cand) + " unverified candidate leads")
    out.append("> Metadata only (title, link, source, date, type, tier, verification, verification note). No article bodies, abstracts, or analysis are included.")
    out.append("> [Repository home](../README.en.md) · [JSONL](sources.jsonl) · [CSV](sources.csv) · [JSON](sources.json) · [JSON Schema](../schema/source.schema.json)")
    out.append("")
    out.append("## Contents")
    out.append("")
    for c in CATEGORIES:
        n = sum(1 for r in items if r["category"] == c["slug"])
        p = c["prefix"] + "-" + c["slug"]
        out.append("- " + c["prefix"] + " " + c["name_en"] + " (" + str(n) + ") · [separate file](by-category/" + p + ".en.md)")
    out.append("- Unverified candidate leads (" + str(n_cand) + ") · [separate file](candidates.en.md)")
    out.append("")
    for c in CATEGORIES:
        recs = [r for r in items if r["category"] == c["slug"]]
        n = len(recs)
        p = c["prefix"] + "-" + c["slug"]
        out.append("## " + c["prefix"] + " " + c["name_en"] + " (" + str(n) + ")")
        out.append("")
        out.append("> [Separate file](by-category/" + p + ".en.md) · [JSONL](by-category/" + p + ".jsonl)")
        out.append("")
        out.append(md_items(recs, "en"))
    out.append("---")
    out.append("")
    out.append("## Unverified candidate leads (" + str(n_cand) + ")")
    out.append("")
    out.append("> Leads from search snippets or pages that could not be opened. All are unverified, all are tier D, and **none should be cited as established fact**. Separate file: [candidates.en.md](candidates.en.md).")
    out.append("")
    out.append(md_items(candidates, "en"))
    out.append("")
    out.append("---")
    out.append("")
    out.append("## Tier legend")
    out.append("")
    for t in TIERS:
        out.append("- **Tier " + t + "**: " + TIER_INFO[t]["en"] + ".")
    out.append("")
    out.append("## Verification legend")
    out.append("")
    for k in VERIFICATION_VALUES:
        out.append("- **" + BT + k + BT + "**: " + VERIFICATION_INFO[k][1] + " (checked on " + compiled + ").")
    out.append("")
    out.append("## Citation notes")
    out.append("")
    out.append("- Cite the original title and original URL. English titles of Chinese-language sources are unofficial translations for navigation only.")
    out.append("- This registry is an index of sources, not an endorsement of their claims; see the tier and verification fields.")
    out.append("- Candidate leads and tier-D entries must not be cited as verified facts.")
    out.append("- Data license: [CC BY 4.0](../LICENSE); see [README.en.md](../README.en.md) for full notes.")
    out.append("")
    return "\n".join(out)


def render_category(cat, recs, lang: str, compiled: str) -> str:
    n = len(recs)
    p = cat["prefix"] + "-" + cat["slug"]
    out = []
    if lang == "zh":
        out.append("# " + cat["name_zh"] + "（" + str(n) + " 条）")
        out.append("")
        out.append("> 类别 " + BT + cat["slug"] + BT + " · " + str(n) + " 条 · 编译日期 " + compiled + " · [English](" + p + ".en.md)")
        out.append("> [返回总表](../all.zh-CN.md) · [JSONL](" + p + ".jsonl) · [README](../../README.md)")
        out.append("")
        out.append("> 只收录信源元数据，不含正文、摘要或分析。")
    else:
        out.append("# " + cat["name_en"] + " (" + str(n) + " entries)")
        out.append("")
        out.append("> Category " + BT + cat["slug"] + BT + " · " + str(n) + " entries · compiled " + compiled + " · [中文](" + p + ".zh-CN.md)")
        out.append("> [Back to all sources](../all.en.md) · [JSONL](" + p + ".jsonl) · [README](../../README.en.md)")
        out.append("")
        out.append("> Metadata only; no article bodies, abstracts, or analysis.")
    out.append("")
    out.append(md_items(recs, lang))
    return "\n".join(out)


def render_tier(tier: str, recs, compiled: str, lang: str) -> str:
    n = len(recs)
    out = []
    if lang == "zh":
        out.append("# " + tier + " 级信源（" + str(n) + " 条）")
        out.append("")
        out.append("> 层级 " + tier + "：" + TIER_INFO[tier]["zh"])
        out.append("> 编译日期 " + compiled + " · [English](" + tier + ".en.md) · [返回总表](../all.zh-CN.md) · [JSONL](" + tier + ".jsonl)")
        if tier == "D":
            out.append("> 注意：D 级已列信源之外，另有 10 条未核实候选线索，见 [candidates.zh-CN.md](../candidates.zh-CN.md)。")
    else:
        out.append("# Tier " + tier + " sources (" + str(n) + " entries)")
        out.append("")
        out.append("> Tier " + tier + ": " + TIER_INFO[tier]["en"] + ".")
        out.append("> Compiled " + compiled + " · [中文](" + tier + ".zh-CN.md) · [Back to all sources](../all.en.md) · [JSONL](" + tier + ".jsonl)")
        if tier == "D":
            out.append("> Note: in addition to the listed tier-D entries, there are 10 unverified candidate leads in [candidates.en.md](../candidates.en.md).")
    out.append("")
    out.append(md_items(recs, lang))
    return "\n".join(out)


def render_candidates(candidates, compiled: str, lang: str) -> str:
    n = len(candidates)
    out = []
    if lang == "zh":
        out.append("# 候选线索（未核实，" + str(n) + " 条）")
        out.append("")
        out.append("> **未核实线索，不进入正文引用。** 均来自搜索摘要或未能打开的页面，层级均为 D。")
        out.append("> 编译日期 " + compiled + " · [English](candidates.en.md) · [返回总表](all.zh-CN.md) · [JSONL](candidates.jsonl)")
        out.append("")
        out.append("> 只收录信源元数据；候选线索不代表已核实事实。")
    else:
        out.append("# Unverified candidate leads (" + str(n) + " entries)")
        out.append("")
        out.append("> **Unverified leads; do not cite them as established facts.** All come from search snippets or pages that could not be opened, and all are tier D.")
        out.append("> Compiled " + compiled + " · [中文](candidates.zh-CN.md) · [Back to all sources](all.en.md) · [JSONL](candidates.jsonl)")
        out.append("")
        out.append("> Metadata only; a candidate lead is not a verified fact.")
    out.append("")
    out.append(md_items(candidates, lang))
    return "\n".join(out)


def jsonl_bytes(records) -> bytes:
    lines = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in records]
    return ("\n".join(lines) + "\n").encode("utf-8")


def csv_bytes(records) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    for r in records:
        writer.writerow({k: r[k] for k in FIELDS})
    return buf.getvalue().encode("utf-8")


def main():
    meta, items, candidates = read_sources()
    compiled = meta["compiled"]
    all_records = items + candidates
    by_category = {c["slug"]: [r for r in items if r["category"] == c["slug"]] for c in CATEGORIES}
    by_tier = {t: [r for r in items if r["tier"] == t] for t in TIERS}

    generated_paths = []

    def emit(rel, data, entries, fmt, lang=None):
        write_bytes(rel, data)
        rec = {"path": rel, "format": fmt, "entries": entries, "bytes": len(data), "sha256": sha256_bytes(data)}
        if lang:
            rec["language"] = lang
        generated_paths.append(rec)

    source_bytes = (DATA / "sources.json").read_bytes()
    generated_paths.append({
        "path": "data/sources.json",
        "format": "json",
        "entries": len(all_records),
        "bytes": len(source_bytes),
        "sha256": sha256_bytes(source_bytes),
    })

    emit("data/sources.jsonl", jsonl_bytes(all_records), len(all_records), "jsonl")
    emit("data/sources.csv", csv_bytes(all_records), len(all_records), "csv")
    emit("data/all.zh-CN.md", render_all(meta, items, candidates, "zh").encode("utf-8"), len(all_records), "markdown", "zh")
    emit("data/all.en.md", render_all(meta, items, candidates, "en").encode("utf-8"), len(all_records), "markdown", "en")

    emit("data/candidates.jsonl", jsonl_bytes(candidates), len(candidates), "jsonl")
    emit("data/candidates.zh-CN.md", render_candidates(candidates, compiled, "zh").encode("utf-8"), len(candidates), "markdown", "zh")
    emit("data/candidates.en.md", render_candidates(candidates, compiled, "en").encode("utf-8"), len(candidates), "markdown", "en")

    for c in CATEGORIES:
        recs = by_category[c["slug"]]
        p = c["prefix"] + "-" + c["slug"]
        emit("data/by-category/" + p + ".jsonl", jsonl_bytes(recs), len(recs), "jsonl")
        emit("data/by-category/" + p + ".zh-CN.md", render_category(c, recs, "zh", compiled).encode("utf-8"), len(recs), "markdown", "zh")
        emit("data/by-category/" + p + ".en.md", render_category(c, recs, "en", compiled).encode("utf-8"), len(recs), "markdown", "en")

    for t in TIERS:
        recs = by_tier[t]
        emit("data/by-tier/" + t + ".jsonl", jsonl_bytes(recs), len(recs), "jsonl")
        emit("data/by-tier/" + t + ".zh-CN.md", render_tier(t, recs, compiled, "zh").encode("utf-8"), len(recs), "markdown", "zh")
        emit("data/by-tier/" + t + ".en.md", render_tier(t, recs, compiled, "en").encode("utf-8"), len(recs), "markdown", "en")

    def count_by(records, key):
        out = {}
        for r in records:
            out[r[key]] = out.get(r[key], 0) + 1
        return dict(sorted(out.items()))

    manifest = {
        "schema_version": meta["schema_version"],
        "compiled": compiled,
        "compiled_by": meta["compiled_by"],
        "license": meta["license"],
        "repository": REPO_URL,
        "canonical_source": "data/sources.json",
        "source_sha256": sha256_bytes(source_bytes),
        "counts": {
            "total": len(all_records),
            "listed": len(items),
            "candidates": len(candidates),
            "by_status": {"listed": len(items), "candidate": len(candidates)},
            "by_category": {c["slug"]: len(by_category[c["slug"]]) for c in CATEGORIES},
            "by_tier": {t: len(by_tier[t]) for t in TIERS},
            "candidates_by_tier": count_by(candidates, "tier"),
            "by_verification": count_by(all_records, "verification"),
            "by_language": count_by(all_records, "language"),
            "by_type": count_by(all_records, "type"),
        },
        "categories": [
            {
                "slug": c["slug"],
                "group": c["group"],
                "name_zh": c["name_zh"],
                "name_en": c["name_en"],
                "count": len(by_category[c["slug"]]),
                "jsonl": "data/by-category/" + c["prefix"] + "-" + c["slug"] + ".jsonl",
                "markdown_zh": "data/by-category/" + c["prefix"] + "-" + c["slug"] + ".zh-CN.md",
                "markdown_en": "data/by-category/" + c["prefix"] + "-" + c["slug"] + ".en.md",
            }
            for c in CATEGORIES
        ],
        "tiers": [
            {
                "tier": t,
                "count": len(by_tier[t]),
                "legend_zh": TIER_INFO[t]["zh"],
                "legend_en": TIER_INFO[t]["en"],
                "jsonl": "data/by-tier/" + t + ".jsonl",
                "markdown_zh": "data/by-tier/" + t + ".zh-CN.md",
                "markdown_en": "data/by-tier/" + t + ".en.md",
            }
            for t in TIERS
        ],
        "files": generated_paths,
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    write_bytes("data/manifest.json", manifest_bytes)

    print("Built", len(generated_paths) + 1, "files from data/sources.json")
    print("Counts:", json.dumps(manifest["counts"], ensure_ascii=False))


if __name__ == "__main__":
    main()
