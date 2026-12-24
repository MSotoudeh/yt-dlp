from __future__ import annotations

from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .subtitle_workflow import load_cues


def serve_library(directory: Path, port: int = 8766) -> None:
    """Search local subtitle files without exposing directories or raw files."""
    root = directory.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Choose a subtitle directory")

    class LibraryHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                self.send_error(403)
                return
            url = urlsplit(self.path)
            if url.path != "/":
                self.send_error(404)
                return
            query = parse_qs(url.query).get("q", [""])[0].strip()[:200]
            rows = []
            for path in sorted(root.rglob("*.srt")) if query else ():
                if not path.resolve().is_relative_to(root) or path.stat().st_size > 5_000_000:
                    continue
                try:
                    cues = load_cues(path)
                except (OSError, ValueError):
                    continue
                for cue in cues:
                    if query.casefold() in cue.text.casefold():
                        rows.append(f"<li><b>{escape(path.name)}</b> <time>{escape(cue.time)}</time>"
                                    f"<p dir='auto'>{escape(cue.text)}</p></li>")
                    if len(rows) == 100:
                        break
                if len(rows) == 100:
                    break
            matches = "<ol>" + "".join(rows) + "</ol>" if rows else "<p>No matches.</p>" if query else ""
            body = (
                "<!doctype html><html lang='en'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width, initial-scale=1'>"
                "<title>Subtitle library</title><h1>Subtitle library</h1>"
                "<form><label for='q'>Search subtitles</label> "
                f"<input id='q' name='q' required maxlength='200' value='{escape(query, quote=True)}'> "
                "<button>Search</button></form>" + matches + "</html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'none'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *args):
            pass

    with HTTPServer(("127.0.0.1", port), LibraryHandler) as server:
        print(f"Subtitle library at http://127.0.0.1:{port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
