# Telegram bot reference

The private bot (`@You_TubeDL_bot`, independent of the owner's other bots) exposes the toolkit to an allowlisted Telegram chat. Service operation, logs and recovery: [operations.md](operations.md). Configuration names: [../.env.example](../.env.example).

This is an **Ops-hosted long-polling service**, not Cloudflare serverless. On 2026-10-27 the existing Windows Scheduled Task `YTDLP-Independent-Telegram-Bot` was migrated from interactive logon to **SYSTEM + AtStartup** to run without a user session. The previous task XML is preserved at `C:\\ProgramData\\ytdlp-bot\\state\\service-config-backup\\task-before-system.xml`. After an explicit start it reported **Running**, with its Python parent/child processes present. Initial outbound Telegram `sendDocument` and bot identity were verified against the user's existing private chat; a new real user click from Telegram after deployment is still required to prove inbound callback-to-file end to end. Uses the isolated asr-venv, ffmpeg and cached Whisper large-v3.

Run from repo root using the ASR Python:
```powershell
$env:YTDL_TELEGRAM_BOT_TOKEN = (Get-Content 'C:\ProgramData\ytdlp-bot\telegram-token' -Raw).Trim()
$env:YTDL_ALLOWED_CHAT_IDS = '<YOUR_PRIVATE_TELEGRAM_CHAT_ID>'
& .\output\chatgpt\asr-venv\Scripts\python.exe -m ytdlp_tool.telegram_bot --python .\output\chatgpt\asr-venv\Scripts\python.exe --model-dir .\output\chatgpt\asr-models
```

Send `/start` or `/help` to open the command keyboard with `/help` and `/status`. Use `/status` for the latest five media requests in this chat. The bot shows Telegram’s typing indicator while it processes a link and prepares the result. Menus and button presses are handled while one background worker processes media. After a selection, the menu becomes a confirmation showing the chosen output and job ID. A link in a media caption also works. After a service restart, an interrupted request can be submitted again.

## YouTube transcript-first behavior

- A plain YouTube URL (including a link embedded in a message) creates a menu with **Transcript (TXT)**, **Timed subtitles (SRT)**, **Audio file** and **Video file**. Nothing is downloaded until a button is selected. Telegram callback queries are stored and deduplicated in SQLite; only the original requesting Telegram user in that chat can select a format.
- Direct commands `/txt URL` or `/srt URL` skip the buttons. `/transcript URL` keeps its previous default behavior (native TXT and ASR fallback TXT+SRT).
- Prefer manual captions **in the video's spoken language**, then automatic captions **in that same original language** (e.g. `de-orig` for German). Never auto-select YouTube's translated Persian, English or other tracks when the speech is in another language. Save original-language TXT and report `source=youtube_manual` or `source=youtube_automatic`.
- If original-language captions cannot be identified confidently, are absent, or are empty, download the original audio and run local multilingual Whisper ASR; return original-language TXT/SRT with `source=asr`. Downstream LLM translation to Persian is optional and performed only when requested.
- Errors such as 403, 429, and caption download timeouts are reported as errors rather than silently launching ASR. Caption retrieval may fail due to provider access conditions.
- Explicit `/audio URL`, `/video URL`, `/subs URL`, and `/transcribe URL` retain their meanings. `/transcript URL` runs the original automatic format selection. `/txt` delivers only UTF-8 TXT; `/srt` delivers only SRT with YouTube's original cue timestamps (or ASR times if native captions are absent).
- Bot runs the ASR fallback with the existing isolated ASR Python environment and cached `large-v3` model. Successful caption runs avoid audio/video downloads and model inference altogether.

Never commit token or reveal it in logs. The existing bot token remains in the protected local file. The scheduled launch script reads `C:\\ProgramData\\ytdlp-bot\\allowed-chat-ids` with restricted SYSTEM/admin ACLs; this presently permits only the one previously established private chat, not public strangers (unlike the old `*` setting). Ops-local SQLite persists received jobs and prevents duplicate ingestion. It does **not** retain messages sent while Ops is offline. Video/audio and transcription files are uploaded with Telegram sendDocument when each file is below the direct upload limit (~50 MB); large files are reported as too large. New inbound Instagram choice-to-file delivery remains unverified until a real Telegram user sends a link and taps a choice after service startup.

## Instagram post/reel text and speech

- Paste a public `https://www.instagram.com/reel/SHORTCODE/`, `/reels/SHORTCODE/`, `/p/SHORTCODE/` or `/tv/SHORTCODE/` link. **The bot automatically sends the native photos/video (or album) and the author's caption in a separate message.** A video result includes a speech-options button on the last caption message. If the caption is unavailable, it appears on the message reporting that. Use it to choose spoken TXT or timed SRT for the original link. Media is stored temporarily on Ops and sent through multipart Telegram Bot API; no OCR or ASR. Long captions are sent completely across multiple text messages, without truncation. For video, yt-dlp is used; photo/album downloads use Instaloader's anonymous public post metadata first, then gallery-dl fallback. On 2026-11-05, a previously failing photo and every slide in a previously failing eight-image carousel downloaded on Ops without any Instagram login, together with both authored captions. The optional `instagram` project dependency installs both libraries. This method is subject to future Instagram changes and may still fail for private or login-gated posts. The bot reports failures rather than automatically extracting cookies or pretending content exists.
- Optional **Speech TXT** or **Speech SRT**: send `/igtxt URL` or `/igsrt URL` to run local multilingual Whisper on original audio. The `/ig_choose URL` command opens the speech menu directly.
- **Story URLs** (`/stories/USERNAME/STORY_ID/`) are recognized, but their text is usually an overlay on image/video, not a standalone metadata caption. The bot reports that limitation without downloading media or using OCR/ASR. Private/login-gated stories additionally require appropriate authorized access.
- Direct commands: `/igcaption URL`, `/igtxt URL`, `/igsrt URL`, `/ig_choose URL`. `/caption URL` aliases `/igcaption URL`. CLI equivalents: `ig-caption URL` and `ig-speech URL --format txt|srt`.
- **Do not confuse the authored Instagram caption with video speech**. Native Instagram auto-captions/hardcoded video text are not independently accessible through yt-dlp; spoken text uses ASR. OCR of text burned into the image is **not implemented** (a separate, explicitly chosen workflow would be needed).
- Only public accessible content is supported without user-granted authentication. No cookies are inspected or extracted. A missing/blocked caption produces an explicit error, never fabricated text.
- Optional Telegram inline callbacks are bound to the requesting chat/user, and repeat clicks are deduplicated. Automatic Caption retrieval never starts ASR.

## X / Twitter: same dual-delivery workflow

- A bare public `https://x.com/HANDLE/status/TWEET_ID` or `https://twitter.com/HANDLE/status/TWEET_ID` triggers **native Telegram photo/video/media group first, then the tweet's authored text as a separate normal Telegram message**, no TXT attachment. Direct commands `/tweet URL`, `/x URL`, `/xpost URL` work identically.
- Purely text posts send only the actual text; no fabricated media or transcript. Attached media only (not silently downloaded from quoted or parent posts). Links and Unicode tweet text are preserved. Very long messages are split safely.
- The `x-post` CLI workflow fetches the read-only public embedded-post syndication data (`cdn.syndication.twimg.com/tweet-result`), then streams media from whitelisted `pbs.twimg.com` / `video.twimg.com` hosts. It validates HTTPS, status IDs, no redirects, payload type and Telegram upload-size limits; large MP4 variants try a smaller bitrate version when available. Metadata is fetched once per job. Partial failures report missing media while still delivering available original text.
- No paid X API, login, cookies, browser session, OCR, ASR, or third-party tweet proxy is used. The syndication endpoint is **undocumented and may become unavailable**; do not promise unlimited public access. Private, deleted, age-restricted or protected statuses cannot be reliably retrieved.
- Verified 2026-11-05 using real public text, photo and video statuses. One real photo tweet and one real video tweet were queued into the already-authorized private bot chat on Ops; the production long-polling bot sent their native media via Telegram sendPhoto/sendVideo and authored text via sendMessage. Both jobs reached SQLite `done` with empty error. No public audience was enabled and the token never left the protected Ops service environment.

## LinkedIn public post support

- Bare public LinkedIn /posts/ or /feed/update/urn:li:activity:ID links, plus commands /linkedin, /li and /lipost, trigger the li_post workflow.
- Native Telegram photo/video/album/GIF is delivered first and the author's own full written commentary in a separate text message. Purely text posts send only text. A temporary local text file is never uploaded as a document.
- Only the public LinkedIn Embed view is read, using a validated numeric activity ID. Commentary is taken from the commentary element, and actual photos and MP4 variants from the associated media nodes. Logos, avatars, generic OpenGraph image previews, unrelated stories, and comments are excluded.
- Photo gallery embeds may hide slides. The bot warns if the public embed says +N hidden; on 2026-11-05 five of nine photos could be downloaded, not all nine. It never silently calls the partial result complete.
- Supports JPEG/PNG, native MP4 and GIF animation. Media is fetched from whitelisted LinkedIn CDN hosts, without redirects or cookies. Every media download is size-limited and checked for a valid file signature; alternate MP4 bitrate variants are tried when necessary. Partial failures still deliver accessible original text.
- No login, official LinkedIn API, browser-cookie extraction, OCR or ASR. LinkedIn can block public embed access or change its HTML at any time. Speech transcriptions and embedded subtitles are separate optional workflows, not implied by authored post captions.
- Ops verification on 2026-11-05: real public video, gallery, GIF and text-only extraction; four bot jobs completed with a recorded test Telegram transport. Three additional live Telegram delivery jobs (native video, five-photo album, animated GIF, each with authored text) completed in the existing allowlisted private chat with SQLite state done and no error after fixing error-state reporting. Failed Telegram uploads now produce failed job status while retaining the authored text.

LinkedIn links from the official `lnkd.in` shortener are resolved before extracting the public post. Share URLs are mapped to their public activity ID when LinkedIn exposes it.


## Local subtitle and recovery commands

- Choose **Persian subtitles** for a YouTube link or send `/translate URL`. The optional local translation model must be configured for the service.
- Send an audio or video file for transcription, or send an SRT/VTT for Persian translation. Send the subtitle as a reply to a video to attach it as a subtitle track. Telegram's download limit still applies.
- `/clip JOB_ID phrase` cuts the first matching cue of a completed YouTube subtitle job in the same chat.
- `/status` displays the current stage for file jobs. `/cancel JOB_ID` cancels a queued job.
- Eligible failures offer **Retry**. Retry reuses prepared files and skips files with a confirmed receipt. A connection loss before Telegram acknowledges an upload can leave its delivery uncertain. An oversized video offers **Smaller video**, which requests a source rendition at 360p or below.
