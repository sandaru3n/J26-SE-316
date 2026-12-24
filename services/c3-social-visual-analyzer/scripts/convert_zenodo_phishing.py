"""Convert Zenodo_Phishing pages into evidence folders: brand-impersonating phishing pages plus normal pages.

Each phishing page becomes ``<out>/scam/ZEN_<id>/`` with ``claimed_brand`` filled in; the same number of
not-phishing pages goes to ``<out>/legit/ZEN_<id>/`` so that "website with a screenshot" does not mean "scam".
Every folder holds post_info.txt, caption.txt (page text) and post1.jpg. Import with scripts/import_evidence.py.

Screenshot choice: every page has several renderings, and many ``original_js_on.jpg`` files are black, blank or a
404 message. The first rendering with a reasonable amount of visible detail is used; pages without one are skipped.

Filters: one language, known target brand, page text of at least 8 words, no repeated text or near-identical
screenshot, at most --per-brand pages per brand. E-mail addresses in the page text are replaced by [EMAIL].

scam_type follows docs/dataset_labels.md: a fake login page is ``phishing`` and the imitated brand is recorded in
claimed_brand (as the brand_id used in brand_catalog.jsonl). The brand comes from the dataset and is sometimes wrong, so review the output before importing.

These pages were also used for CLIP threshold selection / testing and for YOLO logo training: do not report logo or
brand results on them as independent test results. URLs are written as text only and never visited.

    python scripts/convert_zenodo_phishing.py "D:/Reasearch/Datasets/Zenodo_Phishing" "D:/Reasearch/ScamTrace_Evidence_Zenodo"
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

import imagehash
import numpy as np
from PIL import Image

SOURCE = "Zenodo phishing websites dataset"
RENDERINGS = ("original_js_on.jpg", "original_js_off.jpg", "index_js_on.jpg", "index_js_off.jpg",
              "clean_js_on.jpg", "clean_js_off.jpg")
GENERIC = ("generic", "exceldownload", "excelpdfdownload")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
MIN_DETAIL = 0.0015     # share of edge pixels; black and blank pages are ~0
GOOD_SHARE = 0.7        # a rendering must show at least this share of the richest one's detail
NEAR_IMAGE = 4          # dHash distance
MAX_TEXT = 5000


def detail(path: Path) -> tuple[float, imagehash.ImageHash] | None:
    try:
        with Image.open(path) as image:
            gray = image.convert("L")
            gray.thumbnail((960, 960))
            pixels = np.asarray(gray, dtype=np.int16)
            edges = (np.abs(np.diff(pixels, axis=0))[:, :-1] > 40) | (np.abs(np.diff(pixels, axis=1))[:-1, :] > 40)
            return float(edges.mean()), imagehash.dhash(gray, hash_size=16)
    except OSError:
        return None


def best_screenshot(folder: Path) -> tuple[Path, imagehash.ImageHash] | None:
    for group in (RENDERINGS[:4], RENDERINGS[4:]):      # "clean" renderings lose layout: only as a fallback
        scored = [(folder / name, result) for name in group
                  if (folder / name).is_file() and (result := detail(folder / name))]
        richest = max((result[0] for _, result in scored), default=0.0)
        if richest >= MIN_DETAIL:
            return next((path, result[1]) for path, result in scored if result[0] >= richest * GOOD_SHARE)
    return None


def page_text(raw: str | None) -> str:
    lines = (" ".join(line.split()) for line in (raw or "").splitlines())
    return EMAIL.sub("[EMAIL]", "\n".join(line for line in lines if line))[:MAX_TEXT]


def text_key(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())[:600]


def load_rows(csv_path: Path, folder: Path) -> list[dict]:
    available = {p.name for p in folder.iterdir() if p.is_dir()}
    with csv_path.open(encoding="utf-8", errors="replace", newline="") as handle:
        return [row for row in csv.DictReader(handle) if row["_id"] in available]


def select(rows: list[dict], folder: Path, scam: bool, args: argparse.Namespace, limit: int | None) -> tuple[list[dict], Counter]:
    rng = random.Random(args.seed)
    rows = sorted(rows, key=lambda row: row["_id"])
    rng.shuffle(rows)
    skipped, per_brand, seen_text, hashes, chosen = Counter(), Counter(), set(), [], []
    for row in rows:
        if limit is not None and len(chosen) >= limit:
            break
        if args.language != "any" and (row.get("language") or "").lower() != args.language:
            skipped["other language"] += 1
            continue
        brand = ""
        if scam:
            targets = json.loads(row.get("brands") or "[]")
            brand = targets[0] if targets else ""
            if not brand or brand.startswith(GENERIC):
                skipped["no known brand"] += 1
                continue
            if per_brand[brand] >= args.per_brand:
                skipped["brand limit reached"] += 1
                continue
        text = page_text(row.get("features.text"))
        if len(text.split()) < 8:
            skipped["too little text"] += 1
            continue
        if text_key(text) in seen_text:
            skipped["repeated text"] += 1
            continue
        shot = best_screenshot(folder / row["_id"] / "screenshots")
        if shot is None:
            skipped["black or blank screenshot"] += 1
            continue
        if any(shot[1] - other <= NEAR_IMAGE for other in hashes):
            skipped["near-identical screenshot"] += 1
            continue
        url = (row.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or len(url) > 2048 or re.search(r"\s", url):
            url = ""
        seen_text.add(text_key(text))
        hashes.append(shot[1])
        per_brand[brand] += 1
        chosen.append({"id": row["_id"], "brand": brand, "text": text, "shot": shot[0],
                       "url": EMAIL.sub("[EMAIL]", url)})
    return chosen, skipped


def write(item: dict, scam: bool, out: Path) -> bool:
    folder = out / ("scam" if scam else "legit") / f"ZEN_{item['id']}"
    if folder.exists():
        return False
    folder.mkdir(parents=True)
    (folder / "post_info.txt").write_text("\n".join([
        "# Generated by scripts/convert_zenodo_phishing.py - public dataset page, not a social media post.",
        "# Real phishing URLs: do NOT open them." if scam else "# Normal page from the same dataset.",
        "platform: website",
        f"is_scam: {int(scam)}",
        f"scam_type: {'phishing' if scam else 'legitimate'}",
        "label_status: verified",
        f"urls: {item['url']}",
        f"claimed_brand: {item['brand']}",
        "collection_method: public_dataset",
        f"source_dataset: {SOURCE}",
        f"source_reference: {item['id']}",
        f"notes: Dataset label ({'phishing' if scam else 'not-phishing'}); screenshot {item['shot'].name}",
    ]) + "\n", encoding="utf-8")
    (folder / "caption.txt").write_text(item["text"] + "\n", encoding="utf-8")
    shutil.copyfile(item["shot"], folder / "post1.jpg")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert Zenodo phishing / not-phishing pages into evidence folders.")
    parser.add_argument("zenodo_root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--per-brand", type=int, default=12, help="Most phishing pages per brand (default 12)")
    parser.add_argument("--language", default="en", help="Page language code, or 'any' (default en)")
    parser.add_argument("--no-legit", action="store_true", help="Do not add the matching not-phishing pages")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    limit = sys.maxsize
    while True:         # csv.field_size_limit overflows on Windows with sys.maxsize
        try:
            csv.field_size_limit(limit)
            break
        except OverflowError:
            limit //= 2

    scam_dir = args.zenodo_root / "phishing_0001-0500"
    scam, skipped = select(load_rows(args.zenodo_root / "phishing.csv", scam_dir), scam_dir, True, args, None)
    created = sum(write(item, True, args.out) for item in scam)
    print(f"Phishing pages: {len(scam)} selected, {created} folders created")
    print("  skipped:", dict(skipped))
    print("  brands:", dict(Counter(item["brand"] for item in scam).most_common()))
    if not args.no_legit:
        legit_dir = args.zenodo_root / "not-phishing_0001-0500"
        legit, skipped = select(load_rows(args.zenodo_root / "not-phishing.csv", legit_dir), legit_dir, False, args,
                                len(scam))
        created = sum(write(item, False, args.out) for item in legit)
        print(f"Normal pages: {len(legit)} selected, {created} folders created")
        print("  skipped:", dict(skipped))
    print(f"Review the folders, then: python scripts/import_evidence.py \"{args.out}\" --dry-run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
