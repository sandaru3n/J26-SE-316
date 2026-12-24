"""Extract the text, outbound link and image of one public Pinterest pin.

Public pin pages include the pin in server-rendered metadata and Relay JSON,
so the page is read with HTTP. Headless Chromium is only a fallback when that
HTML does not contain the pin. Only Pinterest hosts are opened. The outbound
link is returned and never visited here. Images are downloaded only from
Pinterest's image CDN (*.pinimg.com).
"""

from __future__ import annotations

import base64
import html
import io
import json
import logging
import re
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import unquote, urljoin, urlparse

from PIL import Image

from app.config import Settings
from app.exceptions import ServiceError
from app.services.reddit_fetcher import USER_AGENT, _download_image, _host

logger = logging.getLogger(__name__)

_PINTEREST_HOST = re.compile(
    r"^(?:[a-z0-9-]+\.)*pinterest\.(?:com|ca|cl|co|dk|es|fr|ie|it|jp|mx|nz|ph|pt|ru|se|ch|at|be|nl|de|"
    r"co\.[a-z]{2}|com\.[a-z]{2})$",
    re.IGNORECASE,
)
_SHORT_HOSTS = {"pin.it", "www.pin.it"}
INTERNAL_SUFFIXES = ("pinterest.com", "pin.it", "pinimg.com")
CDN_SUFFIXES = (".pinimg.com",)
_PIN_PATH = re.compile(r"^/pin/(?:[^/]*--)?(\d{5,})(?:/.*)?$", re.IGNORECASE)
_SHORT_PATH = re.compile(r"^/[A-Za-z0-9_-]{3,}/?$")
_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.IGNORECASE | re.DOTALL)
_SEO_SUFFIX = re.compile(r"\s+\|\s+[^|]{1,80}$")
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 5


class PinterestFetchError(ServiceError):
    code = "PINTEREST_FETCH_FAILED"
    status_code = 502


class InvalidPinterestUrlError(ServiceError):
    code = "INVALID_PINTEREST_URL"
    status_code = 400
    default_message = ("Enter a Pinterest pin URL, e.g. https://www.pinterest.com/pin/<id>/ "
                       "or a pin.it/<code> short link.")


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
        if tag != "meta":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        name = (values.get("property") or values.get("name") or "").lower()
        content = values.get("content") or ""
        if name and content and name not in self.meta:
            self.meta[name] = content

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False


def _with_scheme(url: str) -> str:
    url = (url or "").strip()
    if url and not re.match(r"^https?://", url, re.IGNORECASE):
        return "https://" + url
    return url


def _is_pinterest_host(host: str) -> bool:
    host = (host or "").lower().rstrip(".")
    return host in _SHORT_HOSTS or bool(_PINTEREST_HOST.fullmatch(host))


def is_pinterest_url(url: str) -> bool:
    return _is_pinterest_host(_host(_with_scheme(url or "")))


def _is_internal(url: str) -> bool:
    host = _host(url)
    if _is_pinterest_host(host):
        return True
    return any(host == suffix or host.endswith("." + suffix) for suffix in INTERNAL_SUFFIXES)


def _pin_id(path: str) -> str | None:
    match = _PIN_PATH.match(path or "")
    return match.group(1) if match else None


def normalize_pinterest_url(url: str) -> str:
    url = _with_scheme(url)
    parsed = urlparse(url)
    host = _host(url)
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password or not _is_pinterest_host(host):
        raise InvalidPinterestUrlError()
    path = parsed.path or ""
    if host in _SHORT_HOSTS:
        if not _SHORT_PATH.fullmatch(path):
            raise InvalidPinterestUrlError()
        return f"https://pin.it{path}"
    pin_id = _pin_id(path)
    if not pin_id:
        raise InvalidPinterestUrlError()
    return f"https://www.pinterest.com/pin/{pin_id}/"


def _clean(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = html.unescape(value).replace("\xa0", " ")
    text = re.sub(r"<[^>]+>", " ", text)
    lines = (" ".join(line.split()) for line in text.replace("\r", "\n").split("\n"))
    return "\n".join(line for line in lines if line).strip()


def _strip_seo(value: str) -> str:
    return _SEO_SUFFIX.sub("", value).strip()


def _decode_json_string(value: str) -> object | None:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return None


def _relay_payloads(body: str) -> list[object]:
    decoder = json.JSONDecoder()
    payloads: list[object] = []
    start = body.find("(")
    if start < 0:
        return payloads
    pos = start + 1
    while pos < len(body):
        while pos < len(body) and body[pos] in " ,":
            pos += 1
        if pos >= len(body) or body[pos] == ")":
            break
        try:
            value, pos = decoder.raw_decode(body, pos)
        except json.JSONDecodeError:
            break
        if isinstance(value, str):
            decoded = _decode_json_string(unquote(value))
            payloads.append(decoded if decoded is not None else value)
        else:
            payloads.append(value)
    return payloads


def _pin_matches(obj: dict, pin_id: str) -> bool:
    entity = str(obj.get("entityId") or obj.get("entity_id") or "")
    ident = obj.get("id")
    if entity == pin_id or str(ident) == pin_id:
        return True
    if isinstance(ident, str):
        try:
            decoded = base64.b64decode(ident + "=" * (-len(ident) % 4), validate=False).decode("utf-8", "ignore")
        except (ValueError, TypeError):
            return False
        return decoded == f"Pin:{pin_id}"
    return False


def _walk_pins(obj: object, pin_id: str, found: list[dict]) -> None:
    if isinstance(obj, dict):
        if _pin_matches(obj, pin_id) and any(key in obj for key in (
                "description", "gridTitle", "grid_title", "closeupUnifiedDescription", "link", "images_orig")):
            found.append(obj)
        for value in obj.values():
            _walk_pins(value, pin_id, found)
    elif isinstance(obj, list):
        for value in obj:
            _walk_pins(value, pin_id, found)


def _first(pins: list[dict], *keys: str) -> object | None:
    for key in keys:
        for pin in pins:
            value = pin.get(key)
            if value not in (None, "", [], {}):
                return value
    return None


def _image_from_pin(pin: dict) -> str:
    for key in ("images_orig", "imagesOrig", "images_736x", "images_564x", "images_474x", "images_236x"):
        value = pin.get(key)
        if isinstance(value, dict) and isinstance(value.get("url"), str) and value["url"]:
            return value["url"]
    for key in ("imageLargeUrl", "image_large_url"):
        value = pin.get(key)
        if isinstance(value, str) and value:
            return value
    images = pin.get("images")
    if isinstance(images, dict):
        for key in ("orig", "736x", "564x", "474x", "236x"):
            value = images.get(key)
            if isinstance(value, dict) and isinstance(value.get("url"), str) and value["url"]:
                return value["url"]
    return ""


def _story_text(pin: dict) -> str:
    story = pin.get("storyPinData") or pin.get("story_pin_data")
    if not isinstance(story, dict):
        return ""
    parts: list[str] = []

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in ("text", "content") and isinstance(value, str) and _clean(value):
                    parts.append(_clean(value))
                else:
                    walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(story)
    return "\n".join(dict.fromkeys(parts))


def parse_pinterest_page(page_html: str, pin_id: str) -> dict:
    parser = _MetaParser()
    parser.feed(page_html)
    meta = parser.meta
    pins: list[dict] = []
    ld_objects: list[dict] = []
    for attrs, body in _SCRIPT.findall(page_html):
        lowered = attrs.lower()
        if "ld+json" in lowered:
            data = _decode_json_string(body.strip())
            if isinstance(data, dict):
                ld_objects.append(data)
            elif isinstance(data, list):
                ld_objects.extend(item for item in data if isinstance(item, dict))
            continue
        if "data-relay-completed-request" in lowered:
            for payload in _relay_payloads(body):
                _walk_pins(payload, pin_id, pins)
            continue
        if "__pws_data__" in lowered:
            data = _decode_json_string(body.strip())
            if data is not None:
                _walk_pins(data, pin_id, pins)

    ld = next((item for item in ld_objects if item.get("@type") in (
        "SocialMediaPosting", "Recipe", "Article", "NewsArticle", "Product", "VideoObject")), ld_objects[0] if ld_objects else {})

    title = _clean(_first(pins, "closeupUnifiedTitle", "unauthOnPageTitle", "gridTitle", "grid_title", "title"))
    if not title:
        title = _strip_seo(_clean(ld.get("headline") or ld.get("name") or meta.get("og:title") or parser.title))
    description = _clean(_first(pins, "closeupUnifiedDescription", "unauthOnPageDescription", "description",
                                "gridDescription", "grid_description"))
    if not description:
        description = _story_text(next((pin for pin in pins if pin.get("storyPinData") or pin.get("story_pin_data")), {}))
    if not description:
        description = _strip_seo(_clean(ld.get("articleBody") or ld.get("description") or meta.get("og:description")
                                        or meta.get("description")))
    if description and title and description == title:
        description = ""

    link = _clean(_first(pins, "link", "trackedLink", "tracked_link", "mobileLink", "mobile_link"))
    shared = ld.get("sharedContent") if isinstance(ld.get("sharedContent"), dict) else {}
    if not link:
        link = _clean(shared.get("url") or meta.get("pinterestapp:source") or meta.get("og:see_also"))

    image_url = ""
    for pin in pins:
        image_url = _image_from_pin(pin)
        if image_url:
            break
    if not image_url:
        ld_image = ld.get("image")
        if isinstance(ld_image, list) and ld_image:
            ld_image = ld_image[0]
        if isinstance(ld_image, dict):
            ld_image = ld_image.get("url")
        image_url = _clean(ld_image) or _clean(meta.get("og:image") or meta.get("twitter:image:src"))

    author = ""
    pinner = _first(pins, "pinner", "originPinner", "origin_pinner")
    if isinstance(pinner, dict):
        author = _clean(pinner.get("fullName") or pinner.get("full_name") or pinner.get("username"))
    if not author and isinstance(ld.get("author"), dict):
        author = _clean(ld["author"].get("name"))
    if not author:
        pinner_url = meta.get("pinterestapp:pinner") or ""
        parts = [part for part in urlparse(pinner_url).path.split("/") if part]
        author = parts[0] if parts else ""
    board = _first(pins, "board")
    board_name = _clean(board.get("name")) if isinstance(board, dict) else ""

    is_video = bool(_first(pins, "isVideo", "is_video")) or ld.get("@type") == "VideoObject"
    created = _clean(_first(pins, "createdAt", "created_at") or ld.get("datePublished") or meta.get("og:updated_time"))
    permalink = _clean(meta.get("og:url")) or f"https://www.pinterest.com/pin/{pin_id}/"
    return {
        "title": title,
        "description": description,
        "link": link,
        "image_url": image_url,
        "author": author,
        "board": board_name,
        "is_video": is_video,
        "created": created or None,
        "permalink": permalink,
        "found": bool(pins or ld or meta.get("og:image") or meta.get("og:description")),
    }


def _client():
    import httpx

    try:
        import truststore

        truststore.inject_into_ssl()
    except ImportError:
        pass
    return httpx.Client(headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml",
                                 "Accept-Language": "en-US,en;q=0.9"},
                        timeout=20, follow_redirects=False)


def _fetch_html(url: str) -> tuple[str, str]:
    import httpx

    current = url
    try:
        with _client() as client:
            for _ in range(MAX_REDIRECTS + 1):
                parsed = urlparse(current)
                if parsed.scheme not in ("http", "https") or not _is_pinterest_host(_host(current)):
                    raise PinterestFetchError("The link did not resolve to a Pinterest pin.")
                with client.stream("GET", current) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location") or ""
                        if not location:
                            raise PinterestFetchError("Pinterest returned an empty redirect.")
                        current = urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise PinterestFetchError("Pinterest did not return the pin (removed, private, or blocked).")
                    body = b""
                    for chunk in response.iter_bytes():
                        body += chunk
                        if len(body) > MAX_PAGE_BYTES:
                            raise PinterestFetchError("The Pinterest page was too large to read.")
                    return body.decode(response.encoding or "utf-8", errors="replace"), current
    except ServiceError:
        raise
    except httpx.HTTPError as exc:
        logger.warning("Pinterest fetch failed for %s: %s", url, exc)
        raise PinterestFetchError("Could not load the Pinterest pin (network error or timeout).") from exc
    raise PinterestFetchError("Pinterest redirected too many times.")


def _browser_html(url: str, timeout_ms: int) -> tuple[str, str]:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
            try:
                context = browser.new_context(locale="en-US", user_agent=USER_AGENT, viewport={"width": 1366, "height": 900})
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                page.wait_for_timeout(1200)
                final_url = page.url
                if not _is_pinterest_host(_host(final_url)):
                    raise PinterestFetchError("The link did not resolve to a Pinterest pin.")
                return page.content(), final_url
            finally:
                browser.close()
    except ServiceError:
        raise
    except PlaywrightError as exc:
        logger.warning("Pinterest browser fetch failed for %s: %s", url, exc)
        raise PinterestFetchError("Could not load the Pinterest pin (browser error or timeout).") from exc


def _download_pin_image(url: str | None) -> dict | None:
    image = _download_image(url, set(), CDN_SUFFIXES)
    if image or not url:
        return image
    host = _host(url)
    if not any(host.endswith(suffix) for suffix in CDN_SUFFIXES):
        return None
    import httpx

    try:
        with _client() as client:
            response = client.get(url, headers={"Accept": "image/*"})
            content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            body = response.content
            if response.status_code != 200 or not body or len(body) > 10 * 1024 * 1024:
                return None
            if content_type not in ("image/gif", "image/bmp", "image/avif"):
                return None
            converted = io.BytesIO()
            Image.open(io.BytesIO(body)).convert("RGB").save(converted, format="JPEG", quality=92)
            jpeg = converted.getvalue()
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Pinterest image download failed: %s", exc)
        return None
    name = (PurePosixPath(urlparse(url).path).stem or "pin_image")[:80]
    return {
        "source_url": url,
        "filename": f"{name}.jpg",
        "content_type": "image/jpeg",
        "size_bytes": len(jpeg),
        "data_url": f"data:image/jpeg;base64,{base64.b64encode(jpeg).decode('ascii')}",
    }


def _upgrade_image(url: str) -> str:
    parsed = urlparse(url)
    if not _host(url).endswith(".pinimg.com"):
        return url
    path = re.sub(r"/(?:\d+x\d*|\d+x)/", "/originals/", parsed.path, count=1)
    return parsed._replace(path=path).geturl()


def fetch_pinterest_pin(url: str, settings: Settings) -> dict:
    pin_url = normalize_pinterest_url(url)
    page_html, final_url = _fetch_html(pin_url)
    pin_id = _pin_id(urlparse(final_url).path or "")
    if not pin_id:
        raise PinterestFetchError("The link did not resolve to a Pinterest pin.")
    raw = parse_pinterest_page(page_html, pin_id)
    if not raw["title"] and not raw["description"] and not raw["image_url"]:
        timeout_ms = int(settings.web_capture_timeout_seconds * 1000)
        page_html, final_url = _browser_html(final_url, timeout_ms)
        pin_id = _pin_id(urlparse(final_url).path or "") or pin_id
        raw = parse_pinterest_page(page_html, pin_id)
    if not raw["found"] or (not raw["title"] and not raw["description"] and not raw["image_url"]):
        raise PinterestFetchError("Pinterest did not return this pin (removed, private, or blocked).")

    title, body = raw["title"], raw["description"]
    if title.lower() in ("pinterest", "pinterest - pinterest"):
        title = ""
    text = "\n\n".join(part for part in (title, body) if part)
    candidates = [raw["link"], *_URL.findall(text)]
    embedded = list(dict.fromkeys(
        link.rstrip(".,;") for link in candidates
        if isinstance(link, str) and link.startswith(("http://", "https://")) and not _is_internal(link)
    ))
    image_url = raw["image_url"]
    image = _download_pin_image(_upgrade_image(image_url)) if image_url else None
    if image is None and image_url:
        image = _download_pin_image(image_url)
    source_name = raw["author"] or raw["board"] or "Pinterest"
    if raw["author"] and raw["board"]:
        source_name = f"{raw['author']} · {raw['board']}"
    return {
        "success": True,
        "platform": "pinterest",
        "source_url": url,
        "permalink": raw["permalink"] if _is_pinterest_host(_host(raw["permalink"])) else f"https://www.pinterest.com/pin/{pin_id}/",
        "post_id": pin_id,
        "source_name": source_name,
        "post_type": "video" if raw["is_video"] else "photo" if image else "text",
        "created": raw["created"],
        "title": title,
        "body": body,
        "post_text": text,
        "embedded_urls": embedded,
        "embedded_url": embedded[0] if embedded else None,
        "image": image,
        "image_candidates": 1 if image_url else 0,
        "text_source": "pin" if text else None,
    }
