"""Add more phishing, financial-scam and legitimate samples from Phish360 and DIFrauD job_scams.

Complements convert_phish360.py / convert_difraud.py and writes the same evidence folders, but
  * skips every row that is already in data/annotations/dataset_metadata.jsonl (same reference or same text);
  * spreads the phishing pages over the imitated brands instead of sampling at random;
  * prefers legitimate pages of those same brands, so that a brand name alone does not mean "scam";
  * drops repeated page templates, dead pages (404, suspended) and text that is not English;
  * takes as many legitimate rows as scam rows from each source, so the classes stay balanced.

E-mail addresses and phone numbers are replaced. URLs are written as text only and never visited. There are no images.
Import into a new dataset version: the train/validation/test split changes, so results are not comparable with PP1.

    python scripts/convert_more_samples.py "D:/Reasearch/ScamTrace_Evidence_More"
    python scripts/convert_more_samples.py <out> --phishing 400 --per-brand 12 --job-scams 300
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from _bootstrap import SERVICE_ROOT, load_settings, setup

import convert_difraud as difraud
import convert_phish360 as phish360
from app.utils.url_utils import normalize_evidence_url

METADATA = SERVICE_ROOT / "data" / "annotations" / "dataset_metadata.jsonl"
MIN_WORDS = 15
DEAD_PAGE = re.compile(r"account (has been )?suspended|404 (not found|error)|403 forbidden|page (can ?not|not) (be )?found|"
                       r"domain (is )?for sale|index of /|deceptive site ahead|suspected phishing", re.I)
COMMON = {"the", "and", "to", "your", "you", "for", "of", "in", "is", "with", "or", "this", "on", "we", "our"}


def text_key(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())[:300]


def is_usable(text: str) -> bool:
    words = re.findall(r"[a-z']+", text.lower())
    if len(words) < MIN_WORDS or DEAD_PAGE.search(text[:400]):
        return False
    return sum(ch.isascii() for ch in text) / len(text) > 0.95 and len(COMMON & set(words)) >= 3


def already_used() -> tuple[set[str], set[str]]:
    references, texts = set(), set()
    if METADATA.is_file():
        for line in METADATA.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                references.add(row["source"].get("source_reference") or "")
                texts.add(text_key(row["post"].get("text") or ""))
    return references, texts


def clean_pages(rows: list[dict], references: set[str], texts: set[str], max_text: int, rng: random.Random) -> list[dict]:
    rows = sorted(rows, key=lambda row: row["folder_name"])
    rng.shuffle(rows)
    result, domains = [], set()
    for row in rows:
        text = difraud.redact((row.get("trafilatura_text") or "").strip())
        key = text_key(text)
        if row["folder_name"] in references or key in texts or not is_usable(text):
            continue
        try:
            url = normalize_evidence_url((row.get("URL") or "").strip())
        except ValueError:
            continue
        domain = (row.get("Domain") or "").lower()
        if domain and domain in domains:
            continue
        domains.add(domain)
        texts.add(key)
        result.append({**row, "URL": url, "trafilatura_text": text[:max_text]})
    return result


def spread_over_brands(rows: list[dict], total: int, per_brand: int) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[(row.get("brand") or "").strip().lower()].append(row)
    chosen: list[dict] = []
    for turn in range(per_brand):
        for brand in sorted(groups):
            if turn < len(groups[brand]) and len(chosen) < total:
                chosen.append(groups[brand][turn])
    return chosen


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Add more balanced text samples from Phish360 and DIFrauD.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--phish360", type=Path, default=Path(r"D:\Reasearch\Datasets\Phish36011k"))
    parser.add_argument("--job-scams-dir", type=Path, default=Path(r"D:\Reasearch\Datasets\DIFrauD\job_scams"))
    parser.add_argument("--phishing", type=int, default=300, help="Phishing pages to add (default 300)")
    parser.add_argument("--per-brand", type=int, default=10, help="Most phishing pages per brand (default 10)")
    parser.add_argument("--job-scams", type=int, default=200, help="Fake job adverts to add (default 200)")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    setup()

    rng = random.Random(args.seed)
    references, texts = already_used()
    max_text = load_settings().dataset_max_text_length
    out = args.out.expanduser().resolve()

    print("Reading Phish360 ...")
    phish = clean_pages(phish360._load_rows(args.phish360 / "Phish360_phish.parquet"), references, texts, max_text, rng)
    scam_pages = spread_over_brands(phish, args.phishing, args.per_brand)
    brands = {(row.get("brand") or "").strip().lower() for row in scam_pages} - phish360.GENERIC_BRANDS
    legit = clean_pages(phish360._load_rows(args.phish360 / "Phish360_legit.parquet"), references, texts, max_text, rng)
    known = [row for row in legit if (row.get("brand") or "").strip().lower() in brands]
    known_ids = {row["folder_name"] for row in known}
    others = [row for row in legit if row["folder_name"] not in known_ids]
    legit_pages = (known[:len(scam_pages) // 2] + others)[:len(scam_pages)]
    made = [sum(phish360.write_folder(row, scam, out, None)[0] for row in rows)
            for rows, scam in ((scam_pages, True), (legit_pages, False))]
    print(f"Phishing pages : {len(scam_pages)} selected, {made[0]} new folders, {len(brands)} brands")
    print("  " + ", ".join(f"{b or 'unknown'} {n}" for b, n in Counter((r.get('brand') or '').strip() for r in scam_pages).most_common()))
    print(f"Normal pages   : {len(legit_pages)} selected, {made[1]} new folders, "
          f"{sum(r['folder_name'] in known_ids for r in legit_pages)} from the same brands")

    jobs = difraud.eligible(difraud.read_rows(args.job_scams_dir), max_text)
    rng.shuffle(jobs)
    picked: dict[int, list] = {1: [], 0: []}
    for label in (1, 0):
        limit = args.job_scams if label else len(picked[1])
        for row in jobs:
            key = text_key(row.text)
            if len(picked[label]) >= limit:
                break
            if row.label == label and row.reference not in references and key not in texts and is_usable(row.text):
                texts.add(key)
                picked[label].append(row)
    made = [sum(difraud.write_folder(row, out / "difraud") for row in picked[label]) for label in (1, 0)]
    print(f"Fake job ads   : {len(picked[1])} selected, {made[0]} new folders")
    print(f"Real job ads   : {len(picked[0])} selected, {made[1]} new folders")
    print(f"\nWritten to {out}\nNext: python scripts/import_evidence.py \"{out}\" --dry-run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
