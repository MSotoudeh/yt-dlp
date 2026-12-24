from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
from dataclasses import asdict
import json
from pathlib import Path
import sys

from . import dch, dch_host, dch_jobs
from .downloader import SubtitleDownloadError, download_subtitle, inspect_video
from .media import (
    MediaError,
    validate_media_url,
    download_audio,
    download_clip,
    download_playlist,
    download_thumbnail,
    download_video,
    get_comments,
    inspect_media,
    inspect_playlist,
    list_formats,
)
from .instagram import extract_post_caption, extract_spoken_text, download_instagram_media
from .x_twitter import download_post as download_x_post
from .linkedin import download_post as download_linkedin_post
from .subtitles import SubtitleUnavailableError
from .subtitle_library import serve_library
from .subtitle_workflow import load_cues, read_image_text, render_subtitle, translate_subtitle
from .transcribe import TranscriptionError, transcribe_media
from .transcript import get_preferred_transcript


COMMANDS = {
    "subtitle", "doctor", "batch", "search", "subs", "info", "formats", "video", "audio",
    "thumbnail", "playlist", "clip", "comments", "transcribe", "transcript",
    "ig-caption", "ig-speech", "ig-media", "x-post", "li-post", "dch",
    "dch-start", "dch-status", "dch-worker",
}


def build_parser() -> argparse.ArgumentParser:
    """Legacy subtitle parser kept for backward compatibility."""
    parser = argparse.ArgumentParser(
        prog="ytdlp-tool",
        description="Reusable yt-dlp automation toolkit",
    )
    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument(
        "--list", action="store_true", dest="list_subtitles",
        help="List manual and automatic subtitle languages without downloading",
    )
    parser.add_argument(
        "--lang", default="auto",
        help="Subtitle language code, or 'auto' (default: auto)",
    )
    parser.add_argument(
        "--format", choices=("srt", "vtt", "txt"), default="srt",
        dest="output_format", help="Output format (default: srt)",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path("output"),
        help="Directory for generated subtitle files (default: output)",
    )
    return parser


def _add_output_dir(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--output-dir", type=Path, default=Path("output"),
        help="Directory for generated files (default: output)",
    )


def build_command_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ytdlp-tool",
        description="Automation CLI built on yt-dlp",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    subtitle = sub.add_parser("subtitle", help="Translate or render subtitles locally")
    subtitle_actions = subtitle.add_subparsers(dest="subtitle_action", required=True)
    translate = subtitle_actions.add_parser("translate")
    translate.add_argument("source")
    translate.add_argument("--target", default="fa")
    translate.add_argument("--source-language", default="auto")
    translate.add_argument("--model")
    translate.add_argument("--bilingual", action="store_true")
    _add_output_dir(translate)
    render = subtitle_actions.add_parser("render")
    render.add_argument("video", type=Path)
    render.add_argument("subtitle_file", type=Path)
    render.add_argument("--hard", action="store_true")
    _add_output_dir(render)

    cue_clip = subtitle_actions.add_parser("clip", help="Download a clip using a matching subtitle cue")
    cue_clip.add_argument("url")
    cue_clip.add_argument("subtitle_file", type=Path)
    cue_clip.add_argument("query")
    cue_clip.add_argument("--occurrence", type=int, default=1)
    _add_output_dir(cue_clip)

    ocr = subtitle_actions.add_parser("ocr", help="Read visible text from a local image")
    ocr.add_argument("image", type=Path)
    ocr.add_argument("--language", default="fas+eng")
    _add_output_dir(ocr)
    library = subtitle_actions.add_parser("library", help="Search subtitle files in a local browser")
    library.add_argument("--directory", type=Path, default=Path("output"))
    library.add_argument("--port", type=int, default=8766)

    doctor = sub.add_parser("doctor", help="Check local media tools, model cache and browser bridge")
    doctor.add_argument("--model-dir", type=Path, default=Path("output/asr-models"))
    batch = sub.add_parser("batch", help="Download videos or playlists with a persistent download archive")
    batch.add_argument("urls", nargs="+")
    _add_output_dir(batch)
    search = sub.add_parser("search", help="Search local SRT captions with timestamps")
    search.add_argument("query")
    search.add_argument("--directory", type=Path, default=Path("output"))

    subs = sub.add_parser("subs", help="List or download subtitles")
    subs.add_argument("url")
    subs.add_argument("--list", action="store_true", dest="list_subtitles")
    subs.add_argument("--lang", default="auto")
    subs.add_argument("--format", choices=("srt", "vtt", "txt"), default="srt", dest="output_format")
    _add_output_dir(subs)

    info = sub.add_parser("info", help="Print normalized media metadata as JSON")
    info.add_argument("url")

    formats = sub.add_parser("formats", help="List available media formats")
    formats.add_argument("url")

    video = sub.add_parser("video", help="Download video/media")
    video.add_argument("url")
    video.add_argument("--format-selector", default="bv*+ba/b")
    _add_output_dir(video)

    audio = sub.add_parser("audio", help="Extract audio with ffmpeg")
    audio.add_argument("url")
    audio.add_argument("--codec", default="mp3")
    audio.add_argument("--quality", default="192")
    _add_output_dir(audio)

    transcript = sub.add_parser("transcript", help="Prefer YouTube transcript, ASR only if absent")
    transcript.add_argument("url")
    transcript.add_argument("--lang", default="auto")
    transcript.add_argument("--format", choices=("txt", "srt"), default=None, dest="output_format")
    transcript.add_argument("--model", default="small", help="ASR fallback model")
    transcript.add_argument("--model-dir", type=Path, default=None)
    transcript.add_argument("--cpu-threads", type=int, default=8)
    _add_output_dir(transcript)

    lipost = sub.add_parser("li-post", help="Get public LinkedIn post written text and attached media")
    lipost.add_argument("url")
    _add_output_dir(lipost)

    xpost = sub.add_parser("x-post", help="Get public X/Twitter status text and attached media")
    xpost.add_argument("url")
    _add_output_dir(xpost)

    ig_media = sub.add_parser("ig-media", help="Download accessible Instagram post or Reel media")
    ig_media.add_argument("url")
    _add_output_dir(ig_media)

    ig_caption = sub.add_parser("ig-caption", help="Save written caption of a public Instagram post or Reel")
    ig_caption.add_argument("url")
    _add_output_dir(ig_caption)

    ig_speech = sub.add_parser("ig-speech", help="Transcribe spoken Instagram Reel audio to TXT or timed SRT")
    ig_speech.add_argument("url")
    ig_speech.add_argument("--format", choices=("txt", "srt"), default="txt", dest="output_format")
    ig_speech.add_argument("--model", default="large-v3")
    ig_speech.add_argument("--model-dir", type=Path, default=None)
    ig_speech.add_argument("--cpu-threads", type=int, default=8)
    _add_output_dir(ig_speech)
    for command in (subs, video, audio, transcript, lipost, xpost, ig_speech):
        command.add_argument("--json", action="store_true", help="Emit structured file results")

    transcribe = sub.add_parser("transcribe", help="Download audio and transcribe speech to TXT/SRT")
    transcribe.add_argument("source", help="HTTP(S) video URL or existing local media file")
    transcribe.add_argument("--lang", default="auto", help="Language code, or auto detection")
    transcribe.add_argument("--model", default="small", help="Whisper model (default: small)")
    transcribe.add_argument("--model-dir", type=Path, default=None, help="Optional model cache directory")
    transcribe.add_argument("--video", action="store_true", help="Also download original video")
    transcribe.add_argument("--cpu-threads", type=int, default=8)
    _add_output_dir(transcribe)
    transcribe.add_argument("--json", action="store_true", help="Emit structured file results")

    thumb = sub.add_parser("thumbnail", help="Download thumbnail only")
    thumb.add_argument("url")
    _add_output_dir(thumb)

    playlist = sub.add_parser("playlist", help="Inspect or download a playlist")
    playlist.add_argument("url")
    playlist.add_argument("--limit", type=int, default=50)
    playlist.add_argument("--download", choices=("video", "audio"))
    _add_output_dir(playlist)

    clip = sub.add_parser("clip", help="Download a time range from media")
    clip.add_argument("url")
    clip.add_argument("start", help="Start timestamp, e.g. 01:30")
    clip.add_argument("end", help="End timestamp, e.g. 02:10")
    clip.add_argument("--format-selector", default="bv*+ba/b")
    _add_output_dir(clip)

    comments = sub.add_parser("comments", help="Fetch comments as JSON")
    comments.add_argument("url")
    comments.add_argument("--limit", type=int, default=100)

    concert = sub.add_parser(
        "dch", help="Download Digital Concert Hall content with your own short-lived access token",
    )
    concert.add_argument("url", help="https://www.digitalconcerthall.com/en/concert/NNNNN (or /film/, /work/)")
    concert.add_argument("--list", action="store_true", dest="list_items",
                         help="List items and available quality without downloading")
    concert.add_argument("--item", type=int, default=None, help="Download only this 1-based item of a concert")
    concert.add_argument("--format-selector", default=dch.DEFAULT_FORMAT)
    concert.add_argument("--token-stdin", action="store_true",
                         help="Read the token from the first line of stdin instead of a hidden prompt")
    concert.add_argument("--output-dir", type=Path, default=None,
                         help="Directory for downloads (default: output/chatgpt/digital-concert-hall)")

    start = sub.add_parser(
        "dch-start",
        help="Start a Digital Concert Hall job in the background using the signed-in Brave session",
    )
    start.add_argument("url", nargs="?", default=None, help="Page URL; omit to use the single open concert tab")
    start.add_argument("--list", action="store_true", dest="list_items", help="Only list items and quality")
    start.add_argument("--item", type=int, default=None)
    status = sub.add_parser("dch-status", help="Show a background Digital Concert Hall job (or the recent jobs)")
    status.add_argument("job_id", nargs="?", default=None)
    worker = sub.add_parser("dch-worker", help=argparse.SUPPRESS)  # internal: token arrives on stdin
    worker.add_argument("job_dir", type=Path)
    return parser


def _read_dch_token(from_stdin: bool) -> str:
    """The token never comes from argv or the environment, so it cannot leak via process lists."""
    if from_stdin:
        token = sys.stdin.readline().strip()
    elif sys.stdin.isatty():
        import getpass
        token = getpass.getpass("Digital Concert Hall access token (input hidden): ").strip()
    else:
        raise dch.DchError("No terminal for the hidden token prompt; pipe the token with --token-stdin")
    if not token:
        raise dch.DchError("No access token provided. " + dch.TOKEN_HINT)
    return token


def _display_languages(values: tuple[str, ...]) -> str:
    return ", ".join(values) if values else "none"


def _print_subtitle_catalog(url: str) -> None:
    catalog = inspect_video(url)
    print(f"{catalog.title} [{catalog.video_id}]")
    print(f"Manual: {_display_languages(catalog.manual)}")
    print(f"Automatic: {_display_languages(catalog.automatic)}")


def _print_file_result(result) -> None:
    print(f"Saved: {result.path}")
    print(f"Type: {result.kind}")


def _run_legacy(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    if args.list_subtitles:
        _print_subtitle_catalog(args.url)
        return 0
    result = download_subtitle(
        args.url, args.lang, args.output_format, args.output_dir,
    )
    print(f"Saved: {result.path}")
    print(f"Language: {result.language} ({result.source})")
    return 0


def _json_files(paths, *, source=None, language=None, warnings=()):
    print(json.dumps({"files": [str(path) for path in paths], "source": source,
                      "language": language, "warnings": list(warnings)}, ensure_ascii=True))
    return 0


def _run_command(argv: list[str]) -> int:
    args = build_command_parser().parse_args(argv)

    if args.command == "subtitle":
        if args.subtitle_action == "library":
            serve_library(args.directory, args.port)
            return 0
        if args.subtitle_action == "ocr":
            path = read_image_text(args.image, Path(args.output_dir), language=args.language)
        elif args.subtitle_action == "translate":
            path = translate_subtitle(args.source, Path(args.output_dir), language=args.target,
                                      source_language=args.source_language, model=args.model,
                                      bilingual=args.bilingual)
        elif args.subtitle_action == "clip":
            query = args.query.casefold().strip()
            matches = [cue for cue in load_cues(args.subtitle_file) if query in cue.text.casefold()]
            if not query or not 1 <= args.occurrence <= len(matches):
                raise ValueError(f"No matching cue at occurrence {args.occurrence}")
            start, end = matches[args.occurrence - 1].time.split()[:3:2]
            def seconds(timestamp):
                hours, minutes, remainder = timestamp.replace(",", ".").split(":")
                return str(int(hours) * 3600 + int(minutes) * 60 + float(remainder))
            path = download_clip(args.url, seconds(start), seconds(end), args.output_dir).path
        else:
            path = render_subtitle(args.video, args.subtitle_file, Path(args.output_dir), hard=args.hard)
        return _json_files([path])

    if args.command == "doctor":
        print(json.dumps({
            "ffmpeg": shutil.which("ffmpeg"), "ffprobe": shutil.which("ffprobe"),
            "asr_installed": importlib.util.find_spec("faster_whisper") is not None,
            "model_dir": str(args.model_dir.resolve()),
            "model_files_present": args.model_dir.is_dir() and any(args.model_dir.rglob("model.bin")),
            "free_bytes": shutil.disk_usage(Path.cwd()).free,
            "dch_bridge_ready": bool(dch_host.bridge_request({"op": "ping"}).get("ok")),
        }, indent=2))
        return 0

    if args.command == "batch":
        from yt_dlp import YoutubeDL

        for url in args.urls:
            validate_media_url(url)
        directory = Path(args.output_dir).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        with YoutubeDL({"paths": {"home": str(directory)}, "ignoreerrors": True,
                        "download_archive": str(directory / "download-archive.txt")}) as downloader:
            return downloader.download(args.urls)

    if args.command == "search":
        if not args.directory.is_dir() or not args.query.strip():
            raise ValueError("Supply a subtitle directory and a nonempty search term")
        for path in sorted(args.directory.rglob("*.srt")):
            for cue in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig", errors="replace")):
                lines = cue.strip().splitlines()
                if len(lines) >= 3 and " --> " in lines[1]:
                    words = " ".join(lines[2:])
                    if args.query.casefold() in words.casefold():
                        print(f"{path}\t{lines[1]}\t{words}")
        return 0

    if args.command == "subs":
        if args.list_subtitles:
            _print_subtitle_catalog(args.url)
            return 0
        result = download_subtitle(
            args.url, args.lang, args.output_format, args.output_dir,
        )
        if args.json:
            return _json_files([result.path], source=result.source, language=result.language)
        print(f"Saved: {result.path}")
        print(f"Language: {result.language} ({result.source})")
        return 0

    if args.command == "transcript":
        result = get_preferred_transcript(
            args.url, args.output_dir, args.lang, args.model,
            model_dir=args.model_dir, cpu_threads=args.cpu_threads,
            output_format=args.output_format,
        )
        if args.json:
            return _json_files(result.paths, source=result.source, language=result.language)
        for path in result.paths:
            print(f"Saved: {path}")
        print(f"Source: {result.source}")
        print(f"Language: {result.language}")
        return 0

    if args.command == "li-post":
        result = download_linkedin_post(args.url, args.output_dir)
        if args.json:
            return _json_files([result.text_path, *result.media], warnings=result.warnings)
        print(f"Text: {result.text_path}")
        for path in result.media:
            print(f"Media: {path}")
        for warning in result.warnings:
            print(f"Warning: {warning}")
        return 0

    if args.command == "x-post":
        result = download_x_post(args.url, args.output_dir)
        if args.json:
            return _json_files([result.text_path, *result.media], warnings=result.warnings)
        print(f"Text: {result.text_path}")
        for path in result.media:
            print(f"Media: {path}")
        for warning in result.warnings:
            print(f"Warning: {warning}")
        return 0

    if args.command == "ig-media":
        for path in download_instagram_media(args.url, args.output_dir):
            print(f"Media: {path}")
        return 0

    if args.command == "ig-caption":
        result = extract_post_caption(args.url, args.output_dir)
        print(f"Saved: {result.path}")
        print(f"Source: {result.source}")
        return 0

    if args.command == "ig-speech":
        result = extract_spoken_text(
            args.url, args.output_dir, args.output_format,
            model=args.model, model_dir=args.model_dir, cpu_threads=args.cpu_threads,
        )
        if args.json:
            return _json_files([result.path], source=result.source, language=result.language)
        print(f"Saved: {result.path}")
        print(f"Source: {result.source}")
        print(f"Language: {result.language}")
        return 0

    if args.command == "info":
        print(json.dumps(asdict(inspect_media(args.url)), ensure_ascii=True, indent=2))
        return 0

    if args.command == "formats":
        for item in list_formats(args.url):
            size = item.filesize if item.filesize is not None else "-"
            print("\t".join([
                item.format_id,
                item.ext or "-",
                item.resolution or "-",
                item.vcodec or "-",
                item.acodec or "-",
                str(size),
            ]))
        return 0

    if args.command == "video":
        result = download_video(args.url, args.output_dir, args.format_selector)
        if args.json:
            return _json_files([result.path])
        _print_file_result(result)
        return 0

    if args.command == "audio":
        result = download_audio(args.url, args.output_dir, args.codec, args.quality)
        if args.json:
            return _json_files([result.path])
        _print_file_result(result)
        return 0

    if args.command == "transcribe":
        result = transcribe_media(
            args.source, args.output_dir, args.lang, args.model,
            model_dir=args.model_dir, download_original_video=args.video,
            cpu_threads=args.cpu_threads,
        )
        if args.json:
            paths = [result.txt_path, result.srt_path, result.audio_path]
            if result.video_path:
                paths.append(result.video_path)
            return _json_files(paths, source="asr", language=result.language)
        print(f"Text: {result.txt_path}")
        print(f"Subtitles: {result.srt_path}")
        print(f"Audio: {result.audio_path}")
        if result.video_path:
            print(f"Video: {result.video_path}")
        print(f"Language: {result.language}")
        print(f"Segments: {result.segments}")
        return 0

    if args.command == "thumbnail":
        _print_file_result(download_thumbnail(args.url, args.output_dir))
        return 0

    if args.command == "playlist":
        if args.download:
            result = download_playlist(
                args.url, args.output_dir, args.download, args.limit,
            )
            print(f"{result.title} [{result.playlist_id}]")
            print(f"Saved files: {len(result.paths)}")
            for path in result.paths:
                print(path)
            return 0
        playlist = inspect_playlist(args.url, args.limit)
        print(f"{playlist.title} [{playlist.playlist_id}]")
        if playlist.uploader:
            print(f"Uploader: {playlist.uploader}")
        for index, entry in enumerate(playlist.entries, 1):
            print(f"{index}\t{entry.video_id}\t{entry.title}\t{entry.url or '-'}")
        return 0

    if args.command == "clip":
        _print_file_result(download_clip(
            args.url, args.start, args.end,
            args.output_dir, args.format_selector,
        ))
        return 0

    if args.command == "comments":
        comments = get_comments(args.url, args.limit)
        print(json.dumps(list(comments), ensure_ascii=True, indent=2))
        return 0

    if args.command == "dch":
        dch.validate_dch_url(args.url)
        token = _read_dch_token(args.token_stdin)
        left = dch.token_seconds_left(token)
        if left is not None:
            print(f"Token valid for about {max(1, left // 60)} more minute(s)")
        if args.list_items:
            for item in dch.list_items(args.url, token):
                quality = f"{item.best_height}p" if item.best_height else "-"
                length = f"{int(item.duration // 60)} min" if item.duration else "-"
                print("\t".join([str(item.index), item.video_id, length, quality,
                                 f"{item.formats} formats", item.title]))
            return 0
        result = dch.download(
            args.url, token, args.output_dir or dch_jobs.default_output_dir(),
            item=args.item, format_selector=args.format_selector,
        )
        for path in result.paths:
            print(f"Saved: {path}")
        print(f"Items: {result.items}")
        return 0

    if args.command == "dch-worker":
        return dch_jobs.run_worker(args.job_dir)

    if args.command == "dch-start":
        response = dch_host.bridge_request({
            "op": "start", "url": args.url,
            "mode": "list" if args.list_items else "download", "item": args.item,
        })
        if not response.get("ok"):
            raise dch.DchError(response.get("error", "The bridge refused the request"))
        print(json.dumps({k: v for k, v in response.items() if k != "ok"}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "dch-status":
        payload = dch_jobs.read_status(args.job_id) if args.job_id else {"jobs": dch_jobs.list_jobs()}
        payload.pop("pid", None)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    raise ValueError(f"Unknown command: {args.command}")


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    try:
        if not values or values[0] in COMMANDS or values[0] in {"-h", "--help"}:
            return _run_command(values)
        return _run_legacy(values)
    except (
        ValueError,
        MediaError,
        TranscriptionError,
        SubtitleUnavailableError,
        SubtitleDownloadError,
        dch.DchError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
