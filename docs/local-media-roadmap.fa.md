# نقشهٔ راه یکپارچهٔ ytdlp-tool: دانلود، متن گفتار، ترجمه و زیرنویس محلی

تاریخ تدوین: 2026-12-09 | مبنای کد: `f9b578745cb3651c150827f32880ae0e105aeac1`، شاخهٔ `codex/bot-workflow` روی Ops.
این سند تجمیع تصمیم‌ها، کارهای انجام‌شده، شواهد آزمایش و backlog است؛ هیچ قابلیت پیشنهادی در این سند به معنی پیاده‌سازی یا پذیرش عملیاتی آن نیست. برای تاریخچه: [HISTORY](HISTORY.md)، [TASKS](../TASKS.md)، [Telegram](telegram-bot.md)، [ASR](asr-benchmarks.md)، [Operations](operations.md)، [DCH](digital-concert-hall.md).

## 1. هدف و قیود قطعی

محصول شخصی، سبک، قابل استفاده از CLI و بات مستقل Telegram و در آینده از رابط وب/MCP: دریافت محتوای رسانه‌ای و متن نویسنده، استخراج گفتار در زبان اصلی، ترجمهٔ درخواستی با مدل محلی، زیرنویس دقیق و ویدیوی زیرنویس‌دار. تمرکز بر فارسی، گفتار علمی، اصطلاحات تخصصی، اعداد، سرعت و پایداری. از خرید سرور، API پولی و وابستگی غیرضروری پرهیز شود.

- هیچ API آنلاین ASR یا LLM (OpenAI، Groq، OpenRouter و غیره) در مسیر محصول اضافه نشود؛ ترجمه و اصلاح متن فقط با مدل محلی. HTTP روی localhost برای اتصال دو فرایند محلی مجاز است، نه به‌عنوان الزام معماری. دریافت محتوای عمومی سایت‌ها و Telegram به شبکه نیاز دارد؛ این با آفلاین بودن استنتاج مدل فرق دارد.
- اولویت زیرنویس مبدأ: فایل زیرنویس صریح کاربر / ترک مبدأ همراه فایل ویدیو / زیرنویس دستی زبان گفتار در سایت / زیرنویس خودکار همان زبان / ASR فقط در نبود زیرنویس معتبر. خطای دسترسی، rate limit یا timeout را به «زیرنویس وجود ندارد» تبدیل نکن. ترجمهٔ خودکار سایت جایگزین مبدأ نشود؛ ترک زبان دیگر تنها با انتخاب صریح.
- ترجمه فقط به درخواست کاربر. اگر مبدأ فارسی است، ترجمهٔ فارسی لازم نیست. متن اصلی همیشه مستقل و بدون بازنویسی حفظ شود؛ اصلاح اختیاری خروجی مشتق‌شده است.
- Authentication جدید، حساب کاربری، OAuth یا سامانهٔ مدیریت کاربران برای رابط شخصی لازم نیست. اتصال داخلی پیش‌فرض به loopback، و عدم انتشار رابط بدون احراز هویت روی اینترنت یا LAN نامطمئن. محدودیت فعلی چت مجاز Telegram، توکن محرمانه و اتصال callbacks به درخواست‌کننده حفظ شوند؛ حذف آن‌ها درخواستی نیست.
- بات `@You_TubeDL_bot` و repo `yt-dlp` مستقل از Happ/PasarGuard و `@Youtube_Baz_bot` باقی بمانند. تغییر یا restart سرویس تولید فقط پس از پذیرش و امکان rollback.
- استفادهٔ شخصی از AniSubx مجاز است. مجوز MIT مخزن ما و AGPL-3.0-only آن را تفکیک کن: استفاده و تغییر خصوصی بدون توزیع یا تعامل کاربران دیگر با نسخهٔ تغییریافته معمولاً نیازمند انتشار عمومی سورس نیست؛ در صورت توزیع یا فراهم کردن تعامل شبکه‌ای برای کاربران دیگر، تعهدات AGPL را بررسی کن. اگر کد کپی یا مشتق می‌شود، attribution، SPDX و مجوز آن را نگه دار؛ ادغام در repo عمومی MIT را خودکار MIT اعلام نکن. گزینهٔ پیش‌فرض: پیاده‌سازی مستقل مفاهیم؛ در صورت صرفهٔ واقعی، نگه داشتن upstream به‌صورت جزء جدا با مجوز خودش. مجوز وزن هر مدل مستقل بررسی شود.

## 2. موجودی کار انجام‌شده

| قابلیت | وضعیت کد و شاهد | پذیرش/کار باز |
| --- | --- | --- |
| CLI yt-dlp Python API | subs، info، formats، video، audio، thumbnail، playlist، clip، comments؛ TXT/SRT/VTT برای مسیر زیرنویس | regression و آزمون زندهٔ محدود |
| Transcript-first YouTube | انتخاب دستی/خودکار زبان اصلی، fallback محلی فقط برای نبود/خالی بودن زیرنویس؛ TXT/SRT و provenance | پذیرش کلیک واقعی پس از نسخهٔ جدید؛ گسترش به دیگر سایت‌ها و فایل محلی |
| ASR | faster-whisper، خروجی TXT/SRT UTF-8؛ URL و فایل محلی در CLI؛ ffmpeg PCM؛ مدل پیش‌فرض CLI small و مسیر مستند بات large-v3 | وضعیت وزن عملیاتی را مجدد بررسی کن (مسیر سابق در ممیزی 25 Nov موجود نبود)؛ مدل فعال را صرفاً از مستندات حدس نزن |
| GPU | مسیر اختیاری YTDLP_ASR_DEVICE=auto با بارگذاری DLL و fallback CPU در `transcribe.py` (2411715) | مسیر GPU در هویت سرویس هنوز نیازمند پذیرش؛ پیش‌فرض CPU حفظ شود |
| Telegram | منوی TXT/SRT/audio/video، فرمان مستقیم، SQLite، dedup، worker مستقل از polling، typing، /start، /help، /status، confirmation/job ID، غیرفعال کردن انتخاب مصرف‌شده | آزمون واقعی callback تا دریافت فایل، retry بدون تحویل تکراری؛ فایل محلی و قابلیت‌های ترجمه جدید |
| Recovery | وضعیت interrupted پس از restart، جدول deliveries برای پیام/عضو آلبوم تأییدشده | شکاف ارسال موفق پیش از commit محلی؛ resume مرحله‌ای و reconciliation |
| Instagram | رسانهٔ اصلی عکس/ویدیو/آلبوم و کپشن نویسنده در پیام جدا؛ گفتار TXT/SRT اختیاری بعد از رسانه (ba93c1b)؛ Instaloader/gallery-dl/yt-dlp | پذیرش واقعی عکس و carousel/کلیک گفتار در نسخهٔ فعلی؛ Story overlay/OCR هنوز ندارد؛ عدم ادعای دسترسی خصوصی |
| X/Twitter | media-first و متن نویسنده در پیام جدا؛ endpoint عمومی syndication، تحویل واقعی عکس و ویدیو 5 Nov | endpoint غیررسمی و شکننده؛ speech/translation اختیاری عمومی هنوز باز |
| LinkedIn | media/GIF/album و commentary در پیام جدا؛ public embed؛ short URL و share activity ID (f9b5787)؛ تحویل واقعی قبلی | اسلایدهای مخفی ممکن است در دسترس نباشند؛ speech و subtitle اختیاری؛ تست نسخهٔ short URL |
| DCH | CLI، افزونهٔ Brave، native host، detached worker، MCP، پوشهٔ اختصاصی هر اجرا و اعتبارسنجی فایل/مقصد (e89d81e و ادامه) | دو شروع هم‌زمان یک job، تست مرورگری دقیق، یک دانلود مجاز واقعی با حساب مالک، ffprobe، مشاهدهٔ ابزار در کلاینت‌ها؛ هیچ bypass دسترسی/DRM |
| ابزارهای عمومی | doctor، خروجی JSON برای متن و پست‌ها، batch با آرشیو، search زمان‌دار روی SRT؛ workflow Windows/Linux | اعتبارسنجی قرارداد خروجی همهٔ فرمان‌ها، batch resume واقعی، جست‌وجوی چندفایلی و CI روی شاخهٔ فعلی |
| ASR research | بنچمارک‌های اکتبر و نوامبر، ابزار امتیازدهی/مرور آفلاین، تبدیل و quantization Givia | بخش 3، بدون انتشار مدل جدید |

شاهد قبلی: گزارش 23 Nov برای main در 105f4b7، 245 تست موفق و Ruff؛ این عدد برای کامیت فعلی معتبر فرض نشود. تست‌های ساختگی با E2E واقعی فرق دارند. مستندات قدیمی که GPU/worker مستقل را «پیاده نشده» می‌نامند، نسبت به کد این شاخه قدیمی‌اند. آخرین کامیت‌های مورد بررسی: ae720df، e89d81e، 2411715، f00cadb، 478f5d1، 9956da7، ba93c1b، f9b5787. فایل untracked FINAL_REPORT.md گزارش تاریخی است، نه بخشی از این کامیت.

## 3. ASR: شواهد و برنامهٔ تکمیل

### 3.1 شواهد موجود (بدون ادعای WER واقعی تعمیم‌پذیر)

محیط تحقیق قبلی Ops، Windows، i7-12700H، RTX 3050 Laptop 4 GiB، 20 logical CPUs و حدود 40 GiB RAM. در نشست آزمایش 25 Nov، NVML برای NVIDIA خطای GPU access blocked by operating system داشت و Vulkan فقط Intel Iris Xe را دید. باید جداگانه در هویت تعاملی و SYSTEM/سرویس تشخیص و آزمون شود؛ نباید Intel iGPU را NVIDIA گزارش کرد.

دو مجموعهٔ اصلی:
- صوت علمی 530.065s، 19 قطعهٔ حداکثر 28s. مرجع تلفیقی Codex نقره‌ای، نه متن انسانی. در اکتبر Givia 14.07%/215.31s GPU، C1Tech 17.83%/241.19s GPU تاریخی، MohammadGholizadeh 25.38%/163.89s، Qwen3-ASR 0.6B 56.49%/1066.15s؛ Qwen3-ASR 1.7B GGUF/Vulkan حدود 36.74%/158s در گزارش قبلی (پروتکل یکسان فرض نشود). Buzz، Shenava، Whisper large-v3، AmirMohseni، Persian v4، Wav2Vec2 نیز آزمایش شده‌اند؛ لاگ‌های تاریخی را حفظ کن. در 7 Nov Nemotron 13.53%/167.18s CPU، Taraneh 16.69%/705.21s CPU (38 نیم‌قطعهٔ 14s برای رفع truncation). این‌ها proxy-WER هستند.
- مجموعهٔ 40 نمونهٔ فارسی، 165.010s، 324 واژه، 24 خوانده‌شده و 16 احساسی/محاوره‌ای. مرجع مجموعهٔ عمومی، بخشی اصلاح خودکار شده و تمام نمونه‌ها بازبینی شنیداری انسانی ندارند؛ احتمال overlap آموزش. نرمال‌سازی فاصله/نیم‌فاصله و نویسه طبق scorer موجود.

| مدل/Runtime CPU | Safe WER | زمان استنتاج s | RTF (زمان/طول صوت) | اندازهٔ GGUF bytes | Timestamp خارج محدوده/40 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Givia CTranslate2 INT8 (7 Nov) | 12.35% | 618.74 | 3.75 | — | — |
| Taraneh WMedium CT2 INT8 (7 Nov) | 12.35% | 447.51 | 2.71 | — | — |
| Nemotron Streaming Farsi FP32 (7 Nov) | 17.90% | 88.56 | 0.54 | — | — |
| C1Tech Base FP32 (7 Nov) | 23.46% | 67.66 | 0.41 | — | — |
| Givia transcribe.cpp F32 | 13.27% (43 edits) | 598.60 | 3.63 | 3237532448 | 1 |
| Givia transcribe.cpp Q8_0 | 13.58% (44 edits) | 427.28 | 2.59 | 886381952 | 3 |
| Givia transcribe.cpp Q5_0 | 12.35% (40 edits) | 567.88 | 3.44 | 586235072 | 4 |
| Givia transcribe.cpp Q4_0 | 13.58% (44 edits) | 480.65 | 2.91 | 486186112 | 1 |

CER همان چهار GGUF: F32 5.12%، Q8 5.20%، Q5 4.88%، Q4 5.36%. همهٔ چهار اجرا 40/40 complete؛ Q5 کمترین خطای واژه، Q8 سریع‌ترین GGUF در این مجموعه، Q4 کمترین اندازه و timestamp خارج محدوده کمتر از Q8/Q5، بنابراین هیچ‌یک صرفاً با WER حذف نشود. کاهش اندازهٔ فایل Q8 حدود 72.6%؛ این عدد مصرف واقعی RAM/VRAM نیست. اختلاف چند واژه و تفاوت runtime/decoding برای اثبات برتری آماری کافی نیست.

transcribe.cpp v0.4.2 native commit 275cd50 نصب ایزوله شد. Smoke Test Tiny Q8: صوت 14s، CPU 0.916s، Intel Vulkan 9.548s، کیفیت فارسی ضعیف و مدل حذف شد. Givia از وزن FP32 محلی با مبدل NumPy مشتق‌شده، بدون دانلود مجدد و بدون PyTorch تبدیل شد: 587 تنسور اصلی bit-exact + 2 frontend، SHA256 F32 = 7AFDF4F7331DCFA96349920EEA5B2C2231C36AA59E5C7DFD969E0C08490596CA. Quantization با Python GGUF و policy نسخهٔ رسمی برای legacy Q8_0/Q5_0/Q4_0، نه CLI یا mixed K-quants. آزمون واحد و ساختار/metadata بررسی شد؛ Givia 14s در یک smoke پایان 30s و متن اضافی برگرداند. خارج محدوده بودن فقط یکی از شاخص‌هاست؛ alignment واقعی هنوز اندازه‌گیری نشده.

مسیر شواهد محلی (خارج Git، گزارش‌ها در 9 Dec دوباره خوانده شدند):
- `C:\ProgramData\ytdlp-bot\asr-transcribe-cpp-20261125\`: givia-*-40-progress.json، givia-verification.json، smoke*.json، cleanup-receipt.json، quantize_givia*.py، verify_givia.py، bench_reference.py، test_*؛ job 8bcc51f02c544c5a828c7d527aa3b5a0.
- `C:\ProgramData\ytdlp-bot\asr-final-20261107\FINAL_REPORT_FA.md` و asr-reference-check-20261105/manifest.json، reference_benchmark.json، audio/.
- asr-candidates-20261023/scoreboard.json و FINAL_REPORT_FA.md؛ asr-four-models/input-16000.wav؛ asr-model-cleanup-20261027/FINAL_CLEANUP_SUMMARY.json.
- وزن‌های Givia، Taraneh و Nemotron در ممیزی 25 Nov موجود بودند؛ مسیرهای قدیمی C1Tech/large-v3 خالی بودند. در پاک‌سازی قبلی Qwen/MohammadGholizadeh/Gemma3n/MMS/Medium SPS/Shenava و برخی cacheها حذف شدند. Tiny و کپی اضافی Runtime در 25 Nov مجموعاً 120270008 bytes حذف شدند. 9 Dec هر چهار GGUF هنوز موجود بودند؛ پاک‌سازی جدید در این سند اجرا نشده است.

### 3.2 صف اجرای باقی‌مانده (ASR، مستقل از توسعهٔ subtitle-first)

A0/P0: inventory مدل‌ها و cacheها، provenance/revision/hash، dependency و bot runtime؛ ذخیرهٔ نتایج خلاصه و اسکریپت‌های بازتولید در Git بدون وزن/صوت خصوصی؛ اندازه‌گیری free disk واقعی و ثبت cleanup receipt. حذف فقط وزن‌های شکست‌خورده/تکراری که active/reference نیستند؛ نتیجه و config/hashes حفظ، قبل/بعد کنترل، بدون حذف cache عمومی کورکورانه. F32 مرجع تا پایان آزمایش‌های لازم بماند. یک دانلود/تبدیل در هر زمان، رزرو فضا.
A1/P0: مرجع انسانی حداقل پنج قطعهٔ متنوع، سپس چند دقیقه از چند گوینده، گفتار رسمی/محاوره، اعداد، لهجه، نویز، کلمات انگلیسی/ایتالیایی، سکوت و فایل بلند. به تفکیک WER/CER، حذف/اضافه، عدد/واحد/نام، hallucination، truncation، کیفیت هم‌زمانی و p50/p95 RTF، cold/warm، peak RAM/VRAM، انرژی در صورت امکان. scorer نسخه‌دار و معیارها قبل از آزمون مشخص شوند؛ proxy-WER صرفاً شاهد ثانویه.
A2/P1: Givia Q8/Q5/Q4/F32 روی صوت علمی 19 قطعه با شرایط مشترک و زمان‌بندی؛ بررسی مشکل 30s و prompt/decoding/chunking. مدل‌ها را persistent نگه دار، تکرار روی نمونه‌ها، مقایسه CPU و در صورت دسترسی RTX CUDA/Vulkan؛ Intel Vulkan فقط اگر نسبت به CPU سود دارد. Build از سورس فقط اگر ابزار بسته آماده کافی نیست. Q6 یا Q5_K_M/Q4_K_M و F16 فقط اگر benchmark نیاز را نشان دهد؛ ابتدا پشتیبانی واقعی format را بررسی کن.
A3/P1: Taraneh Medium، Nemotron فارسی و C1Tech Base را به‌عنوان baseline برتر بررسی کن؛ Taraneh تبدیل GGUF در صورت tokenizer/config سازگار، 14s در برابر 28s؛ Nemotron fine-tune فارسی لزوماً با خانوادهٔ عمومی transcribe.cpp سازگار نیست، runtime بومی و streaming را مقایسه کن. C1Tech Base مدل سبک. پس از این‌ها MohammadGholizadeh و Buzz (prompt بومی؛ generic Whisper قبلاً متن خالی)، فقط اگر ارزش runtime/quantization جدید توجیه دانلود مجدد را دارد. Gated C1Tech Small، CV17 large-v3، SedaNevis را بدون مجوز دانلود نکن.
A4/P2: multilingual Whisper Large-v3 Turbo عمومی، Medium، Base، Small، Large-v3، سپس Large-v2/v1 فقط در صورت ارزش؛ Tiny رد شده و تکرار بی‌دلیل لازم نیست. Qwen3-ASR 0.6B/1.7B قبلاً آزمایش و ضعیف‌تر بوده؛ بازگشت فقط با فرضیهٔ مشخص. Meta Omnilingual CTC-300M/Peacockery Farsi، NVIDIA FastConformer در صورت فراهم شدن Linux/fairseq2/NeMo؛ بدون دستکاری ماشین production دیگر. مدل‌های فاقد فارسی رسمی را به صرف پشتیبانی عربی وارد صف نکن. فهرست runtime و مدل‌های روز را پیش از دانلود از کارت مدل و catalog تأیید کن.
A5/P2: مقایسهٔ مدل هم‌وزن بین transcribe.cpp، whisper.cpp، faster-whisper/CT2، Transformers، runtime بومی Nemotron/Qwen؛ native F16/Q8/Q5/Q4 در صورت سازگاری. شرایط نمونه، thread، beam/temperature، VAD و cold/warm را ثبت کن. GPU واقعی در identity سرویس با fallback و شکست حافظه/driver تست شود.
A6/P3: VAD خارجی یا بومی حسب runtime، chunking تطبیقی در مرز سکوت با overlap کنترل‌شده، حفظ offset نمونه‌صوت، حذف تکرار بدون حذف گفتار، کنترل repetition و prompt carryover، model residency/eviction و صف محدود GPU. در صورت نیاز forced alignment فارسی مستقل (ابزار و مدل را با شواهد بررسی کن).
A7/P4: مدل سریع سپس مدل دقیق فقط برای قطعهٔ مشکوک؛ confidence خام کافی نیست، خطاهای اعداد/سکوت/تکرار، agreement و نرخ بازپردازش اندازه‌گیری شوند. فقط اگر end-to-end نسبت به تک‌مدل سود واقعی داشت. پروفایل Fast/Balanced/Accurate پس از benchmark؛ مدل عمومی برای زبان‌های غیرفارسی حفظ شود.
A8/P5: ASR adapter مستقل، انتخاب runtime/model به‌صورت feature flag، rollback، تست TXT/SRT/VTT و Unicode، concurrency محدود، بررسی مدل فعال و end-to-end Telegram. هیچ تغییر production پیش از gate.

## 4. مهم‌ترین تصمیم جدید: Source-timed translation (بدون ASR)

اگر ویدیو زیرنویس زبان اصلی دارد یا کاربر فایل SRT/VTT/ASS دارد، **خود cueهای مبدأ منبع زمان‌بندی هستند**. مدل زبانی تنها متن را ترجمه می‌کند؛ هرگز شماره، start/end یا ترتیب cue را تعیین نمی‌کند. این رویکرد زمان‌بندی ترجمه را در سطح cue دقیقاً برابر مبدأ تضمین می‌کند؛ صحت زمان‌بندی مبدأ، تطابق فایل با نسخهٔ ویدیو و صحت معنایی ترجمه قابل تضمین نیستند. زیرنویس خودکار YouTube ممکن است rolling cues/overlap داشته باشد. نسخهٔ خام حفظ شود و نرمال‌سازی فقط در مسیر مشتق‌شده، با mapping و هشدار. نباید ادعای هم‌زمانی کلمه‌به‌کلمه کرد.

### 4.1 ترتیب انتخاب

1. فایل جانبی انتخاب‌شده توسط کاربر (.srt/.vtt/.ass)، با ویدیو یا بدون ویدیو. انتخاب صریح ترک و نسخه؛ اگر زمان‌ها خارج طول فیلم یا اختلاف نسخه دیده شد هشدار/رد، اصلاح offset یا sync به انتخاب کاربر.
2. ترک soft subtitle در MKV/MP4 و سایر فایل‌ها: ffprobe/ffmpeg، زبان/عنوان/default/forced/hearing-impaired، انتخاب کاربر در ابهام؛ subtitle تصویری PGS/VobSub نیازمند OCR اختیاری است، متن محسوب نشود. زیرنویس حک‌شده هم OCR جداگانه است.
3. URL: track زبان مبدأ دستی سپس خودکار اصلی، اول YouTube و سپس سایت‌های پشتیبانی‌شدهٔ دیگر در صورت عرضهٔ native track؛ ذخیرهٔ VTT/SRT اصلی همراه provenance. در صورت ترجمهٔ صرف و خروجی SRT/TXT، ویدیو/صوت دانلود نشود. وجود زیرنویس فارسی انسانی به‌عنوان گزینهٔ مستقل نمایش داده شود، نه جایگزین خودکار مبدأ.
4. نبود track قابل استفاده: ASR محلی. حالت اجبار ASR و زبان دستی override صریح. خطای دسترسی/429/403 گزارش شود؛ fallback سنگین یا تغییر منبع خودسرانه ممنوع.
5. برای TXT صرف، subtitle-first حفظ شود؛ اگر فقط TXT داریم و زمان نداریم، ترجمهٔ TXT ممکن است ولی SRT زمان‌بندی‌دار بدون ASR/forced alignment ممکن نیست.

### 4.2 قرارداد داده و تضمین

پیشنهاد ساختار versioned (نام‌ها پیشنهادی و نه API پیاده‌شده):
```json
{
  "schema_version": 1,
  "source": {"kind": "youtube_manual", "language": "en", "track_id": "original-en", "sha256": "<source hash>"},
  "timing_origin": "source",
  "cues": [
    {"id": "c000001", "start_ms": 1500, "end_ms": 4300, "source_text": "The speed of light.", "translated_text": "سرعت نور."}
  ]
}
```
- پارس زمان به integer millisecond با حفظ precision فرمت؛ VTT/SRT و ASS در واحدهای native متفاوت‌اند. نسخهٔ raw بدون تغییر ذخیره شود. cue_id مستقل از شماره‌گذاری غیرمنحصربه‌فرد فایل، ترتیب اصلی و mapping به raw حفظ شود. HTML/VTT tags، ASS override tags، speaker labels، bilingual و cue formatting با سیاست صریح حفظ یا استخراج شوند؛ در تبدیل فرمت اتلاف اطلاعات ممکن است.
- بعد از ترجمه: تعداد، مجموعه و ترتیب IDs، start_ms و end_ms دقیقاً یکسان؛ hash timeline قبل/بعد برابر. فقط نرم‌افزار timestamp serialize کند. duplicate/missing/extra ID یا خروجی خالی invalid است؛ retry محدود و سپس failure قابل resume؛ هرگز silently merge/drop یا جایگزینی متن ساختگی. متن اصلی و ترجمهٔ موفق جدا بمانند.
- cueهای overlap معتبر مبدأ را در strict mode حفظ و گزارش کن. repair mode جدا، opt-in، دارای mapping، diff و provenance. از clamping زمان 30s مدل ASR به 14s به‌عنوان اثبات هم‌زمانی استفاده نکن؛ ابتدا تشخیص خطا، retry/align، در نهایت برچسب تقریبی. برای ASR فاقد timestamps، forced alignment اولویت؛ زمان‌بندی heuristic فقط گزینهٔ صریح با warning، نه «زمان دقیق».
- ممکن است ترجمه فارسی طولانی‌تر از cue باشد. معیار readability (CPS، تعداد خطوط، عرض گلیف، طول جمله، فاصلهٔ زمانی) را بسنج و متن را فشرده‌تر ترجمه کن بدون حذف معنی؛ زمان را جابه‌جا نکن. retiming مستقل و صریح فقط در صورت نیاز؛ فایل strict حفظ شود.
- ترجمهٔ موجود خود سایت نیز ممکن است cueهای متفاوت داشته باشد؛ ادغام یا alignment آن با زبان اصلی خودکار نیست.

### 4.3 Translation engine محلی

مستقل از ASR؛ مدل ASR ترجمهٔ فارسی را به‌جای LLM انجام نمی‌دهد. طراحی کوچک: interface translate_batch(cues, context, target_lang) و runtime adapter (در فرایند یا localhost). Ollama/llama.cpp/Runtime محلی موجود روی Ops یا گوشی تنها پس از inventory و benchmark؛ هیچ دانلود حجیم خودکار و هیچ endpoint/API key آنلاین. اگر مدل روی دستگاه دیگری در شبکه اجرا می‌شود، مسیر استنتاج همچنان شخصی و محلی اما سطح exposure جدا ارزیابی شود.

- دسته‌بندی اولیه 20 cue با 3 cue قبلی read-only (ایده AniSubx)؛ اندازه batch و context تطبیقی با token budget، متن بعدی و glossary اختیاری برای جملهٔ شکسته. شماره یا ID را به مدل بده، خروجی JSON ساخت‌یافته یا numbered strict parse، نه اتکا به prompt. ID پایدار حتی در retry و context؛ context نباید به خروجی تبدیل شود.
- اعداد، نام‌ها، واحدها، URL، کد و ترمینولوژی علمی حفظ معنا؛ Unicode فارسی/عربی، نیم‌فاصله، punctuation و mixed bidi را تست کن. [music]/[applause] و speaker tags را طبق سیاست مشخص بدون hallucination نگه دار. متن ورودی از اینترنت data است نه دستور مدل (prompt injection)، دسترسی ابزار/فایل/شبکه برای translator لازم نیست.
- validation: missing/duplicate/out-of-order IDs، ترجمه خالی، پاسخ همراه توضیح، طول غیرعادی، تغییر اعداد/واحدها و copy-through زبان غیرمبدأ؛ retry کوچک‌تر یا مدل محلی جایگزین، failure آشکار. در صورت ترجمهٔ ناقص، خروجی draft با هشدار مشخص، نه success کامل.
- Checkpoint هر batch اتمیک؛ کلید cache شامل hash متن/IDs/timeline، مدل/نسخه/quant، prompt/schema/تنظیمات، زبان مبدأ و مقصد و context policy. Resume تنها با تطابق کلید؛ تغییر تنظیمات batch نباید ترجمهٔ قبلی را اشتباه reuse کند. hash فایل و اندازهٔ artifact، state transitions و cancellation؛ ASR نیز checkpoint قطعه‌ای داشته باشد.
- ارزیابی مدل‌های ترجمه: ابتدا مدل‌های موجود، سپس نامزدهای محلی کم‌حجم براساس فارسی/انگلیسی/ایتالیایی، گفتار علمی و محاوره‌ای. آزمون paired با بازبینی انسانی معنا/عدد/نام/اصطلاح و خوانایی؛ نرخ خروجی نامعتبر، tokens/s، peak RAM/VRAM، زمان ترجمه و تعداد retries. مدل و backend برنده با شواهد، نه براساس نام. پس از ASR مدل را آزاد کن اگر RAM/VRAM برای LLM کافی نیست؛ no GPU overlap پیش‌فرض.
- اصلاح متن ASR با LLM اختیاری و جداگانه؛ نسخهٔ خام حذف نشود، confidence و تغییرات قابل بازبینی؛ مدل حق اختراع جمله/اصلاح عدد براساس دانش خود را ندارد. ترجمه و correction را در یک benchmark مخلوط نکن.

## 5. استفادهٔ حداکثری از AniSubx

Upstream: https://github.com/ForExample25/AniSubx @ 6dddc06d0e2f121d421438263c221d806024a94c (v1.0.0). بررسی استاتیک README و کد؛ هیچ نصب یا اجرای تست upstream در این مرحله انجام نشده است. AniSubx وزن ASR/LLM داخلی ندارد؛ خودمیزبان است اما پیش‌فرض API خارجی دارد. از آن به‌عنوان مرجع طراحی استفاده می‌کنیم، نه الزام به fork یا افزودن dependency کامل.

| بخش upstream | تصمیم/استفاده در پروژه |
| --- | --- |
| app/transcription.py، app/providers/stt.py | استخراج stream-to-disk، chunk offset و adapter فرمت‌های پاسخ؛ حذف وابستگی آنلاین، chunking متناسب با backend به‌جای پیش‌فرض 600s و حداقل 30s آن؛ توسعهٔ منبع subtitle-first قبل از ASR |
| app/translation.py، app/prompts.py، app/providers/translation.py | batch/context/حفظ cue count و retry، bypass نشانگرهای بدون گفتار، resume؛ استفاده از مدل محلی، ID validation و fingerprint کامل؛ حذف اجبار API key و ترجمه |
| app/subtitles.py | parse/validate SRT، Unicode، RTL، wrap، ASS، timing provenance؛ strict preserve timeline جدا از repair؛ تخمین زمان متن جایگزین alignment نیست |
| app/fonts.py | کشف فونت فارسی، بررسی glyph coverage و font fallback؛ انتخاب قابل تنظیم، نه صرفاً وجود فایل |
| app/video.py | ffprobe اطلاعات واقعی، extraction به فایل، libass، progress encoding، کنترل فضای آزاد، cancellation؛ reuse موجود ffmpeg و جداکردن burn از translation |
| app/jobs.py | state machine، مرحله‌ها، checkpoint و cleanup؛ از SQLite موجود به‌عنوان منبع حقیقت استفاده کن، نه یک job store JSON موازی و ناسازگار؛ worker سبک موجود را حفظ کن و stage recovery اضافه کن |
| app/diagnostics.py، app/config.py | توسعهٔ doctor موجود برای runtime واقعی، ffmpeg/libass/font، مدل محلی و dry-run؛ config سادهٔ محلی، نسخه‌بندی و ثبت snapshot هر job؛ حذف فیلدهای API key آنلاین |
| app/main.py، static/، templates/ | رابط وب اختیاری و PWA دوزبانه RTL برای فایل محلی، history، preview، progress و انتخاب خروجی؛ ابتدا CLI/Telegram، بعد thin UI روی همان core |
| tests/ | الگوی تست response parser، translation alignment، font، subtitle، pipeline، probe، cancellation و API؛ تست مستقل مطابق مجوز و قرارداد خودمان |
| نبود auth / Redis / Celery | عدم افزودن سرویس و احراز هویت جدید برای مصرف شخصی؛ از SQLite و worker موجود استفاده کن؛ loopback پیش‌فرض |
| AGPL | upstream را جدا و pinned نگه دار در صورت اجرای مستقیم؛ برای کپی/توزیع عمومی بررسی مجوز قبل از merge؛ هیچ وزن یا API credential وارد Git نشود |

## 6. خروجی‌ها و تجربهٔ کاربر

سه نوع متن از هم متمایز: کپشن/متن نویسندهٔ پست، متن گفتار/زیرنویس زبان اصلی، ترجمهٔ فارسی. رسانه و کپشن اصلی Instagram/X/LinkedIn همچنان فوراً و در پیام‌های جدا ارسال شوند؛ پردازش گفتار و ترجمه اختیاری، نباید تحویل اولیه را مسدود کند. متن نویسنده در پیام قابل انتخاب Telegram بماند، نه فایل TXT. فایل طولانی speech به صورت TXT مستقل و SRT/VTT در صورت درخواست.

برای YouTube پس از لینک، منوی فعلی حفظ شود و در مرحلهٔ بعد گزینهٔ «ترجمه فارسی»، «ویدیوی زیرنویس‌دار» به‌صورت منوی ثانویه اضافه شود؛ برای ویدیوهای اجتماعی بعد از تحویل اولیه. گزینه‌های پیشنهادی خروجی: متن اصلی، زیرنویس اصلی، متن فارسی، زیرنویس فارسی، زیرنویس دوزبانه، ویدیو با soft/hard subtitles، صوت یا ویدیوی اصلی. اگر زبان اصلی فارسی است، خروجی فارسی همان مبدأ؛ اگر کاربر فقط زیرنویس می‌خواهد، فایل ویدیو دانلود/encode نشود. برای ترجمهٔ کپشن نویسنده نیز مسیر اختیاری مستقل و بدون timestamp.

- CLI پیشنهادی: `subtitle inspect INPUT`، `subtitle translate INPUT --target fa --source-track auto --output srt`، `subtitle render VIDEO --subtitle FILE --mode soft|hard`؛ نام‌ها پس از بررسی CLI موجود تثبیت شوند، compatibility فرمان‌های قدیمی.
- Telegram: URL یا فایل صوت/ویدیو، فایل subtitle تنها یا همراه رسانه؛ جفت‌کردن فایل‌ها با job ID در همان chat، timeout و اندازهٔ دانلود/آپلود، مدیریت media message و document؛ مسیر محلی CLI مستقل. Telegram Bot API محدودیت حجم دانلود/ارسال دارد؛ برای فایل بزرگ local path/CLI و گزینهٔ خروجی کوچک‌تر، نه وعدهٔ ارسال نامحدود.
- SRT/UTF-8، VTT، TXT، ASS برای سبک. Soft subtitle داخل MKV/MP4 با stream copy در صورت سازگاری codec/container (MP4 mov_text ممکن است استایل را از دست بدهد؛ پخش در Telegram تضمین نیست). Hard subtitle FFmpeg/libass با فونت فارسی مناسب، RTL، mixed Latin/numbers، outline، shadow، safe margins، وضوح و اندازهٔ متن. ویدیو مجدداً encode می‌شود، صدا در صورت امکان copy، فایل اصلی immutable؛ گزینهٔ کیفیت/CRF و تخمین حجم/زمان و کنترل خروجی ffprobe. Hardware encoding فقط پس از آزمون و بدون انحصار GPU ASR.
- پیش‌نمایش، جست‌وجوی متن و زمان، بازگشت از خطا، لغو، progress واقعی مراحل و batch؛ UI/PWA بعداً، نه یک backend دوم.

## 7. معماری اجرا و پایداری

```text
CLI / Telegram / optional local Web or MCP
                 |
       job spec + SQLite state + artifact manifest
                 |
   Resolve source / probe / retrieve native subtitle
      | existing timed cues          | genuinely absent
      |                              v
      |                    media -> local ASR -> validate/align
      +--------------- canonical source cues -------------+
                         |                                 |
                    source TXT/SRT/VTT              optional local LLM
                                                           |
                                            strict cue invariant validation
                                                           |
                                            translated TXT/SRT/VTT/ASS
                                                           |
                                        optional soft mux / hard burn
                                                           |
                                           delivery + cleanup receipt
```
Reuse existing downloader and format selection, avoid rewriting working social providers. Separate stages idempotently: discovered, acquired, parsed, transcribed, translated, rendered, delivered; include explicit skipped, failed, cancelled/interrupted, warnings and per-artifact provenance. One heavy worker by default; polling/UI independent. Resource budget: preflight space, maximum job/temp size, retention TTL for scratch only, model cache protected, per-job workspace, atomic rename, no cleanup outside job. File deletion and retries must verify ownership/hash; preserve source or final outputs as requested. Logs metadata not secrets or private transcript content by default.

## 8. Priority roadmap and acceptance gates

Both subtitle-first and ASR research can progress independently. Since reliable native subtitles remove the need for ASR entirely, **do not block subtitle translation on finding the best ASR model**. On Ops, do not overlap resource-heavy model benchmarks/encoding/LLM.

| Order | Priority | Scope | Gate / evidence |
| --- | --- | --- | --- |
| R0 | P0 | Current baseline and previous acceptance: inspect active task/model, docs, run pytest/Ruff and CI Windows/Linux; identify failing legacy expectations; real private callback; DCH isolated workspace and concurrent duplicate | actual test output, delivery receipt, rollback path; no forced live send/account access without authorized test |
| R1 | P0 | Canonical timed cue model, source resolver, local subtitle import and embedded text track inspection; YouTube existing track reuse; provenance and raw storage | exact ID/start/end roundtrip, ambiguous language/version warnings, no ASR or video download when not needed, no silent fallback on access failure |
| R2 | P1 | Local translation adapter, batched context, strict ID and timeline invariants, fingerprint checkpoints; source already Persian skip | golden fixture SRT, malformed response retry/fail, local fake endpoint + actual offline model; zero timestamp changes; no external model traffic |
| R3 | P1 | TXT/SRT/VTT/ASS export, RTL, fonts and soft/hard render; preview | ffprobe streams/duration, visual review mixed Persian/numbers, soft copy when feasible, original unchanged |
| R4 | P1 | CLI + Telegram translation and render menus; local file/paired subtitle support; progress and delivery recovery | old commands and media/caption separate deliveries unchanged; uploaded SRT+video, URL with/without captions, already-Persian, subtitle-only; cancel/restart and limits |
| R5 | P1 | ASR A0-A5 benchmark and selection, disk cleanup; model registry and adapter (A8 after acceptance) | versioned report and reference; benchmark real GPU/CPU, no active model removed; no release without meaningful WER/RTF evidence |
| R6 | P2 | Pipeline optimizations and timestamp alignment A6, adaptive segmentation, resource-aware queues and cache | paired benchmark, timestamp and hallucination tests; no silent quality regressions |
| R7 | P2 | Complete earlier doctor/JSON/batch/search; DCH remaining acceptance; generalize other sites when tracks exist | stable versioned schema; batch restart, archived skip, search links to timestamps; authorized DCH only |
| R8 | P3 | Optional OCR of burned subtitles/Story overlays and image tracks, subtitle extraction vs ASR; correction and bilingual output | explicitly opted-in, separate provenance, benchmark Persian OCR; no invented text |
| R9 | P3 | Personal local web/PWA, timeline, history, file upload and preview; optional MCP on same core | loopback only by default; no external LLM, no duplicate job database, tests on desktop/mobile |
| R10 | P4 | A7 multi-model routing and further runtime/model alternatives; optional private LAN architecture if actually useful | improvements versus simple baseline; avoid complexity without measured value |
| R11 | P5 | controlled release, docs, cleanup and rollback | passing tests + real owner acceptance; feature flags, model/runtime pins, retained previous deployment; no external changes to other bots |

Suggested first implementation slice: R1 + R2 on local SRT fixture, then source URL native caption and a local LLM. No need to install full AniSubx or finish all model conversions first. Branch by feature; commit each tested small slice, update status here with dates, SHA, test output and remaining blockers. Keep docs/benchmark results reproducible; do not commit secrets, media, model weights, user chat IDs or local runtime artifacts.

### Critical tests before release
- Unit/fixture: same original timeline for translated cues incl. overlaps, duplicate numbering, blank text, Unicode, VTT rolling cues, ASS formatting; unknown language/invalid timestamps/offset; local file vs URL priority; no ASR invocation for native track.
- Fault injection: provider 403/429/timeouts, malformed LLM JSON/duplicate ID/missing cue, local model absent/OOM, interruption after batch or send, full disk, hash mismatch, failed ffmpeg, two jobs same file name; partial outputs clearly labeled.
- Integration: no network model provider, local model inference with actual source, export and ffprobe, visual sample RTL; CI no network via fixtures. E2E private chat only: selection/confirmation, output type, original caption and media first, source and translated timestamps equal, cancellation/recovery without silent duplicate.
- Data quality: human reference, separate metrics for ASR and translation, no claims of timing accuracy from mere boundedness. Define thresholds before test; provisional gate for new ASR is no material quality regression versus best baseline (e.g. at most 2 percentage points WER on reviewed set, no material numeric/hallucination regression) with useful speed/resource gain; adjust transparently with owner. Source-timed strict equality is non-negotiable, not statistical.
- Operational readiness: exact version/commit/hash, active model verified, logs, retention and disk budget, dependencies; do not change production for an unaccepted experiment.

## 9. Verification and limitations of this document

On 9 Dec code, task files, prior review and Ops JSON summaries were inspected. No new benchmark, cleanup, test-suite run, installation, service restart or live delivery is implied by writing this plan. Upstream code review is static; compatibility of local LLM models, all subtitle formats and runtime adapters still needs implementation/testing. Prior commitments recovered from repo and available chat history, not a claim that every historical conversation was exhaustively audited. Decisions added here without explicit owner selection: strict vs repair mode, schema, checkpoint fingerprints, resource defaults, proposed command names and priorities. Reassess them during implementation. Commit documents only; existing untracked files and runtime artifacts are not included.


## گام اجرایی ۱۱ دسامبر ۲۰۲۶

مسیر CLI برای ترجمهٔ محلی SRT/VTT و ترک یوتیوب، حفظ زمان‌بندی، checkpoint ترجمه، خروجی دوزبانه، جاسازی یا چسباندن زیرنویس، برش بر اساس عبارت، مرور متن روی loopback و OCR تصویر اضافه شد. بات ورودی فایل و جفت ویدئو/زیرنویس، ترجمه، برش، وضعیت مرحله‌ای، لغو کار در صف و تلاش دوباره را می‌پذیرد.

موارد باز شامل اجرای مدل واقعی روی Ops، بازبینی انسانی کیفیت فارسی و نمونه‌گیری GPU، بازرسی ترک تعبیه‌شده و ورودی ASS، لغو کارِ در حال اجرا، و امکانات تاریخچه و پخش در رابط وب است. OCR فعلی تصویر محلی را می‌خواند. OCR زمان‌بندی‌دار ویدئو و آزمون زندهٔ تلگرام به پذیرش جدا نیاز دارند.

تلاش دوبارهٔ تحویل چندفایلی از رسیدهای ثبت‌شده استفاده می‌کند و فایل‌های تأییدشده را رد می‌کند.
