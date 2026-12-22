"""Add global brands to the Brand Reference catalog (appends; existing brands are untouched).

Official websites are the Wikidata "official website" (P856) values, checked on 2026-12-20.
Chosen because they are named in our own posts or are common impersonation targets that were missing.

Left out on purpose, because the live analyzer treats any brand named in a post as the claimed brand:
  * Telegram, TikTok        - usually where a post sends people; add them to VENUE_BRANDS first
  * Visa, Mastercard        - "we accept Visa" / "visa application" would be flagged as a brand mismatch
  * Emirates, Match, Cox    - ordinary words or names ("United Arab Emirates")
  * HMRC                    - lives on gov.uk, which is a public suffix, so registered_domain() returns None

Re-running is safe: brands already in the catalog are skipped.

Next steps (only the new brands are processed):
  python scripts/collect_brand_logos.py --only-missing
  python scripts/collect_brand_screenshots.py --only-missing
  python scripts/normalize_brand_logos.py --only-missing
  python scripts/annotate_brand_logos.py
  python scripts/split_brand_dataset.py --keep-existing
  python scripts/generate_brand_statistics.py
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_FILE = ROOT / "data" / "annotations" / "brand_catalog.jsonl"

FINANCE = "Finance"
SHOP = "eCommerce and Shopping"
SHIP = "Shipping and Logistics"
TECH = "Computers Electronics and Technology"
TELECOM = "Telecommunications"
OTHER = "Other"

# brand_id, display name, aliases, official website, category, region, Wikidata item
GLOBAL_BRANDS = [
    # named in our own posts
    ("dropbox", "Dropbox", [], "https://www.dropbox.com/", TECH, "US", "Q142539"),
    ("usaa", "USAA", [], "https://www.usaa.com/", FINANCE, "US", "Q7865722"),
    ("irs", "IRS", ["Internal Revenue Service"], "https://www.irs.gov/", OTHER, "US", "Q973587"),
    ("amex", "American Express", ["AmEx"], "https://www.americanexpress.com/", FINANCE, "US", "Q194360"),
    ("bybit", "Bybit", [], "https://www.bybit.com/", FINANCE, "GLOBAL", "Q109424729"),
    ("cashapp", "Cash App", ["CashApp"], "https://cash.app/", FINANCE, "US", "Q55633750"),
    ("nike", "Nike", [], "https://www.nike.com/", SHOP, "US", "Q483915"),
    ("walmart", "Walmart", [], "https://www.walmart.com/", SHOP, "US", "Q483551"),
    ("kroger", "Kroger", [], "https://www.kroger.com/", SHOP, "US", "Q153417"),
    ("bradesco", "Bradesco", ["Banco Bradesco"], "https://banco.bradesco/", FINANCE, "BR", "Q806181"),
    ("cibc", "CIBC", ["Canadian Imperial Bank of Commerce"], "https://www.cibc.com/", FINANCE, "CA", "Q666694"),
    ("tmobile", "T-Mobile", ["T Mobile"], "https://www.t-mobile.com/", TELECOM, "US", "Q3511885"),
    # id is not "nab": ids are matched in post text and "nab a deal" is ordinary English
    ("nationalaustraliabank", "National Australia Bank", [], "https://www.nab.com.au/", FINANCE, "AU", "Q1430985"),
    # common impersonation targets
    ("binance", "Binance", [], "https://www.binance.com/", FINANCE, "GLOBAL", "Q51403327"),
    ("fedex", "FedEx", ["Federal Express"], "https://www.fedex.com/", SHIP, "US", "Q459477"),
    ("royalmail", "Royal Mail", [], "https://www.royalmail.com/", SHIP, "GB", "Q638098"),
    ("auspost", "Australia Post", ["AusPost"], "https://auspost.com.au/", SHIP, "AU", "Q1142936"),
    ("aramex", "Aramex", [], "https://www.aramex.com/", SHIP, "AE", "Q4120390"),
    ("hsbc", "HSBC", [], "https://www.hsbc.com/", FINANCE, "GB", "Q190464"),
    ("barclays", "Barclays", ["Barclays Bank"], "https://www.barclays.co.uk/", FINANCE, "GB", "Q245343"),
    ("westernunion", "Western Union", [], "https://www.westernunion.com/", FINANCE, "US", "Q861042"),
    # id is not "booking", which is an ordinary word
    ("bookingcom", "Booking.com", [], "https://www.booking.com/", OTHER, "NL", "Q4035313"),
    ("airbnb", "Airbnb", [], "https://www.airbnb.com/", OTHER, "US", "Q63327"),
    ("aliexpress", "AliExpress", [], "https://www.aliexpress.com/", SHOP, "CN", "Q29904317"),
    ("temu", "Temu", [], "https://www.temu.com/", SHOP, "GLOBAL", "Q114258161"),
    ("shein", "SHEIN", [], "https://www.shein.com/", SHOP, "GLOBAL", "Q107377209"),
    ("spotify", "Spotify", [], "https://www.spotify.com/", OTHER, "SE", "Q689141"),
    ("roblox", "Roblox", [], "https://www.roblox.com/", OTHER, "US", "Q692989"),
]


def main() -> None:
    rows = [json.loads(line) for line in CATALOG_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    existing = {row["brand_id"] for row in rows}
    now = datetime.now(timezone.utc).isoformat()
    added = 0
    for brand_id, name, aliases, website, category, region, item in GLOBAL_BRANDS:
        if brand_id in existing:
            print(f"[skip] {brand_id} already in catalog")
            continue
        domain = website.split("//", 1)[1].split("/", 1)[0].lower().removeprefix("www.")
        rows.append({
            "brand_id": brand_id,
            "display_name": name,
            "aliases": aliases,
            "official_domain": domain,
            "official_website": website,
            "category": category,
            "description": f"{name} ({category.lower()}).",
            "source": f"Wikidata {item} official website (P856)",
            "source_url": f"https://www.wikidata.org/wiki/{item}",
            "region": region,
            "collection_method": "manual",
            "reference_images": [],
            "screenshot_files": [],
            "status": "metadata_only",
            "created_at": now,
        })
        added += 1
        print(f"[add] {brand_id:22} {domain:22} {name}")
    CATALOG_FILE.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"Added {added} brand(s); catalog now has {len(rows)} brands -> {CATALOG_FILE}")


if __name__ == "__main__":
    main()
