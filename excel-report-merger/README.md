# 多分店報表自動彙整（示範專案） · Multi-Branch Report Merger (demo)

**中文** | [English](#english)

讀取三家分店格式各不相同的銷售匯出檔，自動清理、統一後，一鍵產出整理好的 Excel 報表。

> 示範專案，非客戶委託案。資料是模擬的咖啡店（台北、台中、高雄三家分店）2026 年 11 月銷售。

## 執行

```
python make_sample_data.py   # （可略過）重新產生 input/ 裡的三個模擬檔案
python merge_reports.py      # 讀 input/*.csv → output/2026年11月_三店銷售彙整.xlsx
```

不需要安裝 Excel 套件，xlsx 由 [xlsx_writer.py](xlsx_writer.py) 直接產生。

範例輸出：[sample-output/2026年11月_三店銷售彙整.xlsx](sample-output/)

## 處理前：三家分店的檔案都不一樣

![處理前](../docs/images/excel-2-before.png)

| | 台北店 | 台中店 | 高雄店 |
|---|---|---|---|
| 編碼 | UTF-8 | Big5 | UTF-8（有 BOM） |
| 欄位 | 日期、品項、數量、單價 | 銷售日期、商品名稱、銷售數量、銷售金額 | Date、Item、Qty、Unit Price |
| 日期 | 2026/11/3 | 2026-11-03 | 11/03/2026 |
| 其他 | | 金額有千分位逗號、品名寫法不同 | 重複匯出、空白列、合計列、錯誤資料 |

## 處理後

![處理後](../docs/images/excel-3-after.png)

- 讀取 641 列資料，0.22 秒完成
- 自動排除 5 筆重複匯出的資料
- 213 列品名自動統一（例如「拿鐵咖啡」→「拿鐵」）
- 輸出的 Excel 有四個工作表：
  - **摘要**：各分店營業額與佔比、品項 × 分店交叉表（合計與佔比保留 Excel 公式）
  - **明細**：630 筆，凍結標題列、可篩選
  - **待確認**：有疑問的資料與原因
  - **處理紀錄**：每個檔案的編碼、欄位對應、處理筆數

## 有疑問的資料不亂猜

![待確認](../docs/images/excel-4-check.png)

缺數量、負數、不存在的日期（11/31）、不在商品清單的品項，這 4 筆不計入金額，列在「待確認」讓人判斷。

## 可延伸

每月自動執行、自動寄信給主管、改成讀取 Google 試算表或系統 API。

---

## English

Reads sales exports from three branches that each use a different format, cleans and unifies them, and produces a tidy Excel report in one step.

> Demo project, not client work. The data is simulated November 2026 sales for a fictional coffee shop with branches in Taipei, Taichung and Kaohsiung.

### Run

```
python make_sample_data.py   # (optional) regenerate the three simulated files in input/
python merge_reports.py      # read input/*.csv -> output/2026年11月_三店銷售彙整.xlsx
```

No Excel library needed — the .xlsx file is written directly by [xlsx_writer.py](xlsx_writer.py).

Sample output: [sample-output/](sample-output/)

### Before: every branch file is different

| | Taipei | Taichung | Kaohsiung |
|---|---|---|---|
| Encoding | UTF-8 | Big5 | UTF-8 with BOM |
| Columns (translated) | Date, Item, Quantity, Unit price | Sales date, Product name, Sales qty, Sales amount | Date, Item, Qty, Unit Price (in English) |
| Date | 2026/11/3 | 2026-11-03 | 11/03/2026 |
| Other | | Thousands separators, different product names | Duplicate exports, blank rows, total rows, bad data |

### After

- 641 rows read, done in 0.22 seconds
- 5 duplicate rows removed automatically
- 213 product names unified (e.g. "Latte coffee" → "Latte")
- The Excel workbook has four sheets:
  - **Summary**: revenue and share by branch, product × branch cross-table (totals and shares kept as live Excel formulas)
  - **Details**: 630 rows, frozen header, filterable
  - **To Review**: questionable rows and the reason
  - **Processing Log**: encoding, column mapping and row counts for each file

### Questionable data is never guessed

Missing quantity, negative values, an impossible date (Nov 31) and an unknown product — these 4 rows are excluded from totals and listed under "To Review" for a person to decide.

### Possible extensions

Run automatically every month, email the report to a manager, or read from Google Sheets or a system API instead of CSV.
