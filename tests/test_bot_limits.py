"""Upload-size fitting, long speech jobs and polling diagnostics."""
import json
import sqlite3
import subprocess
from email.message import Message
from urllib.error import HTTPError, URLError

import pytest

import ytdlp_tool.telegram_bot as bot

URL = "https://youtube.com/shorts/abc"


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    monkeypatch.setattr(bot, "MAX_UPLOAD_BYTES", 100)
    db = sqlite3.connect(tmp_path / "jobs.sqlite")
    bot.setup(db)
    yield bot.JobContext(token="t", db=db, root=tmp_path, python="py", model_dir="m")
    db.close()


def run_video(ctx, monkeypatch, fit_size):
    """Run a video job whose best quality is 500 bytes; the fitted one has ``fit_size`` (None = no such format)."""
    commands, sent, uploaded = [], [], []

    def cli(cmd, timeout):
        commands.append(cmd)
        folder = bot.Path(cmd[cmd.index("--output-dir") + 1])
        size = fit_size if "--format-selector" in cmd else 500
        if size is None:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="Requested format is not available")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "clip.mp4").write_bytes(b"x" * size)
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"files": [str(folder / "clip.mp4")]}), stderr="")

    monkeypatch.setattr(bot, "_run_cli", cli)
    monkeypatch.setattr(bot, "send", lambda t, c, text, **kw: sent.append(text))
    monkeypatch.setattr(bot, "upload", lambda t, c, path: uploaded.append(path.stat().st_size))
    bot._handle_download(ctx, 1, 9, "video", URL)
    return commands, sent, uploaded


def test_oversized_video_is_sent_in_the_best_quality_that_fits(ctx, monkeypatch):
    commands, sent, uploaded = run_video(ctx, monkeypatch, fit_size=90)
    assert uploaded == [90] and len(commands) == 2
    assert commands[1][commands[1].index("--format-selector") + 1] == bot.FIT_UPLOAD_FORMAT
    assert "50 MB" in sent[0]  # the user is told that the quality was reduced


@pytest.mark.parametrize("fit_size", [None, 200])
def test_original_is_kept_when_nothing_fits(ctx, monkeypatch, fit_size):
    _, sent, uploaded = run_video(ctx, monkeypatch, fit_size)
    assert uploaded == [500]  # upload() then reports the limit and offers "Smaller video"
    assert not any("50 MB" in text for text in sent)


def test_small_video_is_downloaded_once(ctx, monkeypatch):
    monkeypatch.setattr(bot, "MAX_UPLOAD_BYTES", 1000)
    commands, _, uploaded = run_video(ctx, monkeypatch, fit_size=90)
    assert len(commands) == 1 and uploaded == [500]


@pytest.mark.parametrize("mode,expected", [("txt", bot.ASR_TIMEOUT), ("ig_srt", bot.ASR_TIMEOUT), ("audio", bot.CLI_TIMEOUT)])
def test_speech_jobs_get_more_time(ctx, monkeypatch, mode, expected):
    def cli(cmd, timeout):
        assert timeout == expected
        raise subprocess.TimeoutExpired(cmd, timeout)
    monkeypatch.setattr(bot, "_run_cli", cli)
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        bot._handle_download(ctx, 1, 9, mode, URL)
    assert "time limit" in bot.failure_notice(mode, caught.value)  # not blamed on YouTube


def test_poll_errors_name_their_cause_without_the_token():
    url = "https://api.telegram.org/bot123:SECRET/getUpdates"
    assert bot._error_kind(HTTPError(url, 409, "Conflict " + url, Message(), None)) == "HTTPError 409"
    assert bot._error_kind(URLError(ConnectionResetError(url))) == "URLError: ConnectionResetError"
    assert bot._error_kind(TimeoutError(url)) == "TimeoutError"
