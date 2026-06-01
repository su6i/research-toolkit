# TODO — research-toolkit

> این فایل roadmap زنده پروژه است. هر session باید با مرور این فایل شروع شود.

---

## سطح ۱ — تکمیل ناتمام‌ها

- [x] **یکپارچه‌سازی discover + research** ✅ 2026-06-01
  `--pick N` flag اضافه شد. در حالت interactive بعد از نمایش نتایج، questionary می‌پرسد
  کدام candidate را research کنیم. `_research_from_candidate()` pipeline کامل را اجرا می‌کند.

- [x] **ResearchGate scraper کامل** ✅ 2026-06-01
  `scraper/researchgate_scraper.py` بازنویسی شد: `search_professor()` با Playwright
  جستجو می‌کند، session persistence (data/rg_auth.json)، retry با stealth UA.
  `rg-login` subcommand در main.py برای interactive login اضافه شد.

- [x] **Clipping browser extension** ✅ 2026-06-01
  `browser_extension/` ساخته شد: manifest v3, popup.html, popup.js, background.js.
  Extension به `http://127.0.0.1:8000/clip` POST می‌کند. نصب: Chrome → Load unpacked.

---

## سطح ۲ — ویژگی‌های با تأثیر بالا

- [x] **`batch` mode** ✅ 2026-06-01
  `src/modules/professor_scout/batch_pipeline.py` ساخته شد. YAML فایل می‌خواند،
  research را روی همه استادان concurrent اجرا می‌کند، comparison table Markdown
  می‌نویسد + email draft برای هر استاد. `batch` subcommand در main.py اضافه شد.

- [x] **Semantic Scholar به عنوان منبع سوم در `discover`** ✅ 2026-06-01
  `discovery/semantic_scholar_author_finder.py` ساخته شد. با `--sources semantic_scholar`
  فعال می‌شود. استادان اقتصاد و مالی که در DBLP نیستند را cover می‌کند.

- [x] **LLM scoring بهتر در `discover`** ✅ 2026-06-01
  `arxiv_author_finder.aggregate_authors()` حالا `paper_abstracts` نگه می‌دارد.
  `merge_author_maps()` abstract‌ها را merge می‌کند. `rank_by_relevance()` abstract
  snippet (۱۸۰ کاراکتر) هر paper را در prompt LLM می‌گنجاند → scoring دقیق‌تر.

- [x] **Export نتایج `discover` به `tracking.json`** ✅ 2026-06-01
  با `--tracking PATH --position-id ID`، نتایج discover به `candidate_supervisors`
  در tracking.json اضافه می‌شوند با status=discovered.

---

## سطح ۲.۵ — انتشار Extension

- [ ] **انتشار در Chrome Web Store**
  حساب developer ($5) آماده است. موارد لازم:
  - آیکون واقعی (128×128, 48×48, 16×16) — طراحی یا generate با AI
  - Privacy policy page (GitHub Pages یا Notion کافی است)
  - ۲ screenshot از popup (1280×800)
  - توضیح permissions در store listing (چرا به 127.0.0.1 نیاز است)
  - آپلود در console.chrome.google.com

---

## سطح ۳ — Web UI (اولویت فردا)

- [ ] **Web UI کامل — FastAPI + Jinja2 روی localhost:8765**
  هدف: یک محقق دانشگاهی بدون CLI بتواند استاد پیدا کند و ایمیل بگیرد.

  **صفحات:**
  - `/` — Home: search box بزرگ + recent searches
  - `/discover` — keyword form + کارت‌های استاد با score bar + دکمه Research
  - `/research` — فرم استاد + progress polling + email draft قابل کپی
  - `/batch` — YAML textarea یا فرم + comparison table
  - `/clips` — لیست clip‌های ذخیره‌شده

  **فایل‌های جدید:** `src/api/server.py` + `src/api/routes/` + `src/api/templates/`
  **دستور:** `uv run python main.py serve` → localhost:8765

  **Extension بازطراحی:** فقط ۲ دکمه — «Open App» + «Clip این صفحه»

- [ ] **`monitor` command — هفتگی discover خودکار**

- [ ] **Google Scholar scraper**

---

## باگ‌های شناخته‌شده

- [x] **ResearchGate login** ✅ 2026-06-01 — `rg-login` subcommand + session persistence
- [ ] **IndieHackers connector** — scraping با Playwright پیاده‌سازی نشده، فقط stub است
- [ ] **`amir research professor` از amir-cli** — نیاز به تست end-to-end دارد

---

## وضعیت فعلی

| آیتم | وضعیت |
|------|--------|
| GitHub repo | ساخته شده — نیاز به `git push` (ssh-add اول) |
| git submodule در amir-cli | آماده — بعد از push انجام می‌شود |
| Tests | 26/26 pass |
| CI/CD | GitHub Actions آماده |

---

## Completed

- [x] **یکپارچه‌سازی discover + research** — 2026-06-01
- [x] **Semantic Scholar source در discover** — 2026-06-01
- [x] **Export discover به tracking.json** — 2026-06-01
- [x] **ResearchGate scraper کامل** — 2026-06-01
- [x] **Clipping browser extension** — 2026-06-01
- [x] **batch mode** — 2026-06-01
- [x] **LLM scoring بهتر (abstract enrichment)** — 2026-06-01
