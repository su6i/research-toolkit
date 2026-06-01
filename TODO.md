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

## سطح ۳ — بلندمدت

- [ ] **`monitor` command — هفتگی discover خودکار**
  یک config با keyword‌های ثابت + cron. هر هفته discover اجرا می‌شود و فقط
  استادان جدید نشان داده می‌شوند.

- [ ] **Google Scholar scraper**
  برای استادانی که نه در DBLP نه ArXiv هستند.

- [ ] **Web UI روی FastAPI**
  همان `clipper` server را گسترش دهد با FastAPI + HTMX.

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
