"""Extract the text, outbound link and image of one public Instagram or Threads post.

Both sites include the post in server-rendered JSON when the page is requested
as a link-preview crawler. Only Instagram and Threads hosts are opened. Outbound
links are returned and never visited here. Images are downloaded only from
Meta's image CDNs (*.cdninstagram.com and *.fbcdn.net).
"""

from __future__ import annotations

import base64
import html
import io
import json
import logging
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from PIL import Image

from app.config import Settings
from app.exceptions import ServiceError
from app.services.reddit_fetcher import USER_AGENT, _download_image, _host

logger = logging.getLogger(__name__)

INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com", "instagr.am", "www.instagr.am"}
THREADS_HOSTS = {"threads.com", "www.threads.com", "threads.net", "www.threads.net"}
INTERNAL_SUFFIXES = ("instagram.com", "instagr.am", "cdninstagram.com", "threads.com", "threads.net",
                     "fbcdn.net", "facebook.com", "fb.com")
CDN_SUFFIXES = (".cdninstagram.com", ".fbcdn.net")
_IG_POST = re.compile(
    r"^/(?:(?P<user>[A-Za-z0-9._]{1,30})/)?(?P<kind>p|reel|reels|tv)/(?P<code>[A-Za-z0-9_-]{5,40})(?:/.*)?$",
    re.IGNORECASE,
)
_IG_SHARE = re.compile(r"^/share/(?:(?:p|reel|reels)/)?(?P<code>[A-Za-z0-9_-]{5,40})/?$", re.IGNORECASE)
_TH_POST = re.compile(
    r"^/(?:@(?P<user>[A-Za-z0-9._]{1,30})/post|t)/(?P<code>[A-Za-z0-9_-]{5,40})(?:/.*)?$",
    re.IGNORECASE,
)
_TH_SHARE = re.compile(r"^/share/(?P<code>[A-Za-z0-9_-]{5,40})/?$", re.IGNORECASE)
_SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.IGNORECASE | re.DOTALL)
_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_IG_OG_DESC = re.compile(
    r"^.*?\bon\s+(?P<date>[A-Z][a-z]+ \d{1,2}, \d{4}):\s*[\"“](?P<text>.*)[\"”]\.?\s*$",
    re.DOTALL,
)
_IG_OG_TITLE = re.compile(r"^(?P<name>.+?)\s+on Instagram:\s*[\"“](?P<text>.*)[\"”]\s*$", re.DOTALL)
_TH_OG_TITLE = re.compile(r"^(?P<name>.+?)\s+\(@(?P<handle>[A-Za-z0-9._]{1,30})\)\s+on Threads$", re.IGNORECASE)
_LINK_WRAPPERS = {"l.instagram.com", "l.threads.com", "l.threads.net", "l.facebook.com", "lm.facebook.com"}
PREVIEW_AGENT = "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 5
_INVISIBLE = dict.fromkeys(map(ord, "\u2060\u2063\u200b\ufeff"), None)


class InstagramFetchError(ServiceError):
    code = "INSTAGRAM_FETCH_FAILED"
    status_code = 502


class InvalidInstagramUrlError(ServiceError):
    code = "INVALID_INSTAGRAM_URL"
    status_code = 400
    default_message = "Enter an Instagram post URL, e.g. https://www.instagram.com/p/<code>/ or https://www.instagram.com/reel/<code>/."


class ThreadsFetchError(ServiceError):
    code = "THREADS_FETCH_FAILED"
    status_code = 502


class InvalidThreadsUrlError(ServiceError):
    code = "INVALID_THREADS_URL"
    status_code = 400
    default_message = "Enter a Threads post URL, e.g. https://www.threads.com/@<user>/post/<code>."


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "meta":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        name = (values.get("property") or values.get("name") or "").lower()
        content = values.get("content") or ""
        if name and content and name not in self.meta:
            self.meta[name] = content


def _with_scheme(url: str) -> str:
    url = (url or "").strip()
    if url and not re.match(r"^https?://", url, re.IGNORECASE):
        return "https://" + url
    return url


def is_instagram_url(url: str) -> bool:
    return _host(_with_scheme(url or "")).rstrip(".") in INSTAGRAM_HOSTS


def is_threads_url(url: str) -> bool:
    return _host(_with_scheme(url or "")).rstrip(".") in THREADS_HOSTS


def _is_internal(url: str) -> bool:
    host = _host(url).rstrip(".")
    return any(host == suffix or host.endswith("." + suffix) for suffix in INTERNAL_SUFFIXES)


def _unwrap(url: str) -> str:
    host = _host(url).rstrip(".")
    if host not in _LINK_WRAPPERS:
        return url
    target = parse_qs(urlparse(url).query).get("u", [""])[0]
    return unquote(target) if target else url


def normalize_instagram_url(url: str) -> str:
    url = _with_scheme(url)
    parsed = urlparse(url)
    host = _host(url).rstrip(".")
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password or host not in INSTAGRAM_HOSTS:
        raise InvalidInstagramUrlError()
    path = parsed.path or ""
    share = _IG_SHARE.match(path)
    if share:
        return f"https://www.instagram.com{path if path.endswith('/') else path + '/'}"
    match = _IG_POST.match(path)
    if not match:
        raise InvalidInstagramUrlError()
    kind = match.group("kind").lower()
    if kind == "reels":
        kind = "reel"
    return f"https://www.instagram.com/{kind}/{match.group('code')}/"


def normalize_threads_url(url: str) -> str:
    url = _with_scheme(url)
    parsed = urlparse(url)
    host = _host(url).rstrip(".")
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password or host not in THREADS_HOSTS:
        raise InvalidThreadsUrlError()
    path = parsed.path or ""
    share = _TH_SHARE.match(path)
    if share:
        return f"https://www.threads.com/share/{share.group('code')}"
    match = _TH_POST.match(path)
    if not match:
        raise InvalidThreadsUrlError()
    user = match.group("user")
    if user:
        return f"https://www.threads.com/@{user}/post/{match.group('code')}"
    return f"https://www.threads.com/t/{match.group('code')}"


def _code_of(url: str, platform: str) -> str | None:
    path = urlparse(url).path or ""
    match = (_IG_POST if platform == "instagram" else _TH_POST).match(path)
    return match.group("code") if match else None


def _clean(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = html.unescape(value).replace("\xa0", " ").translate(_INVISIBLE)
    lines = (" ".join(line.split()) for line in text.replace("\r", "\n").split("\n"))
    cleaned: list[str] = []
    blank = False
    for line in lines:
        if not line:
            if cleaned and not blank:
                cleaned.append("")
            blank = True
            continue
        cleaned.append(line)
        blank = False
    return "\n".join(cleaned).strip()


def _json_payloads(page_html: str) -> list[object]:
    payloads: list[object] = []
    for attrs, body in _SCRIPT.findall(page_html):
        if "application/json" not in attrs.lower() and "ld+json" not in attrs.lower():
            continue
        try:
            payloads.append(json.loads(body.strip()))
        except json.JSONDecodeError:
            continue
    return payloads


def _find_media(obj: object, code: str, found: list[dict]) -> None:
    if isinstance(obj, dict):
        if (obj.get("code") == code or obj.get("shortcode") == code) and any(
                key in obj for key in ("caption", "image_versions2", "text_post_app_info", "display_uri")):
            found.append(obj)
        for value in obj.values():
            _find_media(value, code, found)
    elif isinstance(obj, list):
        for value in obj:
            _find_media(value, code, found)


def _caption(media: dict) -> str:
    caption = media.get("caption")
    if isinstance(caption, dict):
        return _clean(caption.get("text"))
    return _clean(caption)


def _threads_text(media: dict) -> str:
    info = media.get("text_post_app_info") if isinstance(media.get("text_post_app_info"), dict) else {}
    fragments = info.get("text_fragments") if isinstance(info.get("text_fragments"), dict) else {}
    parts: list[str] = []
    for fragment in fragments.get("fragments") or []:
        if not isinstance(fragment, dict):
            continue
        link = fragment.get("link_fragment") if isinstance(fragment.get("link_fragment"), dict) else {}
        target = link.get("url") or fragment.get("linkified_web_url") or ""
        plain = fragment.get("plaintext") or ""
        if isinstance(target, str) and target.startswith(("http://", "https://")):
            parts.append(_unwrap(target))
        elif isinstance(plain, str):
            parts.append(plain)
    joined = _clean("".join(parts))
    return joined or _caption(media)


def _best_candidate(media: dict) -> str:
    versions = media.get("image_versions2") if isinstance(media.get("image_versions2"), dict) else {}
    candidates = [item for item in versions.get("candidates") or [] if isinstance(item, dict) and isinstance(item.get("url"), str)]
    if candidates:
        sized = [item for item in candidates if 640 <= int(item.get("width") or 0) <= 1440]
        pool = sized or candidates
        best = max(pool, key=lambda item: int(item.get("width") or 0) * int(item.get("height") or 0))
        return best["url"]
    display = media.get("display_uri") or media.get("display_url")
    return display if isinstance(display, str) and display.startswith("http") else ""


def _media_image(media: dict) -> tuple[str, bool]:
    carousel = media.get("carousel_media")
    if isinstance(carousel, list):
        for item in carousel:
            if isinstance(item, dict):
                image, video = _media_image(item)
                if image:
                    return image, video
    image = _best_candidate(media)
    video = media.get("media_type") == 2 or bool(media.get("video_versions"))
    if image:
        return image, video
    info = media.get("text_post_app_info") if isinstance(media.get("text_post_app_info"), dict) else {}
    preview = info.get("link_preview_attachment") if isinstance(info.get("link_preview_attachment"), dict) else {}
    preview_image = preview.get("image_url")
    if isinstance(preview_image, str) and preview_image.startswith("http"):
        return preview_image, False
    share = info.get("share_info") if isinstance(info.get("share_info"), dict) else {}
    for key in ("quoted_post", "quoted_attachment_post", "reposted_post"):
        quoted = share.get(key)
        if isinstance(quoted, dict):
            image, video = _media_image(quoted)
            if image:
                return image, video
    return "", video


def _threads_links(media: dict) -> list[str]:
    info = media.get("text_post_app_info") if isinstance(media.get("text_post_app_info"), dict) else {}
    links: list[str] = []
    preview = info.get("link_preview_attachment") if isinstance(info.get("link_preview_attachment"), dict) else {}
    for key in ("raw_url", "url"):
        value = preview.get(key)
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            links.append(_unwrap(value))
    fragments = info.get("text_fragments") if isinstance(info.get("text_fragments"), dict) else {}
    for fragment in fragments.get("fragments") or []:
        if not isinstance(fragment, dict):
            continue
        link = fragment.get("link_fragment") if isinstance(fragment.get("link_fragment"), dict) else {}
        for value in (link.get("url"), fragment.get("linkified_web_url")):
            if isinstance(value, str) and value.startswith(("http://", "https://")):
                links.append(_unwrap(value))
    return links


def _iso(timestamp: object) -> str | None:
    try:
        return datetime.fromtimestamp(int(timestamp), tz=timezone.utc).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _source_name(full_name: str, username: str, fallback: str) -> str:
    if full_name and username:
        return f"@{username}" if full_name.lower() == username.lower() else f"{full_name} (@{username})"
    if username:
        return f"@{username}"
    return full_name or fallback


def _meta(page_html: str) -> dict[str, str]:
    parser = _MetaParser()
    parser.feed(page_html)
    return parser.meta


def _instagram_meta_text(meta: dict[str, str]) -> str:
    description = meta.get("og:description") or ""
    match = _IG_OG_DESC.match(description.strip())
    if match:
        return _clean(match.group("text"))
    title = meta.get("og:title") or ""
    match = _IG_OG_TITLE.match(title.strip())
    if match:
        return _clean(match.group("text"))
    return ""


def parse_meta_page(page_html: str, code: str, platform: str) -> dict:
    meta = _meta(page_html)
    found: list[dict] = []
    for payload in _json_payloads(page_html):
        _find_media(payload, code, found)
    media = next((item for item in found if "image_versions2" in item or "text_post_app_info" in item or "display_uri" in item),
                 found[0] if found else {})

    user = media.get("user") if isinstance(media.get("user"), dict) else {}
    username = _clean(user.get("username"))
    full_name = _clean(user.get("full_name"))
    if platform == "threads":
        text = _threads_text(media)
    else:
        text = _caption(media)
    image_url, is_video = _media_image(media) if media else ("", False)
    links = _threads_links(media) if platform == "threads" and media else []

    if not text:
        if platform == "instagram":
            text = _instagram_meta_text(meta)
        else:
            text = _clean(meta.get("og:description") or meta.get("twitter:description"))
    if not username or not full_name:
        title = meta.get("og:title") or meta.get("twitter:title") or ""
        if platform == "threads":
            match = _TH_OG_TITLE.match(_clean(title))
            if match:
                full_name = full_name or match.group("name").strip()
                username = username or match.group("handle")
        else:
            match = _IG_OG_TITLE.match(title.strip())
            if match and not full_name:
                full_name = _clean(match.group("name"))
            twitter_title = meta.get("twitter:title") or ""
            handle = re.search(r"\(@([A-Za-z0-9._]{1,30})\)", twitter_title)
            if handle and not username:
                username = handle.group(1)
    fallback_image = meta.get("og:image") or meta.get("twitter:image") or ""
    if fallback_image and not any(_host(fallback_image).endswith(suffix) for suffix in CDN_SUFFIXES):
        fallback_image = ""
    if not image_url and not media and fallback_image:
        image_url = fallback_image
        is_video = (meta.get("og:type") or "").lower().startswith("video") or "video" in (meta.get("twitter:title") or "").lower()

    created = _iso(media.get("taken_at")) if media.get("taken_at") else None
    return {
        "text": text,
        "username": username,
        "full_name": full_name,
        "image_url": image_url,
        "fallback_image_url": fallback_image if image_url and fallback_image != image_url else "",
        "links": links,
        "created": created,
        "is_video": is_video,
        "found": bool(media) or bool(text) or bool(image_url),
        "structured": bool(media),
    }


def _client():
    import httpx

    try:
        import truststore

        truststore.inject_into_ssl()
    except ImportError:
        pass
    return httpx.Client(headers={"User-Agent": PREVIEW_AGENT, "Accept": "text/html,application/xhtml+xml",
                                 "Accept-Language": "en-US,en;q=0.9"},
                        timeout=20, follow_redirects=False)


def _fetch_html(url: str, platform: str) -> tuple[str, str]:
    import httpx

    hosts = INSTAGRAM_HOSTS if platform == "instagram" else THREADS_HOSTS
    error = InstagramFetchError if platform == "instagram" else ThreadsFetchError
    label = "Instagram" if platform == "instagram" else "Threads"
    current = url
    try:
        with _client() as client:
            for _ in range(MAX_REDIRECTS + 1):
                parsed = urlparse(current)
                if parsed.scheme not in ("http", "https") or _host(current).rstrip(".") not in hosts:
                    raise error(f"The link did not resolve to an {label} post.")
                if "/accounts/login" in (parsed.path or "") or (parsed.path or "").startswith("/login"):
                    raise error(f"{label} did not show this post without logging in (private or removed post).")
                with client.stream("GET", current) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location") or ""
                        if not location:
                            raise error(f"{label} returned an empty redirect.")
                        current = urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise error(f"{label} did not return the post (removed, private, or blocked).")
                    body = b""
                    for chunk in response.iter_bytes():
                        body += chunk
                        if len(body) > MAX_PAGE_BYTES:
                            raise error(f"The {label} page was too large to read.")
                    return body.decode(response.encoding or "utf-8", errors="replace"), current
    except ServiceError:
        raise
    except httpx.HTTPError as exc:
        logger.warning("%s fetch failed for %s: %s", label, url, exc)
        raise error(f"Could not load the {label} post (network error or timeout).") from exc
    raise error(f"{label} redirected too many times.")


def _download_meta_image(url: str | None) -> dict | None:
    if not url:
        return None
    host = _host(url)
    if not any(host.endswith(suffix) for suffix in CDN_SUFFIXES):
        return None
    image = _download_image(url, set(), CDN_SUFFIXES)
    if image:
        return image
    import httpx

    try:
        with _client() as client:
            response = client.get(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*"})
            content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            body = response.content
            if response.status_code != 200 or not body or len(body) > 10 * 1024 * 1024:
                return None
            if content_type not in ("image/gif", "image/bmp", "image/avif", "image/heic", "image/heif"):
                return None
            converted = io.BytesIO()
            Image.open(io.BytesIO(body)).convert("RGB").save(converted, format="JPEG", quality=92)
            jpeg = converted.getvalue()
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Meta image download failed: %s", exc)
        return None
    name = (PurePosixPath(urlparse(url).path).stem or "post_image")[:80]
    return {
        "source_url": url,
        "filename": f"{name}.jpg",
        "content_type": "image/jpeg",
        "size_bytes": len(jpeg),
        "data_url": f"data:image/jpeg;base64,{base64.b64encode(jpeg).decode('ascii')}",
    }


def _result(url: str, platform: str, permalink: str, code: str, raw: dict) -> dict:
    text = raw["text"]
    candidates = [*raw["links"], *(_unwrap(link) for link in _URL.findall(text))]
    embedded = list(dict.fromkeys(
        link.rstrip(".,;") for link in candidates
        if isinstance(link, str) and link.startswith(("http://", "https://")) and not _is_internal(link)
    ))
    image_url = raw["image_url"]
    image = _download_meta_image(image_url) if image_url else None
    if image is None and raw.get("fallback_image_url"):
        image = _download_meta_image(raw["fallback_image_url"])
        if image:
            image_url = raw["fallback_image_url"]
    label = "Instagram" if platform == "instagram" else "Threads"
    return {
        "success": True,
        "platform": platform,
        "source_url": url,
        "permalink": permalink,
        "post_id": code,
        "source_name": _source_name(raw["full_name"], raw["username"], label),
        "post_type": "video" if raw["is_video"] else "photo" if image else "text",
        "created": raw["created"],
        "title": "",
        "body": text,
        "post_text": text,
        "embedded_urls": embedded,
        "embedded_url": embedded[0] if embedded else None,
        "image": image,
        "image_candidates": 1 if image_url else 0,
        "text_source": "post" if text else None,
    }


def fetch_instagram_post(url: str, settings: Settings) -> dict:
    del settings
    post_url = normalize_instagram_url(url)
    page_html, final_url = _fetch_html(post_url, "instagram")
    code = _code_of(final_url, "instagram") or _code_of(post_url, "instagram")
    if not code:
        raise InstagramFetchError("The link did not resolve to an Instagram post.")
    raw = parse_meta_page(page_html, code, "instagram")
    if not raw["found"] or (not raw["text"] and not raw["image_url"]):
        raise InstagramFetchError("Instagram did not show this post without logging in (private or removed post).")
    match = _IG_POST.match(urlparse(final_url).path or "") or _IG_POST.match(urlparse(post_url).path or "")
    kind = (match.group("kind").lower() if match else "p")
    if kind == "reels":
        kind = "reel"
    permalink = f"https://www.instagram.com/{kind}/{code}/"
    if raw["username"]:
        permalink = f"https://www.instagram.com/{raw['username']}/{kind}/{code}/"
    return _result(url, "instagram", permalink, code, raw)


def fetch_threads_post(url: str, settings: Settings) -> dict:
    del settings
    post_url = normalize_threads_url(url)
    page_html, final_url = _fetch_html(post_url, "threads")
    code = _code_of(final_url, "threads") or _code_of(post_url, "threads")
    if not code:
        raise ThreadsFetchError("The link did not resolve to a Threads post.")
    raw = parse_meta_page(page_html, code, "threads")
    if not raw["found"] or (not raw["text"] and not raw["image_url"]):
        raise ThreadsFetchError("Threads did not show this post without logging in (private or removed post).")
    user = raw["username"]
    permalink = f"https://www.threads.com/@{user}/post/{code}" if user else f"https://www.threads.com/t/{code}"
    return _result(url, "threads", permalink, code, raw)
