import pytest

from app.services.x_fetcher import InvalidXUrlError, is_x_url, normalize_x_url, parse_x_page


def test_x_post_urls_are_recognized():
    assert is_x_url("https://x.com/NASA/status/1922416134386504126")
    assert is_x_url("https://twitter.com/NASA/status/1922416134386504126")
    assert is_x_url("mobile.twitter.com/NASA/status/1922416134386504126")
    assert is_x_url("https://x.com/i/status/20")
    assert is_x_url("https://t.co/0WGJfYizNM")
    assert is_x_url("https://fxtwitter.com/NASA/status/1922416134386504126")
    assert not is_x_url("https://www.facebook.com/page/posts/1")
    assert not is_x_url("https://x.com.evil.example/NASA/status/1")


def test_normalize_x_post_url():
    assert normalize_x_url("https://twitter.com/NASA/status/1922416134386504126?s=20") == \
        "https://x.com/NASA/status/1922416134386504126"
    assert normalize_x_url("x.com/NASA/status/1922416134386504126/photo/1") == \
        "https://x.com/NASA/status/1922416134386504126"
    assert normalize_x_url("https://x.com/i/web/status/20") == "https://x.com/i/status/20"
    assert normalize_x_url("https://t.co/0WGJfYizNM") == "https://t.co/0WGJfYizNM"
    with pytest.raises(InvalidXUrlError):
        normalize_x_url("https://x.com/NASA")
    with pytest.raises(InvalidXUrlError):
        normalize_x_url("https://example.com/NASA/status/20")


def test_parse_x_media_post():
    page = (
        '<html><head>'
        '<meta property="og:title" content="NASA (@NASA) on X"/>'
        '<meta property="og:description" content="fallback"/>'
        '<meta property="og:image" content="https://pbs.twimg.com/media/Gq3LH3yWIAAOd5q?format=webp&amp;name=large"/>'
        '</head><body><script>'
        '$R[6]={metadata:$R[8]={authorName:"NASA",headMetadata:$R[21]={author:$R[23]={screenName:"NASA"},'
        'bodyText:"Launch today: https://t.co/0WGJfYizNM https://t.co/SsCWGPChg2",'
        'canonicalUrl:"https://x.com/NASA/status/1922416134386504126",'
        'image:$R[25]={isContent:!0,preloadUrl:"https://pbs.twimg.com/media/Gq3LH3yWIAAOd5q?format=jpg&name=large",'
        'url:"https://pbs.twimg.com/media/Gq3LH3yWIAAOd5q?format=webp&name=large"},'
        'publishedTime:"2025-05-13T22:18:17.000Z"},status:"available"}}'
        '</script></body></html>'
    )
    parsed = parse_x_page(page, "1922416134386504126")
    assert parsed["found"]
    assert parsed["text"] == "Launch today: https://t.co/0WGJfYizNM https://t.co/SsCWGPChg2"
    assert parsed["author"] == "NASA"
    assert parsed["handle"] == "NASA"
    assert parsed["created"] == "2025-05-13T22:18:17.000Z"
    assert parsed["image_url"].startswith("https://pbs.twimg.com/media/Gq3LH3yWIAAOd5q")
    assert "format=jpg" in parsed["image_url"]
    assert not parsed["is_video"]


def test_parse_x_text_post_ignores_profile_image():
    page = (
        '<html><head>'
        '<meta property="og:title" content="jack (@jack) on X"/>'
        '<meta property="og:description" content="just setting up my twttr"/>'
        '<meta property="og:image" content="https://pbs.twimg.com/profile_images/1/avatar_400x400.jpg"/>'
        '</head><body><script>'
        'metadata:$R[8]={authorName:"jack",headMetadata:$R[21]={author:$R[22]={screenName:"jack"},'
        'bodyText:"just setting up my twttr",canonicalUrl:"https://x.com/jack/status/20",'
        'image:$R[24]={isContent:!1,url:"https://pbs.twimg.com/profile_images/1/avatar_400x400.jpg"},'
        'publishedTime:"2006-03-21T20:50:14.000Z"},status:"available"}'
        '</script></body></html>'
    )
    parsed = parse_x_page(page, "20")
    assert parsed["found"]
    assert parsed["text"] == "just setting up my twttr"
    assert parsed["image_url"] == ""


def test_parse_x_video_uses_thumbnail():
    page = (
        '<html><head><meta content="https://jf.x.com/images/media-preview/99" property="og:image"/></head><body>'
        '<script>metadata:$R[1]={authorName:"NASA",headMetadata:$R[2]={author:$R[3]={screenName:"NASA"},'
        'bodyText:"Splashdown confirmed.",canonicalUrl:"https://x.com/NASA/status/99",'
        'image:$R[4]={isContent:!0,preloadUrl:"https://pbs.twimg.com/ext_tw_video_thumb/98/pu/img/abc?format=webp&name=medium",'
        'url:"https://pbs.twimg.com/ext_tw_video_thumb/98/pu/img/abc?format=webp&name=large"},'
        'mediaPreviewImageUrl:"https://jf.x.com/images/media-preview/99"}}</script></body></html>'
    )
    parsed = parse_x_page(page, "99")
    assert parsed["is_video"]
    assert parsed["image_url"].startswith("https://pbs.twimg.com/ext_tw_video_thumb/98/pu/img/abc")
