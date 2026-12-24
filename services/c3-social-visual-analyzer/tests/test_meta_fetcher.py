import json

import pytest

from app.services.meta_fetcher import (
    InvalidInstagramUrlError,
    InvalidThreadsUrlError,
    is_instagram_url,
    is_threads_url,
    normalize_instagram_url,
    normalize_threads_url,
    parse_meta_page,
)


def _page(media: dict, meta: str = "") -> str:
    payload = json.dumps({"data": {"media": media}})
    return f'<html><head>{meta}</head><body><script type="application/json">{payload}</script></body></html>'


def test_instagram_and_threads_urls_are_recognized():
    assert is_instagram_url("https://www.instagram.com/p/DGsihzmzc3k/")
    assert is_instagram_url("instagram.com/nasa/reel/Dg0iHhQK_Q9/")
    assert is_instagram_url("https://instagr.am/p/DGsihzmzc3k/")
    assert not is_instagram_url("https://www.instagram.com.evil.example/p/DGsihzmzc3k/")
    assert is_threads_url("https://www.threads.com/@nasa/post/DXIhxghl_g9")
    assert is_threads_url("threads.net/@nasa/post/DXIhxghl_g9")
    assert not is_threads_url("https://threads.com.evil.example/@nasa/post/DXIhxghl_g9")
    assert not is_instagram_url("https://www.threads.com/@nasa/post/DXIhxghl_g9")


def test_normalize_instagram_and_threads_urls():
    assert normalize_instagram_url("https://www.instagram.com/nasa/p/DGsihzmzc3k/?igsh=abc") == \
        "https://www.instagram.com/p/DGsihzmzc3k/"
    assert normalize_instagram_url("instagram.com/reel/Dg0iHhQK_Q9/") == "https://www.instagram.com/reel/Dg0iHhQK_Q9/"
    assert normalize_threads_url("https://www.threads.net/@nasa/post/DXIhxghl_g9/slug") == \
        "https://www.threads.com/@nasa/post/DXIhxghl_g9"
    assert normalize_threads_url("https://www.threads.com/t/DXIhxghl_g9") == "https://www.threads.com/t/DXIhxghl_g9"
    with pytest.raises(InvalidInstagramUrlError):
        normalize_instagram_url("https://www.instagram.com/nasa/")
    with pytest.raises(InvalidThreadsUrlError):
        normalize_threads_url("https://www.threads.com/@nasa")


def test_parse_instagram_post():
    page = _page({
        "code": "DGsihzmzc3k",
        "media_type": 1,
        "taken_at": 1740916289,
        "caption": {"text": "Moon lander\u2063\n\nSee https://nasa.gov/moon"},
        "user": {"username": "nasa", "full_name": "NASA"},
        "image_versions2": {"candidates": [
            {"url": "https://scontent.cdninstagram.com/small.jpg", "width": 320, "height": 320},
            {"url": "https://scontent.cdninstagram.com/large.jpg", "width": 1080, "height": 1080},
        ]},
    })
    parsed = parse_meta_page(page, "DGsihzmzc3k", "instagram")
    assert parsed["found"]
    assert parsed["text"] == "Moon lander\n\nSee https://nasa.gov/moon"
    assert parsed["username"] == "nasa"
    assert parsed["image_url"] == "https://scontent.cdninstagram.com/large.jpg"
    assert not parsed["is_video"]


def test_parse_instagram_meta_fallback():
    page = ('<html><head><meta property="og:title" content="NASA on Instagram: &quot;Hello moon&quot;" />'
            '<meta property="og:description" content="10 likes - nasa on March 2, 2025: &quot;Hello moon&quot;." />'
            '<meta property="og:image" content="https://scontent.cdninstagram.com/a.jpg" /></head></html>')
    parsed = parse_meta_page(page, "DGsihzmzc3k", "instagram")
    assert parsed["text"] == "Hello moon"
    assert parsed["image_url"] == "https://scontent.cdninstagram.com/a.jpg"


def test_parse_threads_post_with_link_preview():
    page = _page({
        "code": "DXIhxghl_g9",
        "media_type": 19,
        "taken_at": 1776210000,
        "caption": {"text": "Read this https://www.nasa.gov/blog"},
        "user": {"username": "nasa", "full_name": "NASA"},
        "image_versions2": {"candidates": []},
        "text_post_app_info": {
            "link_preview_attachment": {
                "raw_url": "https://www.nasa.gov/blog",
                "url": "https://l.threads.com/?u=https%3A%2F%2Fwww.nasa.gov%2Fblog",
                "image_url": "https://external.fbcdn.net/preview.jpg",
            },
            "text_fragments": {"fragments": [
                {"plaintext": "Read this "},
                {"plaintext": "nasa.gov/blog", "link_fragment": {"url": "https://l.threads.com/?u=https%3A%2F%2Fwww.nasa.gov%2Fblog"}},
            ]},
        },
    }, '<meta property="og:image" content="https://scontent.fbcdn.net/card.jpg" />')
    parsed = parse_meta_page(page, "DXIhxghl_g9", "threads")
    assert parsed["text"] == "Read this https://www.nasa.gov/blog"
    assert parsed["links"][0] == "https://www.nasa.gov/blog"
    assert parsed["image_url"] == "https://external.fbcdn.net/preview.jpg"
    assert parsed["fallback_image_url"] == "https://scontent.fbcdn.net/card.jpg"
