"""Photo, video and mixed posts through yt-dlp's anonymous public metadata (no network)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

import ytdlp_tool.instagram as ig
from ytdlp_tool.media import MediaError

POST = "https://www.instagram.com/p/C5eafcGCyj-/"
CDN = "https://scontent-fco2-1.cdninstagram.com/"
JPEG = b"\xff\xd8\xff"


def photo(name, **extra):
    return {"formats": [], "thumbnails": [
        {"url": CDN + name + "-small.jpg", "width": 150, "height": 150},
        {"url": CDN + name + "-full.jpg", "width": 1080, "height": 1350},
        {"url": CDN + name + "-mid.jpg", "width": 640, "height": 800},
    ], **extra}


VIDEO = {"formats": [{"url": CDN + "v.mp4"}], "thumbnails": []}


@pytest.fixture
def web(monkeypatch):
    """Fake yt-dlp + CDN; ``web.info`` is the post, ``web.calls`` what was requested."""
    state = SimpleNamespace(info={}, calls=[], options=None, body=JPEG + b"data", status=200)

    def extract(url, options, *, download=False):
        if not download:
            assert options["ignore_no_formats_error"] is True
            return state.info
        state.options = options
        for index in map(int, options.get("playlist_items", "1").split(",")):
            Path(options["outtmpl"].replace("%(playlist_index)02d", f"{index:02d}")
                 .replace("%(ext)s", "mp4")).write_bytes(b"video")
        return state.info

    def get(url, **kwargs):
        assert kwargs["allow_redirects"] is False
        state.calls.append(url)
        return SimpleNamespace(status_code=state.status, content=state.body)

    monkeypatch.setattr(ig, "_extract", extract)
    monkeypatch.setattr(ig.requests, "get", get)
    for name in ("_load_instaloader_post", "_download_gallery_media", "download_video", "inspect_media"):
        monkeypatch.setattr(ig, name, lambda *a, name=name: (_ for _ in ()).throw(MediaError(name + " denied")))
    return state


def test_mixed_album_keeps_every_item_in_order(web, tmp_path):
    web.info = {"entries": [photo("a"), VIDEO, photo("c"), VIDEO]}
    paths = ig.download_instagram_media(POST, tmp_path)
    assert [p.name for p in paths] == ["01.jpg", "02.mp4", "03.jpg", "04.mp4"]
    assert web.options["playlist_items"] == "2,4"  # photos are not requested as videos
    assert web.calls == [CDN + "a-full.jpg", CDN + "c-full.jpg"]  # largest rendition


def test_single_photo_and_single_video(web, tmp_path):
    web.info = photo("only")
    assert [p.name for p in ig.download_instagram_media(POST, tmp_path / "p")] == ["01.jpg"]
    web.info = VIDEO
    assert [p.name for p in ig.download_instagram_media(POST, tmp_path / "v")] == ["01.mp4"]
    assert "playlist_items" not in web.options


def test_caption_of_a_photo_post(web, tmp_path):
    web.info = photo("x", description="Author text \u2728")
    assert ig.extract_post_caption(POST, tmp_path).path.read_text("utf-8") == "Author text \u2728\n"
    web.info = photo("x", description=None)
    with pytest.raises(MediaError, match="absent"):  # never replaced by a title or invented
        ig.extract_post_caption(POST, tmp_path)


@pytest.mark.parametrize("change", [
    {"body": b"<html>login</html>"}, {"status": 403}, {"body": JPEG + b"x" * (10 * 1024 * 1024)},
])
def test_bad_photo_responses_are_refused(web, tmp_path, change):
    vars(web).update(change)
    web.info = photo("a")
    with pytest.raises(MediaError, match="JPEG|HTTP 403"):
        ig.download_instagram_media(POST, tmp_path)


def test_untrusted_image_host_is_never_requested(web, tmp_path):
    web.info = {"formats": [], "thumbnails": [{"url": "https://evil.test/a.jpg", "width": 9, "height": 9}]}
    with pytest.raises(MediaError, match="untrusted"):
        ig.download_instagram_media(POST, tmp_path)
    assert web.calls == []
