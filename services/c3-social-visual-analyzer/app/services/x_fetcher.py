"""Extract the text, outbound link and image of one public X (Twitter) post.

X serves the post's text and media in its link-preview metadata when the page
is requested as a preview crawler. Only X hosts are opened for the post itself.
Short t.co links are resolved from their redirect header; the destination is
returned and never visited. Images are downloaded only from X's image hosts.
"""

from __future__ import annotations

import base64
import html
import io
import logging
import re
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

from PIL import Image

from app.config import Settings
from app.exceptions import ServiceError
from app.services.reddit_fetcher import USER_AGENT, _download_image, _host

logger = logging.getLogger(__name__)

_X_HOSTS = {
    "x.com", "www.x.com", "mobile.x.com", "m.x.com",
    "twitter.com", "www.twitter.com", "mobile.twitter.com", "m.twitter.com",
}
_MIRROR_HOSTS = {
    "fxtwitter.com", "www.fxtwitter.com", "fixupx.com", "www.fixupx.com",
    "vxtwitter.com", "www.vxtwitter.com", "fixvx.com", "www.fixvx.com",
}
_SHORT_HOSTS = {"t.co", "www.t.co"}
INTERNAL_SUFFIXES = ("x.com", "twitter.com", "t.co", "twimg.com", "fxtwitter.com", "fixupx.com",
                     "vxtwitter.com", "fixvx.com")
IMAGE_HOSTS = {"pbs.twimg.com", "jf.x.com"}
IMAGE_SUFFIXES = (".twimg.com",)
_STATUS_PATH = re.compile(
    r"^/(?:i/web/|i/)?(?:(?P<user>[A-Za-z0-9_]{1,15})/)?status(?:es)?/(?P<id>\d{1,25})"
    r"(?:/(?:photo|video)/\d+)?/?$",
    re.IGNORECASE,
)
_SHORT_PATH = re.compile(r"^/[A-Za-z0-9_-]{4,}/?$")
_URL = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_AUTHOR_TITLE = re.compile(r"^(?P<name>.+?)\s+\(@(?P<handle>[A-Za-z0-9_]{1,15})\)\s+on\s+X$", re.IGNORECASE)
PREVIEW_AGENT = "Twitterbot/1.0"
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 5
_MEDIA_MARKERS = ("/media/", "_video_thumb/", "/media-preview/", "/tweet_video_thumb/", "/amplify_video_thumb/")


class XFetchError(ServiceError):
    code = "X_FETCH_FAILED"
    status_code = 502


class InvalidXUrlError(ServiceError):
    code = "INVALID_X_URL"
    status_code = 400
    default_message = ("Enter an X post URL, e.g. https://x.com/<user>/status/<id> "
                       "or https://twitter.com/<user>/status/<id>.")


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


class _OEmbedParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []
        self._in_paragraph = False
        self._done = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._done:
            return
        if tag == "p":
            self._in_paragraph = True
        elif self._in_paragraph and tag == "br":
            self.parts.append("\n")
        elif self._in_paragraph and tag == "a":
            href = dict(attrs).get("href") or ""
            if href:
                self.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self._in_paragraph:
            self._in_paragraph = False
            self._done = True

    def handle_data(self, data: str) -> None:
        if self._in_paragraph:
            self.parts.append(data)


def _with_scheme(url: str) -> str:
    url = (url or "").strip()
    if url and not re.match(r"^https?://", url, re.IGNORECASE):
        return "https://" + url
    return url


def _is_x_host(host: str) -> bool:
    return (host or "").lower().rstrip(".") in _X_HOSTS


def is_x_url(url: str) -> bool:
    host = _host(_with_scheme(url or "")).rstrip(".")
    return host in _X_HOSTS or host in _MIRROR_HOSTS or host in _SHORT_HOSTS


def _is_internal(url: str) -> bool:
    host = _host(url).rstrip(".")
    return any(host == suffix or host.endswith("." + suffix) for suffix in INTERNAL_SUFFIXES)


def _status_match(path: str) -> re.Match[str] | None:
    return _STATUS_PATH.match(path or "")


def normalize_x_url(url: str) -> str:
    url = _with_scheme(url)
    parsed = urlparse(url)
    host = _host(url).rstrip(".")
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
        raise InvalidXUrlError()
    path = parsed.path or ""
    if host in _SHORT_HOSTS:
        if not _SHORT_PATH.fullmatch(path):
            raise InvalidXUrlError()
        return f"https://t.co{path}"
    if host not in _X_HOSTS and host not in _MIRROR_HOSTS:
        raise InvalidXUrlError()
    match = _status_match(path)
    if not match:
        raise InvalidXUrlError()
    user = match.group("user") or "i"
    if user.lower() in ("i", "web"):
        return f"https://x.com/i/status/{match.group('id')}"
    return f"https://x.com/{user}/status/{match.group('id')}"


def _clean(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = html.unescape(value).replace("\xa0", " ")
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


def _js_string(source: str, start: int) -> tuple[str, int] | None:
    if start >= len(source) or source[start] not in "\"'":
        return None
    quote = source[start]
    chars: list[str] = []
    pos = start + 1
    while pos < len(source):
        char = source[pos]
        if char == "\\":
            if pos + 1 >= len(source):
                return None
            nxt = source[pos + 1]
            if nxt == "u" and pos + 5 < len(source):
                try:
                    chars.append(chr(int(source[pos + 2:pos + 6], 16)))
                    pos += 6
                    continue
                except ValueError:
                    return None
            if nxt == "x" and pos + 3 < len(source):
                try:
                    chars.append(chr(int(source[pos + 2:pos + 4], 16)))
                    pos += 4
                    continue
                except ValueError:
                    return None
            mapping = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
            chars.append(mapping.get(nxt, nxt))
            pos += 2
            continue
        if char == quote:
            return "".join(chars), pos + 1
        chars.append(char)
        pos += 1
    return None


def _object_span(source: str, start: int) -> str | None:
    if start >= len(source) or source[start] != "{":
        return None
    depth = 0
    pos = start
    while pos < len(source):
        char = source[pos]
        if char in "\"'":
            decoded = _js_string(source, pos)
            if decoded is None:
                return None
            pos = decoded[1]
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start:pos + 1]
        pos += 1
    return None


def _top_level_value(block: str, name: str) -> int | None:
    """Index of the value of a top-level property inside a JS object literal."""
    if not block.startswith("{"):
        return None
    depth = 0
    pos = 0
    while pos < len(block):
        char = block[pos]
        if char in "\"'":
            decoded = _js_string(block, pos)
            if decoded is None:
                return None
            pos = decoded[1]
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return None
        elif depth == 1 and (pos == 1 or block[pos - 1] in ",{"):
            match = re.match(rf"{re.escape(name)}:", block[pos:])
            if match:
                return pos + match.end()
        pos += 1
    return None


def _field(block: str, name: str) -> str | None:
    start = _top_level_value(block, name)
    if start is None:
        return None
    decoded = _js_string(block, start)
    return decoded[0] if decoded else None


def _nested(block: str, name: str) -> str | None:
    start = _top_level_value(block, name)
    if start is None:
        return None
    match = re.match(r"(?:\$R\[\d+\]=)?\{", block[start:])
    if not match:
        return None
    return _object_span(block, start + match.end() - 1)


def _head_metadata(page_html: str, post_id: str) -> str | None:
    for match in re.finditer(r"headMetadata:(?:\$R\[\d+\]=)?\{", page_html):
        block = _object_span(page_html, match.end() - 1)
        if not block:
            continue
        canonical = _field(block, "canonicalUrl") or ""
        app_link = _field(block, "appLinkUrl") or ""
        if post_id in canonical or app_link.endswith(f"id={post_id}"):
            return block
    return None


def _is_profile_image(url: str) -> bool:
    path = urlparse(url).path.lower()
    return "/profile_images/" in path or "/profile_banners/" in path


def _is_media_image(url: str) -> bool:
    host = _host(url)
    if not (host in IMAGE_HOSTS or any(host.endswith(suffix) for suffix in IMAGE_SUFFIXES)):
        return False
    if _is_profile_image(url):
        return False
    path = urlparse(url).path.lower()
    return any(marker in path for marker in _MEDIA_MARKERS)


def _prefer_jpeg(url: str) -> str:
    parsed = urlparse(url)
    if _host(url) != "pbs.twimg.com":
        return url
    query = parse_qs(parsed.query, keep_blank_values=True)
    path = parsed.path
    if "format" in query:
        query["format"] = ["jpg"]
        query["name"] = ["large"]
        return parsed._replace(query=urlencode({key: values[0] for key, values in query.items()})).geturl()
    if re.search(r"\.(?:jpg|jpeg|png|webp)$", path, re.IGNORECASE):
        query["name"] = ["large"]
        return parsed._replace(query=urlencode({key: values[0] for key, values in query.items()})).geturl()
    return url


def _author_from_title(title: str) -> tuple[str, str]:
    match = _AUTHOR_TITLE.match(_clean(title))
    if not match:
        return "", ""
    return match.group("name").strip(), match.group("handle").strip()


def parse_x_page(page_html: str, post_id: str) -> dict:
    parser = _MetaParser()
    parser.feed(page_html)
    meta = parser.meta
    head = _head_metadata(page_html, post_id) or ""
    metadata = ""
    if head:
        start = page_html.find(head)
        prefix = page_html[max(0, start - 4000):start]
        marker = prefix.rfind("metadata:")
        metadata = "{" + (prefix[marker:] if marker >= 0 else prefix) + "}"

    text = _clean(_field(head, "bodyText") or _field(head, "description") or meta.get("og:description")
                  or meta.get("twitter:description"))
    author = _clean(_field(metadata, "authorName"))
    handle = _clean(_field(head, "screenName") or _field(metadata, "screenName"))
    meta_name, meta_handle = _author_from_title(meta.get("og:title") or meta.get("twitter:title") or "")
    if not author:
        author = meta_name
    if not handle:
        handle = meta_handle or (meta.get("twitter:creator") or "").lstrip("@")
    created = _clean(_field(head, "publishedTime")) or None

    image_url = ""
    image_block = _nested(head, "image") if head else None
    if image_block:
        content = re.search(r"(?:^|[,{])isContent:(!0|true)", image_block)
        if content:
            image_url = _clean(_field(image_block, "preloadUrl") or _field(image_block, "url"))
    if not image_url and head:
        image_url = _clean(_field(head, "mediaPreviewImageUrl"))
    if not image_url:
        candidate = _clean(meta.get("og:image") or meta.get("twitter:image"))
        if candidate and _is_media_image(candidate):
            image_url = candidate
    if image_url and not _is_media_image(image_url):
        image_url = ""
    if image_url:
        image_url = _prefer_jpeg(image_url)

    permalink = _clean(_field(head, "canonicalUrl") or meta.get("og:url"))
    status = _clean(_field(head, "status")).lower()
    video = bool(re.search(r"(?:_video_thumb/|/media-preview/|/tweet_video_thumb/|/amplify_video_thumb/)", image_url))
    available = status in ("", "available")
    found = available and bool(text or image_url)
    return {
        "text": text,
        "author": author,
        "handle": handle,
        "image_url": image_url,
        "created": created,
        "permalink": permalink,
        "is_video": video,
        "found": found,
    }


def _client(user_agent: str = PREVIEW_AGENT):
    import httpx

    try:
        import truststore

        truststore.inject_into_ssl()
    except ImportError:
        pass
    return httpx.Client(headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml,application/json",
                                 "Accept-Language": "en-US,en;q=0.9"},
                        timeout=20, follow_redirects=False)


def _read_body(response) -> bytes:
    body = b""
    for chunk in response.iter_bytes():
        body += chunk
        if len(body) > MAX_PAGE_BYTES:
            raise XFetchError("The X post was too large to read.")
    return body


_TCO_REFRESH = re.compile(r"URL=(https?://[^\"'\s>]+)", re.IGNORECASE)
_TCO_REPLACE = re.compile(r"location\.replace\(\s*[\"'](https?:\\?/\\?/[^\"']+)[\"']\s*\)", re.IGNORECASE)


def _interstitial_target(body: str) -> str:
    match = _TCO_REFRESH.search(body) or _TCO_REPLACE.search(body)
    if not match:
        return ""
    return html.unescape(match.group(1).replace("\\/", "/"))


def _resolve_short(client, url: str) -> str:
    current = url
    for _ in range(MAX_REDIRECTS):
        if _host(current).rstrip(".") not in _SHORT_HOSTS:
            return current
        with client.stream("GET", current, headers={"User-Agent": PREVIEW_AGENT}) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location") or ""
                if not location:
                    return current
                current = urljoin(current, location)
                continue
            if response.status_code == 200:
                target = _interstitial_target(_read_body(response).decode(response.encoding or "utf-8", errors="replace"))
                if target:
                    current = target
                    continue
            return current
    return current


def _fetch_page(url: str) -> tuple[str, str]:
    import httpx

    current = url
    try:
        with _client() as client:
            if _host(current).rstrip(".") in _SHORT_HOSTS:
                current = _resolve_short(client, current)
                if not _is_x_host(_host(current)) or not _status_match(urlparse(current).path or ""):
                    raise InvalidXUrlError("That t.co link does not point to an X post.")
                current = normalize_x_url(current)
            for _ in range(MAX_REDIRECTS + 1):
                parsed = urlparse(current)
                if parsed.scheme not in ("http", "https") or not _is_x_host(_host(current)):
                    raise XFetchError("The link did not resolve to an X post.")
                with client.stream("GET", current) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location") or ""
                        if not location:
                            raise XFetchError("X returned an empty redirect.")
                        current = urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise XFetchError("X did not return the post (removed, private, or blocked).")
                    body = _read_body(response)
                    return body.decode(response.encoding or "utf-8", errors="replace"), current
    except ServiceError:
        raise
    except httpx.HTTPError as exc:
        logger.warning("X fetch failed for %s: %s", url, exc)
        raise XFetchError("Could not load the X post (network error or timeout).") from exc
    raise XFetchError("X redirected too many times.")


def _oembed(post_url: str) -> dict:
    import httpx

    endpoint = "https://publish.twitter.com/oembed?" + urlencode({"url": post_url, "omit_script": "1", "dnt": "1"})
    try:
        with _client(USER_AGENT) as client:
            response = client.get(endpoint, headers={"Accept": "application/json"})
            if response.status_code != 200:
                return {}
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("X oEmbed failed for %s: %s", post_url, exc)
        return {}
    if not isinstance(data, dict):
        return {}
    parser = _OEmbedParser()
    parser.feed(data.get("html") or "")
    author_url = data.get("author_url") or ""
    parts = [part for part in urlparse(author_url).path.split("/") if part]
    text = _clean("".join(parser.parts))
    return {
        "text": text,
        "author": _clean(data.get("author_name")),
        "handle": parts[0] if parts else "",
        "image_url": "",
        "created": None,
        "permalink": _clean(data.get("url")) or post_url,
        "is_video": False,
        "found": bool(text),
    }


def _fx_image(tweet: dict) -> tuple[str, bool]:
    media = tweet.get("media") if isinstance(tweet.get("media"), dict) else {}
    items = media.get("all") if isinstance(media.get("all"), list) else []
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type") or "").lower()
        if kind == "photo" and isinstance(item.get("url"), str):
            return item["url"], False
        thumb = item.get("thumbnail_url")
        if isinstance(thumb, str) and thumb:
            return thumb, kind in ("video", "gif")
    card = tweet.get("card") if isinstance(tweet.get("card"), dict) else {}
    image = card.get("image")
    if isinstance(image, dict) and isinstance(image.get("url"), str):
        return image["url"], False
    return "", False


def _fxtwitter(post_id: str) -> dict:
    import httpx

    try:
        with _client(USER_AGENT) as client:
            response = client.get(f"https://api.fxtwitter.com/status/{post_id}", headers={"Accept": "application/json"})
            if response.status_code != 200:
                return {}
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("X fallback lookup failed for %s: %s", post_id, exc)
        return {}
    tweet = data.get("tweet") if isinstance(data, dict) else None
    if not isinstance(tweet, dict):
        return {}
    author = tweet.get("author") if isinstance(tweet.get("author"), dict) else {}
    image_url, is_video = _fx_image(tweet)
    if not image_url and isinstance(tweet.get("quote"), dict):
        image_url, is_video = _fx_image(tweet["quote"])
    text = _clean(tweet.get("text"))
    return {
        "text": text,
        "author": _clean(author.get("name")),
        "handle": _clean(author.get("screen_name")),
        "image_url": _prefer_jpeg(image_url) if image_url and _is_media_image(image_url) else "",
        "created": _clean(tweet.get("created_at")) or None,
        "permalink": _clean(tweet.get("url")),
        "is_video": is_video,
        "found": bool(text or image_url),
    }


def _download_x_image(url: str | None) -> dict | None:
    if not url or not _is_media_image(url):
        return None
    image = _download_image(url, IMAGE_HOSTS, IMAGE_SUFFIXES)
    if image:
        return image
    import httpx

    try:
        with _client(USER_AGENT) as client:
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
        logger.warning("X image download failed: %s", exc)
        return None
    name = (PurePosixPath(urlparse(url).path).stem or "x_image")[:80]
    return {
        "source_url": url,
        "filename": f"{name}.jpg",
        "content_type": "image/jpeg",
        "size_bytes": len(jpeg),
        "data_url": f"data:image/jpeg;base64,{base64.b64encode(jpeg).decode('ascii')}",
    }


def _expand_links(text: str) -> str:
    """Replace t.co links with the destination named by X's redirect header."""
    import httpx

    links = list(dict.fromkeys(link.rstrip(".,;") for link in _URL.findall(text) if _host(link).rstrip(".") in _SHORT_HOSTS))
    if not links:
        return text
    replacements: dict[str, str] = {}
    try:
        with _client(PREVIEW_AGENT) as client:
            for link in links[:8]:
                try:
                    resolved = _resolve_short(client, link)
                except httpx.HTTPError as exc:
                    logger.warning("Could not resolve X short link %s: %s", link, exc)
                    continue
                if resolved and resolved != link:
                    replacements[link] = resolved
    except httpx.HTTPError as exc:
        logger.warning("X short-link lookup failed: %s", exc)
    for link, resolved in replacements.items():
        if _is_internal(resolved):
            text = text.replace(link, "")
        else:
            text = text.replace(link, resolved)
    return _clean(text)


def _source_name(author: str, handle: str) -> str:
    if author and handle:
        if author.lower() == handle.lower():
            return f"@{handle}"
        return f"{author} (@{handle})"
    if handle:
        return f"@{handle}"
    return author or "X"


def fetch_x_post(url: str, settings: Settings) -> dict:
    del settings
    post_url = normalize_x_url(url)
    raw: dict = {}
    final_url = post_url
    try:
        page_html, final_url = _fetch_page(post_url)
        match = _status_match(urlparse(final_url).path or "")
        if not match:
            raise XFetchError("The link did not resolve to an X post.")
        post_id = match.group("id")
        raw = parse_x_page(page_html, post_id)
    except InvalidXUrlError:
        raise
    except XFetchError as exc:
        logger.info("X page metadata unavailable for %s: %s", post_url, exc)
        match = _status_match(urlparse(post_url).path or "")
        if not match:
            raise
        post_id = match.group("id")

    if not raw.get("found"):
        raw = _fxtwitter(post_id) or raw
    if not raw.get("found"):
        raw = _oembed(f"https://x.com/i/status/{post_id}") or raw

    if not raw.get("found") or (not raw.get("text") and not raw.get("image_url")):
        raise XFetchError("X did not return this post (removed, private, or blocked).")

    text = _expand_links(raw.get("text") or "")
    embedded = list(dict.fromkeys(
        link.rstrip(".,;") for link in _URL.findall(text)
        if link.startswith(("http://", "https://")) and not _is_internal(link)
    ))
    image_url = raw.get("image_url") or ""
    image = _download_x_image(image_url) if image_url else None
    handle = raw.get("handle") or ""
    permalink = raw.get("permalink") or ""
    if not _is_x_host(_host(permalink)):
        user = handle or "i"
        permalink = f"https://x.com/{user}/status/{post_id}"
    else:
        permalink = normalize_x_url(permalink)
    return {
        "success": True,
        "platform": "x",
        "source_url": url,
        "permalink": permalink,
        "post_id": post_id,
        "source_name": _source_name(raw.get("author") or "", handle),
        "post_type": "video" if raw.get("is_video") else "photo" if image else "text",
        "created": raw.get("created"),
        "title": "",
        "body": text,
        "post_text": text,
        "embedded_urls": embedded,
        "embedded_url": embedded[0] if embedded else None,
        "image": image,
        "image_candidates": 1 if image_url else 0,
        "text_source": "post" if text else None,
    }
