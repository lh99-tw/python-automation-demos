# 資安新聞爬蟲（示範專案） · Cyberattack News Crawler (demo)

**中文** | [English](#english)

自動蒐集 BBC、CNN、ABC 三家媒體的網路攻擊新聞，篩選出真正的攻擊事件，擷取標題、網址、日期與受害組織，去除重複後存入資料庫並匯出 CSV。

> 示範專案，非客戶委託案。資料皆為公開新聞。

![運作流程](../docs/images/portfolio-2-flow.png)

## 執行

```
python crawler.py       # 蒐集新聞 → cyberattacks.db、results.csv
python make_report.py   # 從資料庫產生 report.html
```

Windows 可以用 `py` 代替 `python`。

## 實際執行結果（2026/12/06）

- 掃描 233 篇新聞
- 保留 29 則不重複的攻擊事件
- 其中 21 則自動辨識出受害組織

範例輸出：[sample-output/results.csv](sample-output/results.csv)

## 運作流程

1. **蒐集**：官方 RSS ＋ 限定三家媒體的關鍵字新聞搜尋
2. **篩選**：保留網路攻擊、勒索軟體、資料外洩等報導，排除教學、評論、Podcast
3. **擷取**：來源、標題、網址、日期、受害組織
4. **儲存**：同一網址、或同一則新聞不同網址都會去重，存入 SQLite

為什麼用 RSS：網站改版時不容易壞、較不會被封鎖，新增一家媒體只要加一行設定。

## 資料表

![資料表結構](../docs/images/portfolio-4-schema.png)

正式環境可用 [schema_mysql.sql](schema_mysql.sql) 建立 MySQL 資料表。

## 目前限制與可擴充方向

- 受害組織辨識是規則式（比對標題句型），部分標題沒寫組織名稱就辨識不到；正式版可加 AI 分析內文提高準確度
- 可加定時排程與錯誤通知
- 可擴充更多新聞來源

---

## English

Automatically collects cyberattack news from BBC, CNN and ABC, keeps only real attack incidents, extracts title, URL, date and victim organization, de-duplicates, stores everything in a database and exports CSV.

> Demo project, not client work. All data is public news.

### Run

```
python crawler.py       # collect news -> cyberattacks.db, results.csv
python make_report.py   # build report.html from the database
```

On Windows you can use `py` instead of `python`.

### Actual run (2026/12/06)

- 233 articles scanned
- 29 unique attack incidents kept
- Victim organization detected automatically in 21 of them

Sample output: [sample-output/results.csv](sample-output/results.csv)

### How it works

1. **Collect**: official RSS feeds + keyword news search limited to the three outlets
2. **Filter**: keep cyberattack, ransomware and data-breach reports; drop tutorials, opinion pieces and podcasts
3. **Extract**: source, title, URL, date, victim organization
4. **Store**: duplicates are removed by URL and also when the same story appears under different URLs; saved to SQLite

Why RSS: it rarely breaks when a site is redesigned, is less likely to be blocked, and adding a new outlet takes one line of config.

For production, [schema_mysql.sql](schema_mysql.sql) creates the MySQL tables.

### Current limits and next steps

- Victim detection is rule-based (title patterns), so headlines without an organization name are missed; a production version could add AI analysis of the article body
- Scheduled runs and error alerts can be added
- More news sources can be added
