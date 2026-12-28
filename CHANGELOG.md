# Changelog

## Unreleased

### Fixed
- X posts: when X's syndication endpoint refuses a request (HTTP 403), the text comes from the public oEmbed and the media from
  gallery-dl for that exact post, without login; the bot says that the text may be incomplete.
- Instagram photo and mixed posts work again without login: Instagram stopped answering Instaloader's anonymous request, so
  captions, photos and videos now come from yt-dlp's public metadata first (order kept, largest image). Instaloader and
  gallery-dl remain as fallbacks.
- Telegram: a video above the 50 MB bot limit is now sent in the best quality that fits, with a note, instead of failing.
- Telegram: speech recognition may run for 3 hours instead of 1 (large-v3 on the CPU), and a timeout is no longer reported as a
  YouTube problem. Polling errors in the log now include the HTTP status or network cause.
- Digital Concert Hall bridge: an explicitly requested URL is now always the one downloaded. Previously, when a different
  page of the site was open, the job was started for that open page instead (or refused if it was not a concert page).
- Digital Concert Hall jobs: each download gets its own work directory, a very fast worker's final status is no longer
  overwritten, and `already_done` is only reported while the finished files still exist.
- Telegram: only one bot instance can poll at a time (file lock), and retried deliveries resume from confirmed receipts.

### Added
- Local subtitle workflows and library, YouTube retry with JavaScript runtimes, preference for native YouTube captions.
- Telegram: typing activity, `/help` and `/status` buttons, retry and smaller-video actions, optional CUDA fallback.
- LinkedIn short links, share activity IDs and public group posts.
- GitHub Actions workflow running ruff and pytest on Linux and Windows.

### Changed
- Repository prepared for public readers: new README, CONTRIBUTING, SECURITY, MIT LICENSE, `docs/HISTORY.md`, docs index,
  English Digital Concert Hall guide (Persian kept as `docs/digital-concert-hall.fa.md`), CLI reference in `docs/cli-reference.md`.
- ASR benchmark tools moved to `scripts/asr-benchmarks/`; finished one-off benchmark orchestration scripts removed;
  dated benchmark logs and implemented plans moved to `docs/archive/`. `Install-BotTask.ps1` renamed `install-bot-task.ps1`.
  No code behaviour changed.

## 0.5.0 - 2026-11-17

### Added
- **Digital Concert Hall browser bridge** (plan `tasks/plan.md`, phases 3-5): a Manifest V3 Brave/Chromium extension
  (`extensions/dch-bridge`, domain-limited), a Native Messaging host (`dch_host`), detached background workers with
  file-based job state, timeouts and duplicate protection (`dch_jobs`), and CLI `dch-start` / `dch-status`.
- **MCP server** `ytdlp_tool.dch_mcp` (`dch_start`, `dch_status`, `dch_jobs`; no credentials in or out) and an installer
  `python -m ytdlp_tool.dch_install install|status|uninstall` that registers the host for Brave and adds the server to
  Claude Desktop and Codex configs (with backups). YTDL plugin 0.2.9 documents the workflow.
- `tests/e2e/run_dch_e2e.sh`: real Chromium + real extension + host + worker end-to-end test with a fake site/token.
- Tests for jobs, host, MCP and installer (245 tests total).

### Changed
- `dch` output now defaults to `output/chatgpt/digital-concert-hall`; URL validation normalizes trailing slashes.

## 0.4.0 - 2026-11-17

### Added
- `ytdlp-tool dch` – download Digital Concert Hall content with your own short-lived access token
  (hidden prompt or `--token-stdin`; token kept in memory only; `--list`, `--item`). See
  `docs/digital-concert-hall.md`.
- Telegram bot: `--log-file`, job lifecycle logging, crash tracebacks in the log, and a launcher that
  writes `bot.log` / `bot.out.log` / `bot.stderr.log` with rotation.
- `scripts/Install-BotTask.ps1` (now `scripts/install-bot-task.ps1`) to register or repair the scheduled task with robust restart settings.
- `docs/operations.md`, `docs/digital-concert-hall.md`, `docs/digital-concert-hall-plan-review.md`.
- ruff configuration and `ruff` in the `dev` extra.

### Fixed
- Telegram bot died on any transient network error while polling; it now retries with backoff
  (the scheduled task previously gave up after 3 restarts, leaving the bot dead).
- A wildcard `YTDL_ALLOWED_CHAT_IDS=*` needs the explicit opt-in `YTDL_ALLOW_PUBLIC_BOT=1`.
- `ytdlp_tool.__version__` was stuck at 0.2.0 while `pyproject.toml` said 0.3.0; a test now keeps them equal.
- A test guard used `pytest` without importing it (it would have raised `NameError` instead of failing cleanly).
- Removed dead code (unused variable in `linkedin.py`, unreachable branches in the bot).

### Changed
- `telegram_bot.main()` (about 250 lines) split into small, testable functions (`dispatch_job`,
  `process_job`, `failure_notice`, `load_allowlist`, ...). Behaviour, commands and messages are unchanged.
- `yt-dlp>=2026.8.19` is now the minimum (site extractors break frequently).
- Unused imports/variables removed repo-wide; a side-effect `import torch` in the GPU benchmark script is kept on purpose.

## 0.3.0 and earlier

See git history: Whisper transcription (0.3), Instagram / X / LinkedIn post workflows, the Telegram bot,
transcript-first YouTube handling, and the Persian ASR benchmark documents under `docs/`.
