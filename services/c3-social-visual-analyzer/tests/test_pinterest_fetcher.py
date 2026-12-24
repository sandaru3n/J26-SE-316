import json
from urllib.parse import quote

import pytest

from app.services.pinterest_fetcher import (
    InvalidPinterestUrlError,
    is_pinterest_url,
    normalize_pinterest_url,
    parse_pinterest_page,
)


def test_pinterest_pin_urls_are_recognized():
    assert is_pinterest_url("https://www.pinterest.com/pin/495114552780838818/")
    assert is_pinterest_url("https://pin.it/AbC123")
    assert is_pinterest_url("https://uk.pinterest.com/pin/123456789/")
    assert is_pinterest_url("https://www.pinterest.co.uk/pin/123456789/")
    assert not is_pinterest_url("https://www.facebook.com/page/posts/1")
    assert not is_pinterest_url("https://pinterest.com.evil.example/pin/123456789/")


def test_normalize_pinterest_pin_url():
    assert normalize_pinterest_url("https://www.pinterest.com/pin/495114552780838818/?invite_code=x") == \
        "https://www.pinterest.com/pin/495114552780838818/"
    assert normalize_pinterest_url("pinterest.com/pin/slow-cooker--495114552780838818") == \
        "https://www.pinterest.com/pin/495114552780838818/"
    assert normalize_pinterest_url("https://pin.it/AbC123") == "https://pin.it/AbC123"
    with pytest.raises(InvalidPinterestUrlError):
        normalize_pinterest_url("https://www.pinterest.com/someone/board/")
    with pytest.raises(InvalidPinterestUrlError):
        normalize_pinterest_url("https://example.com/pin/495114552780838818/")


def test_parse_relay_pin():
    pin = {
        "data": {"v3GetPinQueryv2": {"data": {
            "__typename": "Pin",
            "entityId": "495114552780838818",
            "id": "UGluOjQ5NTExNDU1Mjc4MDgzODgxOA==",
            "closeupUnifiedTitle": "Free gift",
            "closeupUnifiedDescription": "Claim now at https://example.com/claim",
            "link": "https://example.com/claim",
            "images_orig": {"url": "https://i.pinimg.com/originals/aa/bb/cc/aabbcc.jpg"},
            "pinner": {"fullName": "Ada"},
            "board": {"name": "Offers"},
            "isVideo": False,
        }}}
    }
    payload = quote(json.dumps(pin))
    page = (
        '<html><head><meta property="og:title" content="fallback"></head><body>'
        f'<script data-relay-completed-request="true" type="text/javascript">'
        f'window.__PWS_RELAY_REGISTER_COMPLETED_REQUEST__("{{}}", "{payload}");</script>'
        "</body></html>"
    )
    parsed = parse_pinterest_page(page, "495114552780838818")
    assert parsed["title"] == "Free gift"
    assert parsed["description"] == "Claim now at https://example.com/claim"
    assert parsed["link"] == "https://example.com/claim"
    assert parsed["image_url"] == "https://i.pinimg.com/originals/aa/bb/cc/aabbcc.jpg"
    assert parsed["author"] == "Ada"
    assert parsed["board"] == "Offers"


def test_parse_meta_fallback():
    page = """<html><head>
    <meta property="og:title" content="Pinned offer">
    <meta property="og:description" content="Send money now">
    <meta property="og:image" content="https://i.pinimg.com/736x/aa/bb/cc/aabbcc.jpg">
    <meta property="pinterestapp:source" content="https://shop.example/offer">
    <meta property="og:url" content="https://www.pinterest.com/pin/495114552780838818/">
    </head></html>"""
    parsed = parse_pinterest_page(page, "495114552780838818")
    assert parsed["title"] == "Pinned offer"
    assert parsed["description"] == "Send money now"
    assert parsed["link"] == "https://shop.example/offer"
    assert parsed["image_url"].endswith("aabbcc.jpg")
