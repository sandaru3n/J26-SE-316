"""Remove unusable brand reference assets found in the 2026-12-20 review (nothing is deleted).

  * Screenshots that show "Access Denied", an error or a security check instead of the homepage are moved to
    data/rejected/brand_screenshots/ and cleared from the catalog. clip_brand_analysis.py would otherwise
    evaluate them as real official homepages.
  * The blank IRS normalized logo (white logo on a white canvas) is moved to data/rejected/brands/ so that
    normalize_brand_logos.py --only-missing rebuilds it from irs_primary.png.

Do not re-run collect_brand_screenshots.py --only-missing afterwards: it saves the same error pages again.

Next steps:
  python scripts/normalize_brand_logos.py --only-missing
  python scripts/annotate_brand_logos.py
  python scripts/split_brand_dataset.py --keep-existing
  python scripts/generate_brand_statistics.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_FILE = ROOT / "data" / "annotations" / "brand_catalog.jsonl"
REFERENCE = ROOT / "data" / "reference"
REJECTED = ROOT / "data" / "rejected"

BAD_SCREENSHOTS = ["aramex", "bancoindustrial", "bancoitau", "bantrab", "citizensbank", "fedex", "hipercard", "kroger",
                   "nationalaustraliabank", "royalmail", "tmobile", "unionbankph", "xfinity"]


def reject(path: Path, folder: str) -> None:
    if path.is_file():
        target = REJECTED / folder / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        path.replace(target)
        print(f"[moved] {path.name} -> {target.relative_to(ROOT)}")


def main() -> None:
    if not (REFERENCE / "brands" / "irs_primary.png").is_file():
        raise SystemExit("Missing data/reference/brands/irs_primary.png")
    rows = [json.loads(line) for line in CATALOG_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    irs_already_fixed = (REJECTED / "brands" / "irs_normalized.png").is_file()
    for row in rows:
        if row["brand_id"] in BAD_SCREENSHOTS:
            reject(REFERENCE / "brand_screenshots" / f"{row['brand_id']}_home.png", "brand_screenshots")
            row["screenshot_files"] = []
            for key in ("screenshot_sha256", "screenshot_final_url", "screenshot_title", "screenshot_collected_at"):
                row.pop(key, None)
            if row.get("status") == "screenshot_collected":
                row["status"] = "metadata_only"
        if row["brand_id"] == "irs" and not irs_already_fixed:
            reject(REFERENCE / "brands" / "irs_normalized.png", "brands")
            row.pop("normalized_image", None)
    CATALOG_FILE.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    have = sum(1 for row in rows if row.get("screenshot_files"))
    print(f"Done: {len(rows)} brands, {have} with a usable screenshot")


if __name__ == "__main__":
    main()
