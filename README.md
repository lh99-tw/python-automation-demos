# Python 自動化示範專案 · Python Automation Demos

**中文** | [English](#english)

這裡放的是我自己製作的三個 **示範專案**，用來展示我接案時的做法：爬蟲、Excel 報表自動化、LINE 機器人。

> 這些都是示範作品，**不是客戶委託案**。Excel 與 LINE 機器人使用模擬資料與虛構店家；爬蟲抓的是公開新聞。

全部只用 Python 標準函式庫，不需要安裝任何套件，下載後就能直接執行（以 Python 3.14 測試）。

| 專案 | 解決什麼問題 | 實際執行結果 |
|---|---|---|
| [資安新聞爬蟲](news-crawler/) | 每天手動到各媒體找資安事件新聞 | 掃描 233 篇 → 保留 29 則攻擊事件，21 則自動辨識出受害組織 |
| [多分店報表自動彙整](excel-report-merger/) | 每月把各分店格式不同的報表手動貼成一份 | 641 列 → 0.22 秒產出 Excel，排除 5 筆重複、4 筆有疑問的資料另外列出 |
| [LINE 預約機器人](line-booking-bot/) | 小店一邊工作一邊回 LINE、排預約 | 20 項情境測試全部通過（含同時段搶約、偽造請求） |

---

## 1. 資安新聞爬蟲

![資安新聞爬蟲](docs/images/portfolio-1-cover.png)

從 BBC、CNN、ABC 的 RSS 蒐集網路攻擊新聞，篩掉教學、評論、Podcast，擷取受害組織，去除重複後存入 SQLite（附 MySQL 資料表結構），匯出 CSV。

→ [說明與執行方式](news-crawler/)

## 2. 多分店報表自動彙整

![多分店報表自動彙整](docs/images/excel-1-cover.png)

讀取三家分店編碼、欄位名稱、日期格式都不一樣的 CSV，自動清理統一，產出含摘要、明細、待確認、處理紀錄四個工作表的 Excel。有疑問的資料不亂猜，列出來給人確認。

→ [說明與執行方式](excel-report-merger/)

## 3. LINE 預約機器人

![LINE 預約機器人](docs/images/linebot-1-cover.png)

客人用按鈕選服務 → 日期 → 時段完成預約；同一時段不會被重複預約；常見問題自動回答；店家即時收到通知；前一天自動提醒客人。驗證 LINE Webhook 簽章，偽造的請求會被拒絕。

→ [說明與執行方式](line-booking-bot/)

## 聯絡我

需要類似的自動化工具，歡迎到出任務找我：<https://www.tasker.com.tw/workroom/hl-automation>

我也在 Fiverr 和 Upwork 接案。

---

## English

Three **demo projects** I built to show how I work as a freelancer: web scraping, Excel report automation, and a LINE chatbot.

> These are self-made demos, **not client work**. The Excel and LINE bot projects use simulated data and fictional shops; the crawler collects public news.

Everything uses only the Python standard library — no packages to install. Download and run (tested on Python 3.14).

| Project | Problem it solves | Actual result |
|---|---|---|
| [Cyberattack news crawler](news-crawler/) | Manually checking news sites every day for security incidents | 233 articles scanned → 29 attack reports kept, victim organization detected in 21 |
| [Multi-branch report merger](excel-report-merger/) | Copy-pasting differently formatted branch reports into one every month | 641 rows → Excel report in 0.22 s; 5 duplicates removed, 4 questionable rows flagged for review |
| [LINE booking bot](line-booking-bot/) | A small shop answering LINE messages and taking bookings while working | All 20 scenario tests pass (including double-booking races and forged requests) |

**1. Cyberattack news crawler** — Collects cyberattack news from BBC, CNN and ABC RSS feeds, filters out tutorials, opinion pieces and podcasts, extracts the victim organization, de-duplicates, stores to SQLite (MySQL schema included) and exports CSV. → [Details](news-crawler/)

**2. Multi-branch report merger** — Reads CSV exports from three branches with different encodings, column names and date formats, cleans and unifies them, and builds an Excel workbook with four sheets: Summary, Details, To Review, and Processing Log. Questionable rows are never guessed — they are listed for a human to check. → [Details](excel-report-merger/)

**3. LINE booking bot** — Customers book by tapping buttons: service → date → time slot. A slot can never be double-booked, FAQs are answered automatically, the shop is notified instantly, and customers get a reminder the day before. LINE webhook signatures are verified, so forged requests are rejected. → [Details](line-booking-bot/)

### Contact

Need a similar automation tool? Find me on Tasker: <https://www.tasker.com.tw/workroom/hl-automation>

I also take projects on Fiverr and Upwork.
