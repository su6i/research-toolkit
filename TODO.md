# TODO — research-toolkit

> این فایل roadmap زنده پروژه است. هر session باید با مرور این فایل شروع شود.

---

## سطح ۱ — تکمیل ناتمام‌ها

- [ ] **یکپارچه‌سازی discover + research**
  وقتی `discover` نتیجه می‌دهد، کاربر باید بتواند یک ردیف را انتخاب کند و pipeline
  `research` مستقیم روی آن اجرا شود — بدون اینکه دوباره نام استاد را تایپ کند.
  پیشنهاد: `--pick N` flag یا interactive prompt بعد از نمایش نتایج.

- [ ] **ResearchGate scraper کامل**
  فایل `scraper/researchgate_scraper.py` و `orchestrator.py` و `auth_manager.py` موجودند
  ولی playwright-based login ناتمام است. باید session persistence و cookie handling
  اضافه شود تا استادانی که فقط در ResearchGate هستند هم cover شوند.

- [ ] **Clipping browser extension**
  `clipper` server در FastAPI آماده است (`POST /clip`). یک Safari/Chrome extension
  ساده که صفحه جاری را به server می‌فرستد کافی است — منیفست JSON + یک content script.

---

## سطح ۲ — ویژگی‌های با تأثیر بالا

- [ ] **`batch` mode**
  یک فایل YAML با لیست استادان → `research` pipeline را روی همه اجرا کند →
  خروجی مقایسه‌ای: جدول با score، gap summary، و link به email draft هر کدام.
  ```yaml
  # batch.yaml
  professors:
    - name: "Vianney Perchet"
      institution: "CREST"
      email: "perchet@ensae.fr"
    - name: "Romuald Elie"
      institution: "ENPC"
  ```

- [ ] **Semantic Scholar به عنوان منبع سوم در `discover`**
  API رایگان است. استادان اقتصاد، مالی، و علوم اجتماعی که در DBLP نیستند را cover
  می‌کند. باید `discovery/semantic_scholar_author_finder.py` ساخته شود و به
  `discover_pipeline.py` اضافه شود.

- [ ] **LLM scoring بهتر در `discover`**
  الان batch scoring است — LLM همه candidates را یکجا می‌بیند. بهتر است برای
  top-5 نتیجه، paper‌های واقعی‌شان fetch شود و overlap analysis کامل (مثل `research`)
  اجرا شود. نتیجه: score دقیق‌تر و `why` با کیفیت‌تر.

- [ ] **Export نتایج `discover` به `tracking.json`**
  با `--tracking PATH --position-id ID`، نتایج discover مستقیم به apply tracker
  وصل شود. الان فقط `research` این کار را می‌کند.

---

## سطح ۳ — بلندمدت

- [ ] **`monitor` command — هفتگی discover خودکار**
  یک config با keyword‌های ثابت + cron. هر هفته discover اجرا می‌شود و فقط
  استادان جدید (نسبت به آخرین اجرا) نشان داده می‌شوند. Output به ایمیل یا فایل.

- [ ] **Google Scholar scraper**
  برای استادانی که نه در DBLP نه ArXiv هستند. Bot detection سخت است —
  گزینه‌ها: `scholarly` library (unofficial) یا `--scholar-url` که الان به صورت
  manual input در `research` موجود است. باید خودکار شود.

- [ ] **Web UI روی FastAPI**
  همان `clipper` server را گسترش دهد. Discover results را در مرورگر نشان دهد
  با فیلتر بر اساس score/source/affiliation و دکمه export به xlsx/md.
  Stack پیشنهادی: FastAPI + HTMX (بدون frontend framework سنگین).

---

## باگ‌های شناخته‌شده

- [ ] **ResearchGate login** — auth_manager.py playwright session ناتمام است
- [ ] **IndieHackers connector** — scraping با Playwright پیاده‌سازی نشده، فقط stub است
- [ ] **`amir research professor` از amir-cli** — فقط `discover` تست شده؛ `professor`
      subcommand نیاز به تست end-to-end دارد

---

## وضعیت فعلی

| آیتم | وضعیت |
|------|--------|
| GitHub repo | ساخته شده — نیاز به `git push` (ssh-add اول) |
| git submodule در amir-cli | آماده — بعد از push انجام می‌شود |
| Tests | 26/26 pass |
| CI/CD | GitHub Actions آماده |
