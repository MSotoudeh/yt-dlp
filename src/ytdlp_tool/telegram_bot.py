from __future__ import annotations
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import threading
import traceback
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit, urlunsplit

from .youtube_retry import classify_youtube_error
from urllib.error import HTTPError
from urllib.request import Request, urlopen

MODES = {"audio", "video", "subs", "transcribe", "transcript", "choose", "txt", "srt",
         "ig_choose", "ig_caption", "ig_txt", "ig_srt", "ig_story", "x_post", "li_post", "translate"}
ALIASES = {"igcaption": "ig_caption", "igtxt": "ig_txt",
           "igsrt": "ig_srt", "caption": "ig_caption",
           "tweet": "x_post", "x": "x_post", "xpost": "x_post",
           "linkedin": "li_post", "li": "li_post", "lipost": "li_post"}
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}
X_HOSTS = {"x.com", "www.x.com", "mobile.x.com", "twitter.com",
           "www.twitter.com", "mobile.twitter.com"}
LINKEDIN_HOSTS = {"linkedin.com", "www.linkedin.com", "it.linkedin.com",
                  "de.linkedin.com", "fr.linkedin.com", "uk.linkedin.com"}
LINKEDIN_SHORT_HOSTS = {"lnkd.in", "www.lnkd.in"}
HOSTS = YOUTUBE_HOSTS | INSTAGRAM_HOSTS | X_HOSTS | LINKEDIN_HOSTS | LINKEDIN_SHORT_HOSTS | {"vimeo.com", "www.vimeo.com"}

def parse(text):
    parts = text.strip().split(maxsplit=1)
    if len(parts) == 2 and parts[0].split("@")[0] == "/clip":
        clip = re.fullmatch(r"([0-9]{1,14})[ \t]+(.{1,200})", parts[1])
        if clip:
            return "subtitle_clip", json.dumps([int(clip.group(1)), clip.group(2)])
    if len(parts) == 2 and parts[0].split("@")[0] == "/cancel" and re.fullmatch(r"[0-9]{1,14}", parts[1]):
        return "cancel", parts[1]
    if parts and parts[0].split("@")[0] == "/status":
        return "status", ""
    if parts and parts[0].split("@")[0] in ("/help", "/start"):
        return "help", ""
    if len(parts) == 1 and parts[0].lower().startswith('https://'):
        try:
            host = urlsplit(parts[0]).hostname
        except ValueError:
            return None
        mode = ("/choose" if host in YOUTUBE_HOSTS
                else "/ig_caption" if host in INSTAGRAM_HOSTS
                else "/x_post" if host in X_HOSTS
                else "/li_post" if host in LINKEDIN_HOSTS | LINKEDIN_SHORT_HOSTS else "/audio")
        parts = [mode, parts[0]]
    if len(parts) != 2:
        return None
    mode = parts[0].split("@")[0].lstrip("/").lower()
    mode = ALIASES.get(mode, mode)
    try:
        u = urlsplit(parts[1])
        if mode in MODES and u.scheme == "https" and u.hostname in HOSTS and u.port in (None, 443) and not u.username and not u.password:
            parts[1] = urlunsplit((u.scheme, u.netloc.lower(), u.path, u.query, u.fragment))
            if mode in {"choose", "txt", "srt", "transcript", "subs", "translate"} and u.hostname not in YOUTUBE_HOSTS:
                return None
            if mode == "li_post":
                if u.hostname not in LINKEDIN_HOSTS | LINKEDIN_SHORT_HOSTS:
                    return None
                from .linkedin import validate_post_url
                try:
                    if u.hostname in LINKEDIN_SHORT_HOSTS:
                        if u.fragment or not re.fullmatch(r"/(?:p/)?[A-Za-z0-9_-]{1,100}/?", u.path):
                            return None
                    else:
                        validate_post_url(parts[1])
                except ValueError:
                    return None
            if mode == "x_post":
                if u.hostname not in X_HOSTS:
                    return None
                from .x_twitter import validate_status_url
                try:
                    validate_status_url(parts[1])
                except ValueError:
                    return None
            if u.hostname in INSTAGRAM_HOSTS:
                is_story = bool(re.fullmatch(
                    r"/stories/[A-Za-z0-9._]+/[0-9]+/?", u.path
                ))
                if is_story:
                    if mode in {"ig_choose", "ig_caption", "ig_story"}:
                        return "ig_story", parts[1]
                    return None
            if mode in {"ig_choose", "ig_caption", "ig_txt", "ig_srt", "ig_story"}:
                if u.hostname not in INSTAGRAM_HOSTS or mode == "ig_story":
                    return None
                from .instagram import validate_instagram_url
                try:
                    validate_instagram_url(parts[1])
                except ValueError:
                    return None
            return mode, parts[1]
    except ValueError:
        pass
    return None

def api(token, method, params, *, timeout=55):
    body = urlencode(params).encode()
    req = Request("https://api.telegram.org/bot" + token + "/" + method, data=body)
    with urlopen(req, timeout=timeout) as f:
        data = json.load(f)
    if not data.get("ok"):
        raise RuntimeError("Telegram API failed")
    return data["result"]

_delivery_job = ContextVar("delivery_job", default=None)


def record_delivery(method, result):
    job = _delivery_job.get()
    if job is None:
        return
    db, uid = job
    messages = result if isinstance(result, list) else [result]
    db.executemany(
        "INSERT OR IGNORE INTO deliveries(update_id,message_id,method) VALUES(?,?,?)",
        [(uid, msg["message_id"], method) for msg in messages if isinstance(msg, dict) and "message_id" in msg],
    )
    db.commit()


def send(token, chat, text, *, keyboard=None):
    params = {"chat_id": chat, "text": text[:4000]}
    if keyboard is not None:
        params["reply_markup"] = json.dumps(keyboard)
    result = api(token, "sendMessage", params)
    record_delivery("sendMessage", result)
    return result


COMMAND_KEYBOARD = {"keyboard": [[{"text": "/help"}, {"text": "/status"}]],
                    "resize_keyboard": True, "is_persistent": True}


FORMAT_LABELS = {
    "txt": "Transcript (TXT)", "srt": "Timed subtitles (SRT)",
    "audio": "Audio file", "video": "Video file", "translate": "Persian subtitles",
    "ig_caption": "Post media and caption", "ig_txt": "Speech (TXT)", "ig_srt": "Speech (SRT)",
}
YOUTUBE_OPTIONS = (("txt", "srt"), ("audio", "video"), ("translate",))
INSTAGRAM_OPTIONS = (("ig_txt", "ig_srt"),)
SPEECH_OPTIONS_OPENED = "Choose a speech format."
FORMAT_OPTIONS = {"youtube": YOUTUBE_OPTIONS, "instagram": INSTAGRAM_OPTIONS}


def format_keyboard(request_id, platform="youtube"):
    return {"inline_keyboard": [
        [{"text": FORMAT_LABELS[mode], "callback_data": f"fmt:{mode}:{request_id}"} for mode in row]
        for row in FORMAT_OPTIONS[platform]
    ]}

def send_caption_text(token, chat, caption, *, keyboard=None):
    """Send full original Unicode caption without Telegram's 4096 UTF-16 limit truncation."""
    if not caption:
        raise ValueError("Cannot send an empty caption")
    # 1800 code points are < 4096 UTF-16 units, even if every char is astral.
    for pos in range(0, len(caption), 1800):
        chunk_keyboard = keyboard if pos + 1800 >= len(caption) else None
        if chunk_keyboard is None:
            send(token, chat, caption[pos:pos + 1800])
        else:
            send(token, chat, caption[pos:pos + 1800], keyboard=chunk_keyboard)


def upload(token, chat, path):
    if path.stat().st_size > 49 * 1024 * 1024:
        send(token, chat, f"File: {path.name}\nFile size: {path.stat().st_size / 1_000_000:.2f} MB\nMaximum Telegram upload size: 50 MB.\nThis file exceeds the bot upload limit and cannot be sent.")
        raise ValueError("Output exceeds the bot upload limit")
    boundary = "ytdlp_" + uuid.uuid4().hex
    prefix = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat}\r\n"
              f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{path.name}\"\r\n"
              "Content-Type: application/octet-stream\r\n\r\n").encode()
    suffix = ("\r\n--" + boundary + "--\r\n").encode()
    body = prefix + path.read_bytes() + suffix
    req = Request("https://api.telegram.org/bot" + token + "/sendDocument", data=body,
                  headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    with urlopen(req, timeout=120) as f:
        result = json.load(f)
    if not result.get("ok"):
        raise RuntimeError("Telegram sendDocument failed")
    record_delivery("sendDocument", result["result"])


def send_instagram_media(token, chat, paths):
    """Send original media as native Telegram photo/video or album, never as document."""
    paths = tuple(Path(p) for p in paths)
    if not paths:
        raise ValueError("No Instagram media to send")

    types = {".jpg": "photo", ".jpeg": "photo", ".png": "photo",
             ".mp4": "video", ".gif": "animation"}
    for start in range(0, len(paths), 10):
        batch = paths[start:start + 10]
        items = []
        for path in batch:
            kind = types.get(path.suffix.lower())
            if not kind:
                raise ValueError(f"Unsupported Telegram photo/video format: {path.suffix}")
            if not path.is_file():
                raise FileNotFoundError(path)
            limit = 10 * 1024 * 1024 if kind == "photo" else 49 * 1024 * 1024
            if path.stat().st_size > limit:
                raise ValueError(f"Instagram {kind} exceeds Telegram upload limit: {path.name}")
            items.append((kind, path))
        boundary = "ig_" + uuid.uuid4().hex
        chunks = []

        def field(name, value, boundary=boundary):
            return (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")

        chunks.append(field("chat_id", chat))
        if len(items) == 1:
            kind, _ = items[0]
            method = {"photo": "sendPhoto", "video": "sendVideo", "animation": "sendAnimation"}[kind]
        else:
            if any(kind == "animation" for kind, _ in items):
                raise ValueError("Telegram media groups cannot include GIF animations")
            method = "sendMediaGroup"
            media = [
                {"type": kind, "media": f"attach://media{i}"}
                for i, (kind, _) in enumerate(items)
            ]
            chunks.append(field("media", json.dumps(media, separators=(",", ":"))))
        for i, (kind, path) in enumerate(items):
            field_name = f"media{i}" if len(items) > 1 else kind
            media_type = ("image/gif" if kind == "animation" else
                          "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else
                          "image/png" if kind == "photo" else "video/mp4")
            # Avoid non-ASCII header filename encoding, which fails for Instagram
            # captions/titles with Unicode punctuation on Windows.
            filename = f"instagram-{i}{path.suffix.lower()}"
            chunks.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
                f"Content-Type: {media_type}\r\n\r\n".encode("ascii")
            )
            chunks.append(path.read_bytes())
            chunks.append(b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode("ascii"))
        req = Request(
            f"https://api.telegram.org/bot{token}/{method}",
            data=b"".join(chunks),
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
        )
        with urlopen(req, timeout=180) as response:
            data = json.load(response)
        if not data.get("ok"):
            raise RuntimeError(f"Telegram {method} failed")
        record_delivery(method, data["result"])


def send_native_media(token, chat, paths):
    """Send native photos/videos in order; animated GIFs individually (Telegram limitation)."""
    batch = []
    for path in paths:
        path = Path(path)
        if path.suffix.lower() == ".gif":
            if batch:
                send_instagram_media(token, chat, batch)
                batch.clear()
            send_instagram_media(token, chat, [path])
        else:
            batch.append(path)
    if batch:
        send_instagram_media(token, chat, batch)


def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS deliveries (update_id INTEGER NOT NULL, message_id INTEGER NOT NULL, method TEXT NOT NULL, PRIMARY KEY(update_id,message_id))")
    db.execute("CREATE TABLE IF NOT EXISTS jobs (update_id INTEGER PRIMARY KEY, chat INTEGER NOT NULL, mode TEXT NOT NULL, url TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending', error TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS format_choices (request_id INTEGER PRIMARY KEY, chat INTEGER NOT NULL, requester INTEGER NOT NULL, url TEXT NOT NULL, selected TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS file_deliveries (original_id INTEGER NOT NULL, "
               "artifact TEXT NOT NULL, PRIMARY KEY(original_id,artifact))")
    db.execute("CREATE TABLE IF NOT EXISTS delivery_roots (update_id INTEGER PRIMARY KEY, original_id INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS job_progress (update_id INTEGER PRIMARY KEY, stage TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS job_actions (original_id INTEGER, action TEXT, update_id INTEGER, PRIMARY KEY(original_id,action))")
    db.commit()

def ingest_callback(db, item):
    """Queue exactly one format selection for the original requesting user."""
    callback = item.get("callback_query") or {}
    uid = item["update_id"]
    chat = (callback.get("message") or {}).get("chat") or {}
    chat_id = chat.get("id")
    sender = (callback.get("from") or {}).get("id")
    action = re.fullmatch(r"job:(retry|small):([0-9]+)", callback.get("data") or "")
    if action and chat_id is not None:
        kind, original_id = action.group(1), int(action.group(2))
        job = db.execute("SELECT mode,url FROM jobs WHERE update_id=? AND chat=? AND state='failed'",
                         (original_id, chat_id)).fetchone()
        message = "This action is unavailable."
        queued = False
        if job and ((kind == "retry" and job[0] in DOWNLOAD_MODES) or (kind == "small" and job[0] == "video")):
            saved = db.execute("INSERT OR IGNORE INTO job_actions VALUES(?,?,?)", (original_id, kind, uid))
            if saved.rowcount:
                db.execute("INSERT INTO jobs(update_id,chat,mode,url) VALUES(?,?,?,?)",
                           (uid, chat_id, job[0] if kind == "retry" else "video_small", job[1]))
                queued = True
                message = f"Download queued as #{uid}."
        if not queued:
            db.execute("INSERT OR IGNORE INTO jobs(update_id,chat,mode,url,state) VALUES(?,?,'ignored','','done')",
                       (uid, chat_id))
        db.commit()
        return message
    match = re.fullmatch(r"fmt:([a-z_]+):([0-9]+)", callback.get("data") or "")
    message = "Invalid or expired format selection."
    selected = None
    if match and chat_id is not None and sender is not None:
        fmt, original_id = match.group(1), int(match.group(2))
        choice = db.execute(
            "SELECT chat,requester,url,selected FROM format_choices WHERE request_id=?",
            (original_id,),
        ).fetchone()
        choice_host = urlsplit(choice[2]).hostname if choice else None
        matching_platform = (
            (choice_host in YOUTUBE_HOSTS and any(fmt in row for row in YOUTUBE_OPTIONS))
            or (choice_host in INSTAGRAM_HOSTS
                and (fmt in {"ig_options", "ig_caption"} or any(fmt in row for row in INSTAGRAM_OPTIONS)))
        )
        if choice and choice[0] == chat_id and choice[1] == sender and matching_platform:
            if choice[3]:
                message = "A format has already been selected for this link."
            elif fmt == "ig_options":
                message = SPEECH_OPTIONS_OPENED
            else:
                change = db.execute(
                    "UPDATE format_choices SET selected=? WHERE request_id=? AND selected IS NULL",
                    (fmt, original_id),
                )
                if change.rowcount == 1:
                    db.execute(
                        "INSERT OR IGNORE INTO jobs(update_id,chat,mode,url) VALUES (?,?,?,?)",
                        (uid, chat_id, fmt, choice[2]),
                    )
                    selected = fmt
                    message = f"{FORMAT_LABELS[fmt]} queued as #{uid}."
                else:
                    message = "A format has already been selected for this link."
    if not selected:
        db.execute(
            "INSERT OR IGNORE INTO jobs(update_id,chat,mode,url,state) VALUES (?,?,?,?,?)",
            (uid, chat_id or 0, "ignored", "", "done"),
        )
    db.commit()
    return message


def ingest(db, item):
    if item.get("callback_query"):
        return ingest_callback(db, item)
    uid = item["update_id"]
    msg = item.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    if chat is None:
        return
    raw = msg.get("text") or msg.get("caption") or ""
    parsed = parse(raw)
    if parsed is None:
        candidate = re.search(r'https://(?:(?:www|mobile|[a-z]{2,3})\.)?(?:youtu\.be|youtube\.com|vimeo\.com|instagram\.com|x\.com|twitter\.com|linkedin\.com|lnkd\.in)/[^\s<>]+', raw, re.I)
        if candidate:
            parsed = parse(candidate.group(0))
    if parsed is None:
        attachment = msg.get("document") or msg.get("voice") or msg.get("audio") or msg.get("video") or {}
        suffix = Path(attachment.get("file_name", "")).suffix.lower()
        mime = attachment.get("mime_type", "")
        if suffix in {".srt", ".vtt"}:
            reply = msg.get("reply_to_message") or {}
            video = reply.get("video") or reply.get("document") or {}
            if video.get("file_id") and (reply.get("video") or video.get("mime_type", "").startswith("video/")):
                parsed = ("render_files", json.dumps([video["file_id"], attachment["file_id"], suffix]))
            else:
                parsed = ("translate_file", json.dumps([attachment["file_id"], suffix]))
        elif mime.startswith(("audio/", "video/")) or any(msg.get(kind) for kind in ("voice", "audio", "video")):
            parsed = ("transcribe_file", json.dumps([attachment["file_id"], ".media"]))
    parsed = parsed or ("invalid", "")
    db.execute("INSERT OR IGNORE INTO jobs(update_id,chat,mode,url) VALUES (?,?,?,?)", (uid, chat, *parsed))
    if parsed[0] in {"choose", "ig_choose", "ig_caption"}:
        requester = (msg.get("from") or {}).get("id")
        if requester is None and (msg.get("chat") or {}).get("type") == "private":
            requester = chat
        if requester is not None:
            db.execute(
                "INSERT OR IGNORE INTO format_choices(request_id,chat,requester,url) VALUES (?,?,?,?)",
                (uid, chat, requester, parsed[1]),
            )
    db.commit()


# --------------------------------------------------------------------------- #
# Job processing
# --------------------------------------------------------------------------- #

NATIVE_MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".mp4", ".gif"}
X_MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".mp4"}
INSTAGRAM_MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".mp4", ".mov", ".webm"}

HELP_TEXT = (
    "YouTube: send a link to choose text, subtitles, audio or video.\n"
    "Instagram: send a public post or Reel for its media and caption. Video results offer optional speech subtitles.\n"
    "X and LinkedIn: send a public post for its media and written text.\n"
    "Send a subtitle file or use /translate URL for Persian. Reply to a video with an SRT or VTT to attach subtitles.\n"
    "Send audio or video for transcription. Use /clip JOB_ID phrase to cut a video by subtitle text.\n"
    "Use /cancel JOB_ID to cancel a queued request.\n"
    "Use /status to see your recent requests."
)
INVALID_TEXT = (
    "Unsupported link. Send an Instagram post/Reel, X/Twitter status, LinkedIn public post or YouTube link."
)
STORY_TEXT = (
    "Instagram Story: there is generally no separate written post caption to retrieve from public "
    "metadata. Text displayed on a Story is embedded in its image/video, requiring OCR; Stories commonly "
    "require login. No audio, video or OCR was processed."
)


_LOG_FILE = None


def _log(message):
    """Timestamped log line to stderr (and --log-file). Never pass tokens or message bodies to it."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
    print(line, file=sys.stderr, flush=True)
    if _LOG_FILE is not None:
        try:
            with open(_LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError:
            pass  # logging must never take the bot down


@dataclass
class JobContext:
    """Everything a job handler needs; keeps handlers free of module-level state."""
    token: str
    db: sqlite3.Connection
    root: Path
    python: str
    model_dir: str


MAX_UPLOAD_BYTES = 49 * 1024 * 1024  # same limit as upload()
# Best quality whose published stream sizes fit one Telegram upload.
FIT_UPLOAD_FORMAT = ("bv*[filesize<40M]+ba[filesize<8M]/b[filesize<48M]/"
                     "bv*[filesize_approx<40M]+ba[filesize_approx<8M]/b[filesize_approx<48M]")
CLI_TIMEOUT = 3600
ASR_TIMEOUT = 3 * 3600  # large-v3 on the CPU needs more than an hour for a 50-minute recording


def _run_cli(cmd, timeout):
    """Run one ytdlp_tool sub-command with UTF-8 output captured."""
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout,
        encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def _job_folder(ctx, uid):
    folder = ctx.root / "downloads" / str(uid)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _media_files(folder, extensions):
    return sorted(
        (p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in extensions),
        key=str,
    )


def _warnings(proc):
    return json.loads(proc.stdout)["warnings"]


def _handle_li_post(ctx, uid, chat, url):
    folder = _job_folder(ctx, uid)
    proc = _run_cli([ctx.python, "-m", "ytdlp_tool", "li-post", "--json", url, "--output-dir", str(folder)], 240)
    if proc.returncode:
        raise RuntimeError("LinkedIn post unavailable: " + (proc.stderr or "retrieval failed")[-240:])
    text_files = list(folder.glob("linkedin-*.txt"))
    if len(text_files) != 1:
        raise RuntimeError("LinkedIn post text result missing")
    failure = None
    media_paths = _media_files(folder, NATIVE_MEDIA_EXTS)
    if media_paths:
        try:
            send_native_media(ctx.token, chat, media_paths)
        except Exception as exc:
            failure = "LinkedIn media delivery failed: " + str(exc)[-210:]
            send(ctx.token, chat, "LinkedIn media could not be delivered: " + str(exc)[-180:])
    warnings = _warnings(proc)
    if warnings:
        send(ctx.token, chat, "Some LinkedIn media unavailable or hidden: " + "; ".join(warnings)[-450:])
    authored = text_files[0].read_text(encoding="utf-8").strip()
    if authored:
        send_caption_text(ctx.token, chat, authored)
    elif media_paths:
        send(ctx.token, chat, "This LinkedIn post has no accessible written text.")
    else:
        raise RuntimeError("LinkedIn post contains neither accessible text nor media")
    return failure


def _handle_x_post(ctx, uid, chat, url):
    folder = _job_folder(ctx, uid)
    proc = _run_cli([ctx.python, "-m", "ytdlp_tool", "x-post", "--json", url, "--output-dir", str(folder)], 180)
    if proc.returncode:
        raise RuntimeError("X post unavailable: " + (proc.stderr or "retrieval failed")[-250:])
    text_files = list(folder.glob("tweet-*.txt"))
    if len(text_files) != 1:
        raise RuntimeError("X post text result missing")
    media_paths = _media_files(folder, X_MEDIA_EXTS)
    failure = None
    if media_paths:
        try:
            send_native_media(ctx.token, chat, media_paths)
        except Exception as exc:
            failure = f"X media delivery failed ({type(exc).__name__})"
            send(ctx.token, chat, "X media could not be delivered.")
    warnings = _warnings(proc)
    if warnings:
        send(ctx.token, chat, "X post notice: " + "; ".join(warnings)[-300:])
    written = text_files[0].read_text(encoding="utf-8").strip()
    if written:
        send_caption_text(ctx.token, chat, written)
    elif media_paths:
        send(ctx.token, chat, "This X post has no authored text.")
    else:
        raise RuntimeError("X post contains neither accessible text nor media")
    return failure


def _handle_ig_caption(ctx, uid, chat, url):
    """Deliver the selected Instagram media and caption as separate messages.

    The intermediate TXT stays on Ops; it is never uploaded.
    """
    folder = _job_folder(ctx, uid)
    base = [ctx.python, "-m", "ytdlp_tool"]
    caption_proc = _run_cli(base + ["ig-caption", url, "--output-dir", str(folder)], 180)
    caption_paths = list(folder.glob("instagram-*-caption.txt"))
    written = (
        caption_paths[0].read_text(encoding="utf-8").strip()
        if caption_proc.returncode == 0 and len(caption_paths) == 1
        else ""
    )
    media_proc = _run_cli(base + ["ig-media", url, "--output-dir", str(folder)], 180)
    media_paths = _media_files(folder, INSTAGRAM_MEDIA_EXTS)
    media_error = None
    try:
        if media_proc.returncode:
            raise RuntimeError((media_proc.stderr or "media not accessible")[-220:])
        send_instagram_media(ctx.token, chat, media_paths)
    except Exception as media_exc:
        media_error = str(media_exc).replace(ctx.token, "[redacted]")[-230:]
        send(ctx.token, chat, "Instagram media unavailable: " + media_error)
    video_available = any(path.suffix.lower() in {".mp4", ".mov", ".webm"} for path in media_paths)
    reel = urlsplit(url).path.split("/")[1] in {"reel", "reels", "tv"}
    speech_button = None
    if (video_available or reel) and ctx.db.execute(
        "SELECT 1 FROM format_choices WHERE request_id=? AND chat=? AND selected IS NULL", (uid, chat)
    ).fetchone():
        speech_button = {"inline_keyboard": [[
            {"text": "↩ گزینه‌های گفتار", "callback_data": f"fmt:ig_options:{uid}"}
        ]]}
    if written:
        if speech_button is None:
            send_caption_text(ctx.token, chat, written)
        else:
            send_caption_text(ctx.token, chat, written, keyboard=speech_button)
        return media_error
    detail = (caption_proc.stderr or "no written caption available")[-220:]
    send(ctx.token, chat, "Instagram written caption unavailable: " + detail, keyboard=speech_button)
    if media_error is not None:
        return ("Instagram media and written caption unavailable: " + media_error + "; caption: " + detail)[:300]
    return None


def _handle_choose(ctx, uid, chat, mode):
    choice = ctx.db.execute(
        "SELECT requester FROM format_choices WHERE request_id=? AND chat=?", (uid, chat),
    ).fetchone()
    if not choice:
        send(ctx.token, chat, "Send the link from your Telegram account to open the menu.")
        return None
    if mode == "ig_choose":
        send(ctx.token, chat, "What would you like from this Instagram post?",
             keyboard=format_keyboard(uid, "instagram"))
    else:
        send(ctx.token, chat, "What would you like from this YouTube video?", keyboard=format_keyboard(uid))
    return None


DOWNLOAD_MODES = {"audio", "video", "video_small", "subs", "transcribe", "transcript", "txt", "srt",
                  "ig_txt", "ig_srt", "translate", "translate_file", "transcribe_file", "render_files", "subtitle_clip"}


def telegram_input(ctx, folder, spec):
    file_id, suffix = json.loads(spec)
    result = api(ctx.token, "getFile", {"file_id": file_id})
    limit = 20 * 1024 * 1024
    if result.get("file_size", 0) > limit:
        raise ValueError("Telegram file exceeds the download limit")
    remote = quote(result["file_path"], safe="/")
    path = folder / ("input" + suffix)
    with urlopen(f"https://api.telegram.org/file/bot{ctx.token}/{remote}", timeout=25) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Telegram file exceeds the download limit")
    path.write_bytes(payload)
    return path


def set_stage(ctx, uid, stage):
    ctx.db.execute("INSERT OR REPLACE INTO job_progress VALUES(?, ?)", (uid, stage))
    ctx.db.commit()


def _handle_download(ctx, uid, chat, mode, url):
    """audio / video / subs / transcribe / transcript / txt / srt / ig_txt / ig_srt."""
    folder = _job_folder(ctx, uid)
    stage = {
        "subtitle_clip": "cutting clip", "render_files": "attaching subtitles",
        "translate": "fetching and translating subtitles", "translate_file": "translating subtitles",
        "transcribe_file": "transcribing media", "transcribe": "transcribing media",
        "ig_txt": "transcribing speech", "ig_srt": "transcribing speech",
    }
    set_stage(ctx, uid, stage.get(mode, "retrieving media or captions"))
    previous = ctx.db.execute(
        "SELECT original_id FROM job_actions WHERE update_id=? AND action='retry'", (uid,)
    ).fetchone()
    if previous:
        previous_root = ctx.db.execute(
            "SELECT original_id FROM delivery_roots WHERE update_id=?", (previous[0],),
        ).fetchone()
        original_id = previous_root[0] if previous_root else previous[0]
        prior_folder = _job_folder(ctx, original_id)
        manifest = prior_folder / "delivery.json"
        if manifest.is_file():
            names = [prior_folder / name for name in json.loads(manifest.read_text(encoding="utf-8"))]
            if names and all(path.resolve().is_relative_to(prior_folder.resolve()) and path.is_file()
                             and path.stat().st_size for path in names):
                deliver_download(ctx, uid, chat, folder, names, original_id=original_id)
                return None
    command_mode = {
        "txt": "transcript", "srt": "transcript",
        "ig_txt": "ig-speech", "ig_srt": "ig-speech",
        "video_small": "video", "transcribe_file": "transcribe",
    }.get(mode, mode)
    if mode == "subtitle_clip":
        source_id, query = json.loads(url)
        source_job = ctx.db.execute(
            "SELECT url FROM jobs WHERE update_id=? AND chat=? AND state='done' AND mode IN ('srt','translate','transcript','subs')",
            (source_id, chat),
        ).fetchone()
        if not source_job or urlsplit(source_job[0]).hostname not in YOUTUBE_HOSTS:
            raise ValueError("Choose a completed YouTube subtitle job in this chat")
        source_folder = (ctx.root / "downloads" / str(source_id)).resolve()
        manifest = source_folder / "delivery.json"
        files = ([source_folder / name for name in json.loads(manifest.read_text(encoding="utf-8"))]
                 if manifest.is_file() else sorted(source_folder.rglob("*.srt")))
        subtitle = next((path for path in files if path.suffix.lower() == ".srt" and path.is_file()
                         and path.resolve().is_relative_to(source_folder)), None)
        if subtitle is None:
            raise ValueError("This job has no timed SRT output")
        cmd = [ctx.python, "-m", "ytdlp_tool", "subtitle", "clip", source_job[0],
               str(subtitle), query, "--output-dir", str(folder)]
        proc = _run_cli(cmd, 3600)
        if proc.returncode:
            raise RuntimeError((proc.stderr or "Could not cut a clip")[-300:])
        deliver_download(ctx, uid, chat, folder, [Path(path) for path in json.loads(proc.stdout)["files"]])
        return None
    if mode == "render_files":
        video_id, subtitle_id, suffix = json.loads(url)
        video = telegram_input(ctx, folder, json.dumps([video_id, ".video"]))
        subtitle_file = telegram_input(ctx, folder, json.dumps([subtitle_id, suffix]))
        cmd = [ctx.python, "-m", "ytdlp_tool", "subtitle", "render",
               str(video), str(subtitle_file), "--output-dir", str(folder)]
        proc = _run_cli(cmd, 3600)
        if proc.returncode:
            raise RuntimeError((proc.stderr or "Render failed")[-300:])
        deliver_download(ctx, uid, chat, folder, [Path(path) for path in json.loads(proc.stdout)["files"]])
        return None
    source = str(telegram_input(ctx, folder, url)) if mode in {"translate_file", "transcribe_file"} else url
    if mode in {"translate", "translate_file"}:
        cmd = [ctx.python, "-m", "ytdlp_tool", "subtitle", "translate", source, "--output-dir", str(folder)]
        proc = _run_cli(cmd, 3600)
        if proc.returncode:
            raise RuntimeError((proc.stderr or "Translation failed")[-300:])
        names = [Path(path) for path in json.loads(proc.stdout)["files"]]
        deliver_download(ctx, uid, chat, folder, names)
        return None
    cmd = [ctx.python, "-m", "ytdlp_tool", command_mode, source, "--output-dir", str(folder)]
    if mode == "video_small":
        cmd += ["--format-selector", "b[height<=360][ext=mp4]/b[height<=360]"]
    if command_mode in ("transcribe", "transcript", "ig-speech"):
        cmd += ["--model", "large-v3", "--model-dir", ctx.model_dir]
    if mode in ("txt", "srt", "ig_txt", "ig_srt"):
        cmd += ["--format", "srt" if mode.endswith("srt") else "txt"]
    cmd.append("--json")
    proc = _run_cli(cmd, ASR_TIMEOUT if "--model" in cmd else CLI_TIMEOUT)
    if proc.returncode:
        raise RuntimeError((proc.stderr or "processing failed").strip()[:2000])
    result = json.loads(proc.stdout)
    names = [Path(p) for p in result["files"]]
    if command_mode in ("transcribe", "transcript", "ig-speech"):
        names = [p for p in names if p.suffix in (".srt", ".txt")]
    if mode in ("txt", "srt", "ig_txt", "ig_srt"):
        selected_ext = "srt" if mode.endswith("srt") else "txt"
        names = [p for p in names if p.suffix == "." + selected_ext]
    if not names:
        raise RuntimeError("No output files produced")
    if mode == "video":
        names = _fit_upload(ctx, chat, folder, url, names)
    deliver_download(ctx, uid, chat, folder, names)
    source = result.get("source")
    send(ctx.token, chat, f"Delivered #{uid}." + (f" Source: {source}." if source else ""))
    return None


def _fit_upload(ctx, chat, folder, url, names):
    """Replace a video over the upload limit by the best quality that fits; else keep the original."""
    size = max(path.stat().st_size for path in names)
    if size <= MAX_UPLOAD_BYTES:
        return names
    try:
        proc = _run_cli([ctx.python, "-m", "ytdlp_tool", "video", url, "--output-dir", str(folder / "fit"),
                         "--format-selector", FIT_UPLOAD_FORMAT, "--json"], CLI_TIMEOUT)
    except subprocess.TimeoutExpired:
        return names
    smaller = [Path(p) for p in json.loads(proc.stdout)["files"]] if proc.returncode == 0 else []
    if not smaller or any(path.stat().st_size > MAX_UPLOAD_BYTES for path in smaller):
        return names
    send(ctx.token, chat, f"The best quality is {size / 1_000_000:.0f} MB, above Telegram's 50 MB limit for bots. "
                          "Sending the best version that fits.")
    return smaller


def deliver_download(ctx, uid, chat, folder, names, *, original_id=None):
    if not names:
        raise ValueError("No output files to deliver")
    set_stage(ctx, uid, "sending files")
    root_id = uid if original_id is None else original_id
    artifact_root = folder if original_id is None else _job_folder(ctx, root_id)
    artifacts = [str(path.resolve().relative_to(artifact_root.resolve())) for path in names]
    if original_id is None:
        temporary = folder / "delivery.tmp"
        temporary.write_text(json.dumps(artifacts), encoding="utf-8")
        temporary.replace(folder / "delivery.json")
    ctx.db.execute("INSERT OR REPLACE INTO delivery_roots VALUES(?, ?)", (uid, root_id))
    ctx.db.commit()
    confirmed = {row[0] for row in ctx.db.execute(
        "SELECT artifact FROM file_deliveries WHERE original_id=?", (root_id,),
    )}
    for path, artifact in zip(names, artifacts, strict=True):
        if artifact not in confirmed:
            upload(ctx.token, chat, path)
            ctx.db.execute("INSERT OR IGNORE INTO file_deliveries VALUES(?, ?)", (root_id, artifact))
            ctx.db.commit()


def dispatch_job(ctx, uid, chat, mode, url):
    """Run one job. Returns a failure description for a partially failed job, else None."""
    if mode == "cancel":
        changed = ctx.db.execute(
            "UPDATE jobs SET state='cancelled' WHERE update_id=? AND chat=? AND state='pending'",
            (int(url), chat),
        )
        ctx.db.commit()
        send(ctx.token, chat, f"Cancelled #{url}." if changed.rowcount else "That request is not queued.")
    elif mode == "status":
        rows = ctx.db.execute(
            "SELECT jobs.update_id,mode,state,stage FROM jobs LEFT JOIN job_progress USING(update_id) WHERE chat=? AND mode NOT IN "
            "('status','help','invalid','ignored','choose','ig_choose','ig_story','cancel') "
            "ORDER BY update_id DESC LIMIT 5", (chat,),
        ).fetchall()
        send(ctx.token, chat, "\n".join(
            f"#{job_id} · {FORMAT_LABELS.get(kind, kind.replace('_', ' ').capitalize())} · "
            f"{'queued' if state == 'pending' else (stage or state) if state == 'running' else state}"
            for job_id, kind, state, stage in rows
        ) or "No downloads yet. Send a link to get started.")
    elif mode == "help":
        send(ctx.token, chat, HELP_TEXT, keyboard=COMMAND_KEYBOARD)
    elif mode == "invalid":
        send(ctx.token, chat, INVALID_TEXT)
    elif mode == "ig_story":
        send(ctx.token, chat, STORY_TEXT)
    elif mode == "li_post":
        return _handle_li_post(ctx, uid, chat, url)
    elif mode == "x_post":
        return _handle_x_post(ctx, uid, chat, url)
    elif mode == "ig_caption":
        return _handle_ig_caption(ctx, uid, chat, url)
    elif mode in {"choose", "ig_choose"}:
        return _handle_choose(ctx, uid, chat, mode)
    else:
        return _handle_download(ctx, uid, chat, mode, url)
    return None


def failure_notice(mode, exc):
    """User-facing text for a failed job. Deliberately generic: details stay in the job row and log."""
    if isinstance(exc, subprocess.TimeoutExpired):
        return "Processing took longer than the time limit and was stopped. Try a shorter video."
    detail = str(exc).lower()
    if mode in {"transcript", "txt", "srt", "subs", "translate"}:
        kind = classify_youtube_error(exc)
        if kind in {"challenge", "authentication"}:
            return "YouTube requested authentication. The bot uses public access only; no personal account cookies are used."
        if kind == "unavailable":
            return "This YouTube video is unavailable or access-restricted."
        if kind in {"denied", "rate_limit"}:
            return "YouTube retrieval was blocked or rate-limited. Please try again later."
        if kind == "network":
            return "YouTube retrieval timed out or encountered a temporary network/server error. Please try again later."
    elif mode in {"ig_caption", "ig_txt", "ig_srt"}:
        if any(term in detail for term in ("403", "429", "login", "private", "rate-limit", "forbidden")):
            return ("Instagram access denied or rate-limited. This bot supports only accessible public "
                    "posts, without bypassing login.")
        if "caption is absent" in detail:
            return "This Instagram post has no accessible written caption."
        if "no speech detected" in detail:
            return "No recognizable spoken audio in this Instagram video."
        if "timed out" in detail:
            return "Instagram retrieval or speech recognition timed out."
    if mode == "li_post" and any(f"linkedin group post returned http {code}" in detail for code in (401, 403, 404)):
        return "This LinkedIn group post could not be retrieved publicly. It may require sign-in or membership, or no longer exist. Try a public repost or share the original file directly. No LinkedIn account is connected to this bot."
    if "403" in detail or "forbidden" in detail:
        return "The source rejected the download (HTTP 403)."
    if mode == "subtitle_clip" and any(term in detail for term in ("matching cue", "subtitle job", "no timed srt")):
        return "No matching cue in that job. Use a completed YouTube SRT job and a phrase from its subtitles."
    if "local ollama" in detail or "ytdlp_translation_model" in detail:
        return "The local translation model is unavailable."
    if "upload limit" in detail:
        return "The result exceeds Telegram's upload limit."
    return "Job failed. Contact operator."


@contextmanager
def typing_indicator(token, chat, *, enabled):
    if not enabled:
        yield
        return

    stop = threading.Event()

    def refresh():
        reported = False
        while not stop.is_set():
            started = time.monotonic()
            try:
                api(token, "sendChatAction", {"chat_id": chat, "action": "typing"}, timeout=3)
                if not reported:
                    _log("Telegram accepted typing activity")
                    reported = True
            except (OSError, ValueError, RuntimeError) as exc:
                if not reported:
                    _log(f"Telegram typing activity failed ({type(exc).__name__})")
                    reported = True
            stop.wait(max(0, 4 - (time.monotonic() - started)))

    thread = threading.Thread(target=refresh, name="telegram-typing", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()


def process_job(ctx, job):
    uid, chat, mode, url = job
    claimed = ctx.db.execute("UPDATE jobs SET state='running' WHERE update_id=? AND state='pending'", (uid,))
    ctx.db.commit()
    if not claimed.rowcount:
        return
    _log(f"job {uid} mode={mode} started")
    try:
        binding = _delivery_job.set((ctx.db, uid))
        try:
            with typing_indicator(ctx.token, chat, enabled=bool(url) and mode != "cancel"):
                failure = dispatch_job(ctx, uid, chat, mode, url)
        finally:
            _delivery_job.reset(binding)
        if failure:
            failure = failure.replace(ctx.token, "[redacted]")
        ctx.db.execute(
            "UPDATE jobs SET state=?,error=? WHERE update_id=?",
            ("failed" if failure else "done", failure, uid),
        )
        _log(f"job {uid} mode={mode} {'failed: ' + failure if failure else 'done'}")
    except Exception as exc:
        detail = str(exc).replace(ctx.token, "[redacted]")[:300]
        ctx.db.execute("UPDATE jobs SET state='failed',error=? WHERE update_id=?", (detail, uid))
        ctx.db.commit()
        _log(f"job {uid} mode={mode} failed: {detail}")
        try:
            buttons = []
            if mode in DOWNLOAD_MODES and "upload limit" not in detail.lower():
                buttons.append({"text": "Retry", "callback_data": f"job:retry:{uid}"})
            if mode == "video" and "upload limit" in detail.lower():
                buttons.append({"text": "Smaller video", "callback_data": f"job:small:{uid}"})
            if buttons:
                send(ctx.token, chat, failure_notice(mode, exc), keyboard={"inline_keyboard": [buttons]})
            else:
                send(ctx.token, chat, failure_notice(mode, exc))
        except Exception as send_exc:
            _log(f"job {uid}: could not notify chat ({type(send_exc).__name__})")
    ctx.db.commit()


# --------------------------------------------------------------------------- #
# Polling loop
# --------------------------------------------------------------------------- #

def _ingest_updates(token, db, allowed, updates):
    for update in updates:
        payload = update.get("message") or (update.get("callback_query") or {}).get("message") or {}
        chat_id = str((payload.get("chat") or {}).get("id", ""))
        if chat_id in allowed or "*" in allowed:
            response = ingest(db, update)
            if update.get("callback_query"):
                try:
                    api(token, "answerCallbackQuery", {
                        "callback_query_id": update["callback_query"]["id"],
                        "text": response or "Format selected.",
                    })
                except Exception as exc:
                    _log(f"answerCallbackQuery failed ({type(exc).__name__})")
                message_id = payload.get("message_id")
                if not message_id or not response:
                    continue
                callback_data = update["callback_query"].get("data") or ""
                edit_params = {"chat_id": chat_id, "message_id": message_id}
                try:
                    if response == SPEECH_OPTIONS_OPENED:
                        request_id = callback_data.rsplit(":", 1)[-1]
                        api(token, "editMessageReplyMarkup", {
                            **edit_params, "reply_markup": json.dumps(format_keyboard(request_id, "instagram")),
                        })
                    elif response.endswith(f" queued as #{update['update_id']}."):
                        markup = json.dumps({"inline_keyboard": []})
                        if callback_data.startswith(("fmt:ig_txt:", "fmt:ig_srt:")):
                            api(token, "editMessageReplyMarkup", {**edit_params, "reply_markup": markup})
                        else:
                            api(token, "editMessageText", {
                                **edit_params, "text": response, "reply_markup": markup,
                            })
                except Exception as exc:
                    _log(f"Could not update selection buttons ({type(exc).__name__})")
        else:
            # Record rejected IDs so the polling offset advances without allowing work.
            db.execute("INSERT OR IGNORE INTO jobs(update_id,chat,mode,url,state) VALUES (?,?,?,?,?)",
                       (update["update_id"], 0, "rejected", "", "done"))
            db.commit()


def load_allowlist():
    """Chat IDs allowed to use the bot; a wildcard needs an explicit opt-in."""
    allowed = {x.strip() for x in os.environ.get("YTDL_ALLOWED_CHAT_IDS", "").split(",") if x.strip()}
    if not allowed:
        raise SystemExit("YTDL_ALLOWED_CHAT_IDS is required; public execution disabled")
    if "*" in allowed and os.environ.get("YTDL_ALLOW_PUBLIC_BOT") != "1":
        raise SystemExit(
            "YTDL_ALLOWED_CHAT_IDS='*' would let anyone run downloads on this machine. "
            "Set YTDL_ALLOW_PUBLIC_BOT=1 to confirm that this is intended."
        )
    return allowed


INTERACTIVE_MODES = ("status", "cancel", "help", "invalid", "ig_story", "choose", "ig_choose")


def next_job(db, *, interactive=None):
    query = "SELECT update_id,chat,mode,url FROM jobs WHERE state='pending'"
    params = ()
    if interactive is not None:
        operator = "IN" if interactive else "NOT IN"
        params = INTERACTIVE_MODES
        query += f" AND mode {operator} ({','.join('?' for _ in params)})"
    return db.execute(query + " ORDER BY update_id LIMIT 1", params).fetchone()


def media_worker(token, args, root, wake):
    with sqlite3.connect(root / "jobs.sqlite") as db:
        ctx = JobContext(token=token, db=db, root=root, python=args.python, model_dir=args.model_dir)
        while True:
            wake.clear()
            job = next_job(db, interactive=False)
            if job:
                process_job(ctx, job)
            else:
                wake.wait()


@contextmanager
def polling_lock(root):
    """Keep one polling process per state directory; OS releases lock on exit."""
    with (root / "polling.lock").open("a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            def acquire():
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)

            def release():
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            def acquire():
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

            def release():
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        try:
            acquire()
        except OSError as exc:
            raise RuntimeError("Telegram bot already running for this state directory") from exc
        try:
            yield
        finally:
            lock.seek(0)
            release()


def main():
    ap = argparse.ArgumentParser(description="Private Telegram front-end for ytdlp-tool")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--root", default=str(Path.home() / ".ytdlp-telegram"))
    ap.add_argument("--once", action="store_true", help="process at most one polling/job step, then exit")
    ap.add_argument("--log-file", default=None, help="also append log lines to this file")
    args = ap.parse_args()
    global _LOG_FILE
    _LOG_FILE = args.log_file
    token = os.environ.get("YTDL_TELEGRAM_BOT_TOKEN")
    if not token:
        ap.error("YTDL_TELEGRAM_BOT_TOKEN is required")
    allowed = load_allowlist()
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    with polling_lock(root):
        _poll(args, token, allowed, root)


def _error_kind(exc):
    """Token-free description of a network error, precise enough to tell its causes apart in the log."""
    if isinstance(exc, HTTPError):
        return f"HTTPError {exc.code}"  # 409 = a second poller or webhook, 5xx = Telegram
    reason = getattr(exc, "reason", None)
    return f"{type(exc).__name__}: {type(reason).__name__}" if isinstance(reason, Exception) else type(exc).__name__


def _poll(args, token, allowed, root):
    poll_failures = 0
    _log("bot starting")
    with sqlite3.connect(root / "jobs.sqlite") as db:
        setup(db)
        if not args.once:
            db.execute("UPDATE jobs SET state='interrupted', error='Service restarted during delivery' WHERE state='running'")
            db.commit()
        ctx = JobContext(token=token, db=db, root=root, python=args.python, model_dir=args.model_dir)
        wake = threading.Event()
        if not args.once:
            worker = threading.Thread(target=media_worker, args=(token, args, root, wake), daemon=True)
            worker.start()
        while True:
            if not args.once and not worker.is_alive():
                raise RuntimeError("Telegram media worker stopped")
            job = next_job(db, interactive=None if args.once else True)
            if job:
                process_job(ctx, job)
            else:
                offset = db.execute("SELECT COALESCE(MAX(update_id),0)+1 FROM jobs").fetchone()[0]
                try:
                    updates = api(token, "getUpdates", {
                        "offset": offset, "timeout": 20, "allowed_updates": '["message","callback_query"]',
                    })
                    if poll_failures:
                        _log(f"getUpdates recovered after {poll_failures} failure(s)")
                    poll_failures = 0
                except (OSError, ValueError, RuntimeError) as exc:
                    # Transient network/Telegram errors must not kill the bot: the scheduled task only
                    # restarts it a few times, so back off and retry in-process instead. Only the
                    # exception type is logged; urllib messages are not guaranteed token-free.
                    poll_failures += 1
                    _log(f"getUpdates failed ({_error_kind(exc)}, attempt {poll_failures}); retrying")
                    if args.once:
                        raise
                    time.sleep(min(60, 2 ** min(poll_failures, 6)))
                    continue
                _ingest_updates(token, db, allowed, updates)
                wake.set()
            if args.once:
                break


def run():
    """Entry point for ``python -m ytdlp_tool.telegram_bot``: log why the bot stopped, then exit non-zero."""
    try:
        main()
    except KeyboardInterrupt:
        _log("bot stopped (interrupted)")
        raise SystemExit(130) from None
    except SystemExit:
        raise
    except Exception:
        _log("bot crashed:\n" + traceback.format_exc())
        raise SystemExit(1) from None


if __name__ == "__main__":
    run()
