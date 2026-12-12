import pytest
from yt_dlp.utils import DownloadError
from ytdlp_tool import downloader, media, transcript, telegram_bot
from ytdlp_tool.downloader import DownloadResult, SubtitleDownloadError

URL = "https://youtu.be/AbC123"

def test_uppercase_url_preserves_case_sensitive_video_id():
    assert telegram_bot.parse("Https://YOUTU.BE/AbC123?si=XyZ") == ("choose", URL + "?si=XyZ")
    assert telegram_bot.parse("/txt HTTPS://YOUTU.BE/AbC123") == ("txt", URL)
    assert telegram_bot.parse("HTTPS://youtube.com@evil.test/a") is None
    assert telegram_bot.parse("HTTP://YOUTU.BE/AbC123") is None

@pytest.mark.parametrize("module, operation", [
    (downloader, downloader.inspect_video), (media, media.inspect_media),
])
def test_transient_extraction_retries_once_then_succeeds(monkeypatch, module, operation):
    import time
    delays = []
    monkeypatch.setattr(time, "sleep", delays.append)
    calls = []
    class Fake:
        def __init__(self, options): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def extract_info(self, url, download=False):
            calls.append(url)
            if len(calls) == 1:
                raise DownloadError("HTTP Error 503: Service Unavailable")
            return {"id": "AbC123", "title": "demo"}
    monkeypatch.setattr(module, "YoutubeDL", Fake)
    assert operation(URL).video_id == "AbC123"
    assert calls == [URL, URL]
    assert len(delays) == 1 and delays[0] > 0

def test_persistent_rate_limit_is_bounded_and_no_asr(monkeypatch, tmp_path):
    import time
    delays = []
    monkeypatch.setattr(time, "sleep", delays.append)
    calls = []
    class Fake:
        def __init__(self, options): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def extract_info(self, url, download=False):
            calls.append(url)
            raise DownloadError("HTTP Error 429: Too Many Requests")
    monkeypatch.setattr(downloader, "YoutubeDL", Fake)
    monkeypatch.setattr(transcript, "transcribe_media", lambda *a, **k: pytest.fail("No ASR on access failure"))
    with pytest.raises(SubtitleDownloadError, match="429"):
        transcript.get_preferred_transcript(URL, tmp_path)
    assert len(calls) == 3
    assert len(delays) == 2 and delays[1] > delays[0] > 0

def test_private_video_is_not_retried(monkeypatch):
    import time
    monkeypatch.setattr(time, "sleep", lambda _: pytest.fail("No retries for private media"))
    class Fake:
        def __init__(self, options): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def extract_info(self, url, download=False):
            raise DownloadError("Private video. Sign in if you have access.")
    monkeypatch.setattr(downloader, "YoutubeDL", Fake)
    with pytest.raises(SubtitleDownloadError, match="Private"):
        downloader.inspect_video(URL)

def test_caption_retry_still_prefers_native_automatic(monkeypatch, tmp_path):
    import time
    monkeypatch.setattr(time, "sleep", lambda _: None)
    calls = []
    class Fake:
        def __init__(self, options): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def extract_info(self, url, download=False):
            calls.append(download)
            if len(calls) == 1:
                raise DownloadError("HTTP Error 503")
            info = {"id": "AbC123", "title": "demo", "language": "fa",
                    "automatic_captions": {"fa-orig": [{}]}}
            if download:
                path = tmp_path / "demo.vtt"
                path.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHello\n", encoding="utf-8")
                info["requested_subtitles"] = {"fa-orig": {"filepath": str(path)}}
            return info
    monkeypatch.setattr(downloader, "YoutubeDL", Fake)
    monkeypatch.setattr(transcript, "transcribe_media", lambda *a, **k: pytest.fail("Native captions first"))
    result = transcript.get_preferred_transcript(URL, tmp_path)
    assert result.source == "youtube_automatic"
    assert result.paths[0].read_text(encoding="utf-8").strip() == "Hello"
    assert calls == [False, False, True]

@pytest.mark.parametrize("mode", ["txt", "srt", "transcript"])
def test_authentication_notice_is_specific(mode):
    message = telegram_bot.failure_notice(mode, RuntimeError("Sign in to confirm you're not a bot. Use --cookies-from-browser"))
    assert "YouTube" in message and "authentication" in message.lower()
    assert "cookies-from-browser" not in message


def test_empty_manual_caption_tries_native_automatic_before_asr(monkeypatch, tmp_path):
    calls = []
    class Fake:
        def __init__(self, options): self.options = options
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def extract_info(self, url, download=False):
            info = {"id": "AbC123", "title": "demo", "language": "fa", "subtitles": {"fa": [{}]},
                    "automatic_captions": {"fa-orig": [{}]}}
            if download:
                lang = self.options["subtitleslangs"][0]
                calls.append(lang)
                path = tmp_path / (lang + ".vtt")
                path.write_text("WEBVTT\n" if lang == "fa" else "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHello\n", encoding="utf-8")
                info["requested_subtitles"] = {lang: {"filepath": str(path)}}
            return info
    monkeypatch.setattr(downloader, "YoutubeDL", Fake)
    monkeypatch.setattr(transcript, "transcribe_media", lambda *a, **k: pytest.fail("Try available original auto captions first"))
    result = transcript.get_preferred_transcript(URL, tmp_path)
    assert result.source == "youtube_automatic"
    assert calls == ["fa", "fa-orig"]


def test_temporary_challenge_only_retries_same_request_once(monkeypatch):
    import time
    delays, calls = [], []
    monkeypatch.setattr(time, "sleep", delays.append)
    class Fake:
        def __init__(self, options): calls.append(dict(options))
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def extract_info(self, url, download=False):
            raise DownloadError("Sign in to confirm you're not a bot")
    monkeypatch.setattr(downloader, "YoutubeDL", Fake)
    with pytest.raises(SubtitleDownloadError):
        downloader.inspect_video(URL)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert len(delays) == 1 and delays[0] >= 15
    assert not any("cookie" in key for key in calls[0])
