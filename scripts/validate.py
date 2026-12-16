#!/usr/bin/env python3
"""Validate data/sources.json and every derived file.

Usage:
    python3 scripts/validate.py

Standard library only. Exits non-zero and prints each problem on failure.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

FIELDS = [
    "id", "status", "category", "tier",
    "title", "title_en",
    "url", "source", "source_en", "author", "date",
    "type", "language", "verification", "platform",
    "aliases", "note", "note_en",
]
CATEGORY_ORDER = [
    "official-platform", "github-orgs", "github-repos", "ecosystem-repos",
    "papers", "background-papers", "zenodo", "english-community",
    "community-channels", "chinese-media", "social-video", "candidates",
]
CATEGORY_GROUPS = {
    "official-platform": "official-site",
    "github-orgs": "github-org",
    "github-repos": "github-repo",
    "ecosystem-repos": "ecosystem",
    "papers": "paper",
    "background-papers": "background-paper",
    "zenodo": "zenodo",
    "english-community": "english-media",
    "community-channels": "community",
    "chinese-media": "cn-media",
    "social-video": "social-video",
}
CATEGORY_PREFIX = {
    "official-platform": "01", "github-orgs": "02", "github-repos": "03",
    "ecosystem-repos": "04", "papers": "05", "background-papers": "06",
    "zenodo": "07", "english-community": "08", "community-channels": "09",
    "chinese-media": "10", "social-video": "11",
}
TIERS = ["A", "B", "C", "D"]
TYPES = {
    "repo", "video", "dataset", "repost", "article", "commentary", "paper",
    "post", "official_page", "other", "social", "news", "blog", "question",
    "answer", "video-article", "video-or-note",
}
VERIFICATIONS = {"api", "page", "search-only", "unverified"}
LANGUAGES = {"zh", "en", "mixed"}
STATUSES = {"listed", "candidate"}
CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
LATIN = re.compile(r"[A-Za-z]")
DATE_RE = re.compile(
    r"^([0-9]{4}(-[0-9]{2}(-[0-9]{2}( [0-9]{2}:[0-9]{2})?)?)?)?$"
)
META_KEYS = {
    "schema_version", "title", "title_en", "compiled", "compiled_by",
    "repository", "homepage", "license", "scope", "counts", "layers",
    "status_legend", "tier_legend", "verification_legend", "verification_date",
    "type_legend", "category_order", "language_field",
    "unofficial_translation_note", "consolidated_from", "dedupe", "not_affiliated",
}

errors = []


def fail(msg):
    errors.append(msg)


def expect(cond, msg):
    if not cond:
        fail(msg)


def guess_language(title):
    cjk = len(CJK.findall(title))
    if cjk == 0:
        return "en"
    latin = len(LATIN.findall(title))
    return "mixed" if latin / cjk > 1.2 else "zh"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def md_ids(text):
    return re.findall(r"^- \*\*" + chr(96) + r"([a-z0-9][a-z0-9._-]*)" + chr(96) + r"\*\* ", text, flags=re.M)


def check_record(r, where):
    if not isinstance(r, dict):
        fail(where + ": record is not an object")
        return
    expect(list(r.keys()) == FIELDS, where + ": field order/keys are " + repr(list(r.keys())))
    for k in ("id", "status", "category", "tier", "title", "title_en", "url",
              "source", "source_en", "author", "date", "type", "language",
              "verification", "platform", "aliases", "note", "note_en"):
        if k not in r:
            fail(where + ": missing field " + k)
            return
        expect(isinstance(r[k], str), where + "." + k + ": not a string")
    rid = r.get("id", "?")
    h = where + " (" + rid + ")"
    expect(bool(re.fullmatch(r"[a-z0-9][a-z0-9._-]*", r["id"])), h + ": invalid id")
    expect(r["status"] in STATUSES, h + ": bad status " + repr(r["status"]))
    expect(r["category"] in CATEGORY_ORDER, h + ": bad category " + repr(r["category"]))
    expect(r["tier"] in TIERS, h + ": bad tier " + repr(r["tier"]))
    expect(r["type"] in TYPES, h + ": bad type " + repr(r["type"]))
    expect(r["language"] in LANGUAGES, h + ": bad language " + repr(r["language"]))
    expect(r["verification"] in VERIFICATIONS, h + ": bad verification " + repr(r["verification"]))
    expect(bool(r["title"]), h + ": empty title")
    expect(bool(r["source"]), h + ": empty source")
    expect(bool(r["source_en"]), h + ": empty source_en")
    expect(bool(re.match(r"^(https?://\S+)?$", r["url"])), h + ": invalid url " + repr(r["url"]))
    expect(bool(DATE_RE.match(r["date"])), h + ": invalid date " + repr(r["date"]))
    if r["status"] == "candidate":
        expect(r["category"] == "candidates", h + ": candidate must have category 'candidates'")
        expect(r["tier"] == "D", h + ": candidate must be tier D")
        expect(r["verification"] in {"search-only", "unverified"}, h + ": candidate should be search-only/unverified")
    else:
        expect(r["category"] != "candidates", h + ": listed record has category 'candidates'")
        expect(r["category"] in CATEGORY_GROUPS, h + ": unknown listed category")
    expect(r["language"] == guess_language(r["title"]), h + ": language does not match title heuristic")
    has_cjk_title = bool(CJK.search(r["title"]))
    if has_cjk_title:
        expect(bool(r["title_en"]), h + ": CJK title without title_en")
    else:
        expect(r["title_en"] == "", h + ": non-CJK title should have empty title_en")
    if CJK.search(r["source"]):
        expect(bool(r["source_en"]), h + ": CJK source without source_en")
    else:
        expect(r["source_en"] == r["source"], h + ": non-CJK source should have source_en == source")
    if not r["note"]:
        expect(r["note_en"] == "", h + ": empty note should have empty note_en")
    elif CJK.search(r["note"]):
        expect(bool(r["note_en"]), h + ": CJK note without note_en")
    else:
        expect(r["note_en"] == r["note"], h + ": non-CJK note should have note_en == note")


def check_canonical():
    raw = (DATA / "sources.json").read_bytes()
    doc = json.loads(raw.decode("utf-8"))
    expect(list(doc.keys()) == ["meta", "items", "candidates"], "sources.json top-level keys/order")
    meta, items, cands = doc["meta"], doc["items"], doc["candidates"]
    expect(set(meta.keys()) == META_KEYS, "meta keys mismatch: " + repr(sorted(set(meta.keys()) ^ META_KEYS)))
    expect(meta.get("schema_version") == "1.0.0", "schema_version must be 1.0.0")
    expect(meta.get("license") == "CC-BY-4.0", "license must be CC-BY-4.0")
    expect(meta.get("category_order") == CATEGORY_ORDER, "meta.category_order mismatch")
    expect(meta.get("counts") == {"total": len(items) + len(cands), "listed": len(items), "candidates": len(cands)}, "meta.counts mismatch")
    expect(meta.get("verification_date") == meta.get("compiled"), "verification_date should equal compiled")

    allr = items + cands
    ids = [r["id"] for r in allr]
    expect(len(ids) == len(set(ids)), "duplicate ids across items/candidates")
    for i, r in enumerate(items):
        check_record(r, "items[" + str(i) + "]")
        expect(r["status"] == "listed", "items[" + str(i) + "]: status must be listed")
    for i, r in enumerate(cands):
        check_record(r, "candidates[" + str(i) + "]")
        expect(r["status"] == "candidate", "candidates[" + str(i) + "]: status must be candidate")

    cat_rank = {c: i for i, c in enumerate(CATEGORY_ORDER)}
    ranks = [cat_rank.get(r["category"], 99) for r in items]
    expect(ranks == sorted(ranks), "items are not in category_order")
    groups_in_order = [CATEGORY_GROUPS[c] for c in CATEGORY_ORDER if c != "candidates"]
    expect(meta["category_order"][-1] == "candidates", "candidates category must be last")
    expect(sorted(CATEGORY_GROUPS.keys()) == sorted([c for c in CATEGORY_ORDER if c != "candidates"]), "CATEGORY_GROUPS/CATEGORY_ORDER mismatch")
    expect(len(groups_in_order) == 11, "expected 11 listed categories")

    for r in allr:
        for k in ("summary", "key_facts", "outlet", "verified", "group"):
            expect(k not in r, r["id"] + ": forbidden content field " + k)

    expect(meta.get("tier_legend", {}).get("D"), "missing tier D legend")
    expect(meta.get("verification_legend", {}).get("search-only"), "missing verification legend")
    return doc


def check_manifest_and_files(doc):
    meta, items, cands = doc["meta"], doc["items"], doc["candidates"]
    allr = items + cands
    by_id = {r["id"]: r for r in allr}
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    source_bytes = (DATA / "sources.json").read_bytes()
    expect(manifest.get("source_sha256") == sha256_bytes(source_bytes), "manifest.source_sha256 does not match sources.json")
    expect(manifest.get("canonical_source") == "data/sources.json", "manifest.canonical_source mismatch")
    expect(manifest.get("counts", {}).get("total") == len(allr), "manifest.counts.total mismatch")
    expect(manifest.get("counts", {}).get("listed") == len(items), "manifest.counts.listed mismatch")
    expect(manifest.get("counts", {}).get("candidates") == len(cands), "manifest.counts.candidates mismatch")

    files = {f["path"]: f for f in manifest.get("files", [])}
    expect(len(files) == len(manifest.get("files", [])), "duplicate path in manifest.files")
    expect("data/sources.json" in files, "manifest.files missing data/sources.json")
    expected = {"data/sources.json"}
    for p in DATA.rglob("*"):
        if p.is_file():
            rel = p.relative_to(ROOT).as_posix()
            if rel == "data/manifest.json":
                continue
            expected.add(rel)
    expect(set(files) == expected, "manifest.files != generated file set; diff=" + repr(sorted(set(files) ^ expected)))
    for rel, f in files.items():
        p = ROOT / rel
        if not p.exists():
            fail("manifest lists missing file " + rel)
            continue
        b = p.read_bytes()
        expect(f.get("bytes") == len(b), rel + ": byte size mismatch")
        expect(f.get("sha256") == sha256_bytes(b), rel + ": sha256 mismatch")

    def load_jsonl(rel):
        out = []
        for n, line in enumerate((ROOT / rel).read_text(encoding="utf-8").splitlines(), 1):
            try:
                out.append(json.loads(line))
            except Exception as e:
                fail(rel + ":" + str(n) + ": invalid JSON: " + str(e))
        return out

    expect([r["id"] for r in load_jsonl("data/sources.jsonl")] == [r["id"] for r in allr], "sources.jsonl ids/order mismatch")
    expect([r["id"] for r in load_jsonl("data/candidates.jsonl")] == [r["id"] for r in cands], "candidates.jsonl ids/order mismatch")

    with (DATA / "sources.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    expect(rows[0] == FIELDS, "sources.csv header mismatch")
    expect(len(rows) - 1 == len(allr), "sources.csv row count mismatch")
    for i, (row, rec) in enumerate(zip(rows[1:], allr)):
        if row != [rec[k] for k in FIELDS]:
            fail("sources.csv row " + str(i + 1) + " does not match " + rec["id"])
            break

    for lang, suffix in (("zh", "zh-CN"), ("en", "en")):
        ids = md_ids((DATA / ("all." + suffix + ".md")).read_text(encoding="utf-8"))
        expect(ids == [r["id"] for r in allr], "all." + suffix + ".md ids/order mismatch (" + str(len(ids)) + ")")
        ids = md_ids((DATA / ("candidates." + suffix + ".md")).read_text(encoding="utf-8"))
        expect(ids == [r["id"] for r in cands], "candidates." + suffix + ".md ids/order mismatch")

        for c in CATEGORY_ORDER:
            if c == "candidates":
                continue
            recs = [r for r in items if r["category"] == c]
            prefix = CATEGORY_PREFIX[c]
            base = "by-category/" + prefix + "-" + c
            jl = load_jsonl("data/" + base + ".jsonl")
            expect([r["id"] for r in jl] == [r["id"] for r in recs], base + ".jsonl mismatch")
            ids = md_ids((DATA / (base + "." + suffix + ".md")).read_text(encoding="utf-8"))
            expect(ids == [r["id"] for r in recs], base + "." + suffix + ".md mismatch")

        for t in TIERS:
            recs = [r for r in items if r["tier"] == t]
            jl = load_jsonl("data/by-tier/" + t + ".jsonl")
            expect([r["id"] for r in jl] == [r["id"] for r in recs], "by-tier/" + t + ".jsonl mismatch")
            ids = md_ids((DATA / ("by-tier/" + t + "." + suffix + ".md")).read_text(encoding="utf-8"))
            expect(ids == [r["id"] for r in recs], "by-tier/" + t + "." + suffix + ".md mismatch")

    for rel in ("data/sources.json", "data/sources.jsonl", "data/sources.csv"):
        expect(rel in expected, rel + " missing")
    return by_id


def strip_code(text):
    text = re.sub(r"^ {0,3}" + chr(96) + "{3,}.*?^ {0,3}" + chr(96) + "{3,}[^\n]*$", "", text, flags=re.S | re.M)
    text = re.sub(chr(96) + r"[^" + chr(96) + r"\n]*" + chr(96), "", text)
    return text


def check_links():
    for p in sorted(ROOT.rglob("*.md")):
        rel = p.relative_to(ROOT).as_posix()
        text = strip_code(p.read_text(encoding="utf-8"))
        for m in re.finditer(r"\]\(([^)\n]+)\)", text):
            target = m.group(1).strip()
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1].strip()
            if not target or target.startswith("#") or re.match(r"^(https?:|mailto:)", target):
                continue
            path_part = target.split("#", 1)[0]
            if not path_part:
                continue
            resolved = (p.parent / path_part).resolve()
            expect(resolved.exists(), rel + ": broken relative link -> " + target)
            if resolved.is_dir():
                expect((resolved / "README.md").exists() or (resolved / "README.zh-CN.md").exists(), rel + ": link to directory without README -> " + target)


def main():
    doc = check_canonical()
    check_manifest_and_files(doc)
    check_links()
    if errors:
        print("FAILED: " + str(len(errors)) + " problem(s)")
        for e in errors[:60]:
            print(" - " + e)
        if len(errors) > 60:
            print(" ... and " + str(len(errors) - 60) + " more")
        sys.exit(1)
    allr = doc["items"] + doc["candidates"]
    print("OK: " + str(len(allr)) + " records (" + str(len(doc["items"])) + " listed + "
          + str(len(doc["candidates"])) + " candidates), 54 data files, links checked.")
    print("OK: categories " + str(len(CATEGORY_ORDER) - 1) + ", tiers A-D, verification codes, language heuristic, status separation.")


if __name__ == "__main__":
    main()
