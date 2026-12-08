"""Creates the demo input files: three branch sales exports for November 2026.

All data is simulated (fixed random seed). Each branch exports in its own
format on purpose, the way real point-of-sale systems often do:

  input/台北店_11月.csv   UTF-8, 日期 2026/11/3, unit price column
  input/台中店_11月.csv   Big5 (cp950), 2026-11-03, line total with "1,320"
  input/高雄店_11月.csv   UTF-8 with BOM, English headers, 11/03/2026,
                          messy product names, duplicate rows, bad rows
"""
import csv
import datetime as dt
import os
import random

random.seed(20261130)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "input")
os.makedirs(OUT, exist_ok=True)

PRODUCTS = [  # name, price, base daily qty
    ("美式咖啡", 70, 22),
    ("拿鐵", 110, 26),
    ("卡布奇諾", 120, 12),
    ("手沖單品", 180, 7),
    ("可頌", 65, 14),
    ("肉桂捲", 75, 9),
    ("咖啡豆半磅", 450, 2),
]
DAYS = [dt.date(2026, 11, d) for d in range(1, 31)]


def qty(base, day, scale):
    weekend = 1.35 if day.weekday() >= 5 else 1.0
    return max(0, round(random.gauss(base * scale * weekend, base * 0.18)))


# 台北店: UTF-8, 日期,品項,數量,單價
with open(os.path.join(OUT, "台北店_11月.csv"), "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["日期", "品項", "數量", "單價"])
    for d in DAYS:
        for name, price, base in PRODUCTS:
            q = qty(base, d, 1.3)
            if q:
                w.writerow([f"{d.year}/{d.month}/{d.day}", name, q, price])

# 台中店: Big5, different column names, line total with thousands separator
TAICHUNG_NAMES = {"拿鐵": "拿鐵咖啡", "可頌": "可頌麵包", "咖啡豆半磅": "咖啡豆(半磅)"}
with open(os.path.join(OUT, "台中店_11月.csv"), "w", encoding="cp950", newline="") as f:
    w = csv.writer(f)
    w.writerow(["銷售日期", "商品名稱", "銷售數量", "銷售金額"])
    for d in DAYS:
        for name, price, base in PRODUCTS:
            q = qty(base, d, 1.0)
            if q:
                w.writerow([d.isoformat(), TAICHUNG_NAMES.get(name, name), q, f"{q * price:,}"])

# 高雄店: UTF-8 BOM, English headers, US dates, messy names and bad rows
KAOHSIUNG_NAMES = {"美式咖啡": "美式咖啡 ", "卡布奇諾": "卡布奇諾（熱）", "肉桂捲": " 肉桂捲",
                   "手沖單品": "手沖單品咖啡"}
rows = []
for d in DAYS:
    for name, price, base in PRODUCTS:
        q = qty(base, d, 0.8)
        if q:
            rows.append([d.strftime("%m/%d/%Y"), KAOHSIUNG_NAMES.get(name, name), str(q), str(price)])
# The POS exported 11/14 twice: copy that day's rows again (duplicates)
dupes = [r for r in rows if r[0] == "11/14/2026"][:5]
rows.extend(dupes)
# Rows that should not be silently trusted
rows.insert(120, ["11/09/2026", "拿鐵", "", "110"])            # missing quantity
rows.insert(200, ["11/17/2026", "可頌", "-3", "65"])           # negative (refund?)
rows.insert(260, ["11/31/2026", "美式咖啡", "4", "70"])        # impossible date
rows.insert(300, ["11/22/2026", "季節限定蛋糕", "6", "120"])  # product not in the menu
with open(os.path.join(OUT, "高雄店_11月.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Date", "Item", "Qty", "Unit Price"])
    for i, r in enumerate(rows):
        w.writerow(r)
        if i == 150:
            w.writerow([])  # blank line in the middle of the export
    w.writerow(["合計", "", "", ""])  # footer row some systems add

for name in sorted(os.listdir(OUT)):
    print(name, os.path.getsize(os.path.join(OUT, name)), "bytes")
